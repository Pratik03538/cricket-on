#!/usr/bin/env python3
"""Collect the first N matches from an explicitly authorized cricket data API.

This is a generic, contract-driven API client. It deliberately contains NO
vendor endpoint guesses. Populate api_config.json only from the provider's
official integration guide and use it only with written data/API permission.

The collector:
- requires an explicit --authorized acknowledgement;
- uses HTTPS and same-origin relative API paths only;
- reads credentials from an environment variable;
- uses bounded concurrency and retries for transient errors;
- preserves list and detail JSON (with secret-like fields redacted);
- writes a manifest and error log;
- caps collection at 1,000 matches per run.

It does not scrape web pages, inspect private app internals, or bypass access
controls. It must not be pointed at a website's undocumented/private endpoints.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import requests

SECRET_KEY = re.compile(
    r"(authorization|access.?token|refresh.?token|id.?token|api.?key|"
    r"secret|password|passwd|session|cookie|credential)",
    re.IGNORECASE,
)
TRANSIENT_STATUS = {408, 425, 429, 500, 502, 503, 504}


def utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def redact(value: Any) -> Any:
    """Redact secret-like response fields before writing files."""
    if isinstance(value, dict):
        return {
            str(key): "[REDACTED]" if SECRET_KEY.search(str(key)) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def get_path(data: Any, dotted_path: str) -> Any:
    """Read a dotted JSON path; numeric components address list indices."""
    if dotted_path in ("", "$", None):
        return data
    current = data
    for component in str(dotted_path).split("."):
        if isinstance(current, dict) and component in current:
            current = current[component]
        elif isinstance(current, list) and component.isdigit():
            current = current[int(component)]
        else:
            raise KeyError(f"JSON path not found: {dotted_path}")
    return current


def make_api_url(base_url: str, relative_path: str) -> str:
    """Join only a same-origin relative path to the documented API base."""
    base = urlsplit(base_url)
    path = urlsplit(relative_path)
    if base.scheme != "https" or not base.netloc:
        raise ValueError("api.base_url must be an HTTPS URL")
    if path.scheme or path.netloc or relative_path.startswith("//"):
        raise ValueError("API paths must be relative to api.base_url")
    if ".." in path.path.split("/"):
        raise ValueError("API path traversal is not allowed")
    base_root = f"https://{base.netloc}"
    return base_root + "/" + relative_path.lstrip("/")


def safe_filename(match_id: str) -> str:
    readable = re.sub(r"[^A-Za-z0-9_.-]+", "_", match_id).strip("._-")[:48]
    digest = hashlib.sha256(match_id.encode("utf-8")).hexdigest()[:12]
    return f"{readable or 'match'}-{digest}.json"


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    for key in ("api", "auth", "pagination", "list_response"):
        if key not in config or not isinstance(config[key], dict):
            raise ValueError(f"Config requires object: {key}")

    api = config["api"]
    for key in ("base_url", "list_path", "detail_path_template"):
        value = api.get(key)
        if not isinstance(value, str) or not value or "REPLACE" in value:
            raise ValueError(f"Configure api.{key} from the official API guide")
    make_api_url(api["base_url"], api["list_path"])
    make_api_url(api["base_url"], api["detail_path_template"].replace("{match_id}", "example"))

    if "{match_id}" not in api["detail_path_template"]:
        raise ValueError("api.detail_path_template must contain {match_id}")

    response_cfg = config["list_response"]
    if not response_cfg.get("items_path") or "REPLACE" in response_cfg["items_path"]:
        raise ValueError("Configure list_response.items_path from the official API guide")
    if not response_cfg.get("match_id_path") or "REPLACE" in response_cfg["match_id_path"]:
        raise ValueError("Configure list_response.match_id_path from the official API guide")

    pagination = config["pagination"]
    if pagination.get("mode") not in ("offset", "page"):
        raise ValueError("pagination.mode must be offset or page")
    if int(pagination.get("page_size", 100)) < 1:
        raise ValueError("pagination.page_size must be positive")
    if not pagination.get("limit_param"):
        raise ValueError("pagination.limit_param must be configured")
    if pagination["mode"] == "offset" and not pagination.get("offset_param"):
        raise ValueError("pagination.offset_param is required for offset pagination")
    if pagination["mode"] == "page" and not pagination.get("page_param"):
        raise ValueError("pagination.page_param is required for page pagination")

    return config


def build_headers(auth_cfg: dict[str, Any]) -> dict[str, str]:
    auth_type = auth_cfg.get("type", "bearer")
    if auth_type == "none":
        return {"Accept": "application/json"}
    if auth_type != "bearer":
        raise ValueError("Supported auth.type values are bearer or none")
    env_name = auth_cfg.get("token_env", "DECIMAL_API_TOKEN")
    token = os.environ.get(env_name)
    if not token:
        raise ValueError(
            f"Missing API credential environment variable {env_name}; "
            "never put credentials in the config or repository"
        )
    return {"Accept": "application/json", "Authorization": f"Bearer {token}"}


def request_json(
    url: str,
    headers: dict[str, str],
    params: dict[str, Any] | None,
    timeout: float,
    retries: int,
) -> Any:
    last_message = "request failed"
    for attempt in range(retries + 1):
        try:
            response = requests.get(
                url,
                headers=headers,
                params=params,
                timeout=timeout,
            )
            if response.status_code in TRANSIENT_STATUS and attempt < retries:
                retry_after = response.headers.get("Retry-After")
                try:
                    wait = min(30.0, max(0.5, float(retry_after))) if retry_after else min(20.0, 1.5 ** attempt)
                except ValueError:
                    wait = min(20.0, 1.5 ** attempt)
                time.sleep(wait)
                continue
            if response.status_code in (401, 403):
                raise PermissionError(
                    f"API access denied (HTTP {response.status_code}); check the "
                    "separate production API agreement and credentials"
                )
            response.raise_for_status()
            try:
                return response.json()
            except requests.JSONDecodeError as exc:
                raise ValueError(f"Expected JSON response from {urlsplit(url).netloc}") from exc
        except PermissionError:
            raise
        except (requests.RequestException, ValueError) as exc:
            last_message = f"{type(exc).__name__}: {exc}"
            if attempt >= retries:
                break
            time.sleep(min(20.0, 1.5 ** attempt))
    raise RuntimeError(last_message)


def fetch_detail(
    item: dict[str, Any],
    match_id: str,
    config: dict[str, Any],
    headers: dict[str, str],
    timeout: float,
    retries: int,
) -> dict[str, Any]:
    api = config["api"]
    path = api["detail_path_template"].replace("{match_id}", quote(match_id, safe=""))
    url = make_api_url(api["base_url"], path)
    params = config.get("detail_params", {})
    data = request_json(url, headers, params, timeout, retries)
    return {
        "source_match_id": match_id,
        "list_record": redact(item),
        "detail": redact(data),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="api_config.json")
    parser.add_argument("--limit", type=int, default=1000)
    parser.add_argument("--concurrency", type=int, default=2)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--retries", type=int, default=4)
    parser.add_argument("--delay", type=float, default=0.25)
    parser.add_argument("--output", default="data/authorized-api")
    parser.add_argument(
        "--authorized",
        action="store_true",
        help="Confirm written authorization and production API credentials are in place.",
    )
    args = parser.parse_args()

    if not args.authorized:
        parser.error(
            "Refusing to run without --authorized. Use only with written permission "
            "and official production API documentation/credentials."
        )
    if not 1 <= args.limit <= 1000:
        parser.error("--limit must be between 1 and 1000")
    if not 1 <= args.concurrency <= 3:
        parser.error("--concurrency must be between 1 and 3")
    if args.timeout <= 0 or args.retries < 0 or args.delay < 0:
        parser.error("timeout must be positive; retries/delay cannot be negative")

    try:
        config = load_config(Path(args.config))
        headers = build_headers(config["auth"])
    except Exception as exc:
        print(f"[configuration error] {exc}", file=sys.stderr)
        return 2

    pagination = config["pagination"]
    response_cfg = config["list_response"]
    api = config["api"]
    page_size = min(1000, int(pagination.get("page_size", 100)))
    static_params = dict(pagination.get("static_params", {}))
    base_out = Path(args.output) / f"run-{utc_stamp()}"
    matches_out = base_out / "matches"
    pages_out = base_out / "list-pages"
    matches_out.mkdir(parents=True, exist_ok=False)
    pages_out.mkdir(parents=True, exist_ok=True)

    started = utc_stamp()
    collected: list[tuple[str, dict[str, Any], int]] = []
    seen: set[str] = set()
    errors: list[dict[str, Any]] = []
    offset = int(pagination.get("start_offset", 0))
    page = int(pagination.get("start_page", 1))
    list_url = make_api_url(api["base_url"], api["list_path"])

    print(f"[+] Collecting at most {args.limit} records from documented API")
    print(f"[+] API host: {urlsplit(api['base_url']).netloc}")
    print(f"[+] Concurrency: {args.concurrency}")

    while len(collected) < args.limit:
        params = dict(static_params)
        params[pagination["limit_param"]] = min(page_size, args.limit - len(collected))
        if pagination["mode"] == "offset":
            params[pagination["offset_param"]] = offset
        else:
            params[pagination["page_param"]] = page

        try:
            payload = request_json(
                list_url, headers, params, args.timeout, args.retries
            )
            write_page = redact(payload)
            page_file = pages_out / f"page-{page:04d}.json"
            page_file.write_text(
                json.dumps(write_page, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            items = get_path(payload, response_cfg["items_path"])
            if not isinstance(items, list):
                raise ValueError("Configured list_response.items_path is not a JSON array")
        except Exception as exc:
            errors.append(
                {"stage": "list", "page": page, "offset": offset, "error": str(exc)}
            )
            print(f"[!] List request failed: {exc}", file=sys.stderr)
            break

        if not items:
            print("[+] API returned an empty page; pagination complete")
            break

        new_count = 0
        for item in items:
            try:
                match_id = str(get_path(item, response_cfg["match_id_path"]))
            except Exception:
                errors.append({"stage": "list_item", "page": page, "error": "match ID path missing"})
                continue
            if not match_id or match_id == "None" or match_id in seen:
                continue
            seen.add(match_id)
            collected.append((match_id, item, page))
            new_count += 1
            if len(collected) >= args.limit:
                break

        print(f"[+] Page {page}: received {len(items)} items, added {new_count}, total {len(collected)}")
        if len(items) < params[pagination["limit_param"]] or new_count == 0:
            break

        if pagination["mode"] == "offset":
            offset += len(items)
        else:
            page += 1
        if args.delay:
            time.sleep(args.delay)

    manifest_path = base_out / "manifest.jsonl"
    manifest_rows: list[dict[str, Any]] = []

    def worker(entry: tuple[str, dict[str, Any], int]) -> dict[str, Any]:
        match_id, item, source_page = entry
        record = fetch_detail(
            item, match_id, config, headers, args.timeout, args.retries
        )
        file_name = safe_filename(match_id)
        (matches_out / file_name).write_text(
            json.dumps(record, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return {
            "source_match_id": match_id,
            "source_page": source_page,
            "file": str(Path("matches") / file_name),
            "status": "ok",
        }

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        future_map = {pool.submit(worker, entry): entry for entry in collected}
        for future in concurrent.futures.as_completed(future_map):
            entry = future_map[future]
            try:
                row = future.result()
            except Exception as exc:
                row = {
                    "source_match_id": entry[0],
                    "source_page": entry[2],
                    "status": "error",
                    "error": str(exc),
                }
                errors.append({"stage": "detail", **row})
            manifest_rows.append(row)

    manifest_rows.sort(key=lambda row: row.get("source_page", 0))
    with manifest_path.open("w", encoding="utf-8") as handle:
        for row in manifest_rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    errors_path = base_out / "errors.jsonl"
    with errors_path.open("w", encoding="utf-8") as handle:
        for row in errors:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary = {
        "started_at_utc": started,
        "finished_at_utc": utc_stamp(),
        "requested_limit": args.limit,
        "listed_unique_matches": len(collected),
        "detail_success": sum(row.get("status") == "ok" for row in manifest_rows),
        "detail_errors": sum(row.get("status") == "error" for row in manifest_rows),
        "list_or_item_errors": len(errors) - sum(row.get("stage") == "detail" for row in errors),
        "api_host": urlsplit(api["base_url"]).netloc,
        "pagination_mode": pagination["mode"],
        "output_directory": str(base_out),
        "credentials_saved": False,
        "written_authorization_acknowledged": True,
    }
    (base_out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if summary["detail_errors"] == 0 and len(collected) else 1


if __name__ == "__main__":
    raise SystemExit(main())
