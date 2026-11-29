#!/usr/bin/env python3
"""Collect up to 1,000 matches from an explicitly authorized cricket data API.

No vendor endpoint guesses are embedded. Configure this client only from the
provider's official production API guide, with written permission and
production API credentials. It is not a website scraper.

Features: HTTPS/same-origin paths, env-only credentials, offset/page/cursor
pagination, bounded detail concurrency, transient retries, raw JSON retention
(with secret-like fields redacted), manifest, errors and run summary.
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
    if isinstance(value, dict):
        return {
            str(key): "[REDACTED]" if SECRET_KEY.search(str(key)) else redact(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def get_path(data: Any, dotted_path: str) -> Any:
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
    base = urlsplit(base_url)
    path = urlsplit(relative_path)
    if base.scheme != "https" or not base.netloc or base.path not in ("", "/"):
        raise ValueError("api.base_url must be an HTTPS origin without a path")
    if path.scheme or path.netloc or relative_path.startswith("//"):
        raise ValueError("API paths must be relative to api.base_url")
    if ".." in path.path.split("/"):
        raise ValueError("API path traversal is not allowed")
    return f"https://{base.netloc}/{relative_path.lstrip('/')}"


def safe_filename(match_id: str) -> str:
    readable = re.sub(r"[^A-Za-z0-9_.-]+", "_", match_id).strip("._-")[:48]
    digest = hashlib.sha256(match_id.encode("utf-8")).hexdigest()[:12]
    return f"{readable or 'match'}-{digest}.json"


def load_config(path: Path) -> dict[str, Any]:
    config = json.loads(path.read_text(encoding="utf-8"))
    for key in ("api", "auth", "pagination", "list_response"):
        if not isinstance(config.get(key), dict):
            raise ValueError(f"Config requires object: {key}")

    api = config["api"]
    for key in ("base_url", "list_path"):
        value = api.get(key)
        if not isinstance(value, str) or not value or "REPLACE" in value:
            raise ValueError(f"Configure api.{key} from the official API guide")
    make_api_url(api["base_url"], api["list_path"])

    detail_template = api.get("detail_path_template")
    if detail_template:
        if "{match_id}" not in detail_template or "REPLACE" in detail_template:
            raise ValueError("detail_path_template must be an official path containing {match_id}")
        make_api_url(api["base_url"], detail_template.replace("{match_id}", "example"))

    response_cfg = config["list_response"]
    for key in ("items_path", "match_id_path"):
        value = response_cfg.get(key)
        if not isinstance(value, str) or not value or "REPLACE" in value:
            raise ValueError(f"Configure list_response.{key} from the official API guide")

    pagination = config["pagination"]
    mode = pagination.get("mode")
    if mode not in ("offset", "page", "cursor"):
        raise ValueError("pagination.mode must be offset, page, or cursor")
    if int(pagination.get("page_size", 100)) < 1:
        raise ValueError("pagination.page_size must be positive")
    if mode in ("offset", "page") and not pagination.get("limit_param"):
        raise ValueError("limit_param is required for offset/page pagination")
    if mode == "offset" and not pagination.get("offset_param"):
        raise ValueError("offset_param is required for offset pagination")
    if mode == "page" and not pagination.get("page_param"):
        raise ValueError("page_param is required for page pagination")
    if mode == "cursor" and (
        not pagination.get("cursor_param") or not pagination.get("next_cursor_path")
    ):
        raise ValueError("cursor_param and next_cursor_path are required for cursor pagination")
    return config


def build_headers(auth_cfg: dict[str, Any]) -> dict[str, str]:
    auth_type = auth_cfg.get("type", "bearer")
    headers = {"Accept": "application/json"}
    if auth_type == "none":
        return headers
    env_name = auth_cfg.get("token_env", "DECIMAL_API_TOKEN")
    token = os.environ.get(env_name)
    if not token:
        raise ValueError(
            f"Missing API credential environment variable {env_name}; "
            "never put credentials in config or GitHub"
        )
    if auth_type == "bearer":
        headers["Authorization"] = f"Bearer {token}"
    elif auth_type == "header":
        header_name = auth_cfg.get("header_name")
        if not header_name:
            raise ValueError("auth.header_name must come from the official API guide")
        headers[header_name] = token
    else:
        raise ValueError("auth.type must be bearer, header, or none")
    return headers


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
            response = requests.get(url, headers=headers, params=params, timeout=timeout)
            if response.status_code in (401, 403):
                raise PermissionError(
                    f"API access denied (HTTP {response.status_code}); verify the "
                    "separate production API agreement and credentials"
                )
            if response.status_code in TRANSIENT_STATUS and attempt < retries:
                retry_after = response.headers.get("Retry-After")
                try:
                    delay = min(30.0, max(0.5, float(retry_after))) if retry_after else min(20.0, 1.5 ** attempt)
                except ValueError:
                    delay = min(20.0, 1.5 ** attempt)
                time.sleep(delay)
                continue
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


def fetch_one(
    entry: tuple[str, dict[str, Any], int],
    config: dict[str, Any],
    headers: dict[str, str],
    timeout: float,
    retries: int,
    matches_dir: Path,
) -> dict[str, Any]:
    match_id, list_item, source_page = entry
    detail_template = config["api"].get("detail_path_template")
    detail_data = None
    status = "list_only"
    if detail_template:
        detail_path = detail_template.replace("{match_id}", quote(match_id, safe=""))
        detail_url = make_api_url(config["api"]["base_url"], detail_path)
        detail_data = request_json(
            detail_url, headers, config.get("detail_params", {}), timeout, retries
        )
        status = "ok"

    record = {
        "source": "authorized_provider_api",
        "source_match_id": match_id,
        "list_record": redact(list_item),
        "detail": redact(detail_data),
        "detail_source": "detail_endpoint" if detail_template else "list_endpoint_only",
    }
    filename = safe_filename(match_id)
    (matches_dir / filename).write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return {
        "source_match_id": match_id,
        "source_page": source_page,
        "file": str(Path("matches") / filename),
        "status": status,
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
        help="Confirm written permission and official production API access are in place.",
    )
    args = parser.parse_args()

    if not args.authorized:
        parser.error("Refusing to run without --authorized and provider permission")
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
    mode = pagination["mode"]
    page_size = min(1000, int(pagination.get("page_size", 100)))
    static_params = dict(pagination.get("static_params", {}))
    out_dir = Path(args.output) / f"run-{utc_stamp()}"
    matches_dir = out_dir / "matches"
    pages_dir = out_dir / "list-pages"
    matches_dir.mkdir(parents=True, exist_ok=False)
    pages_dir.mkdir(parents=True, exist_ok=True)

    started = utc_stamp()
    collected: list[tuple[str, dict[str, Any], int]] = []
    seen: set[str] = set()
    errors: list[dict[str, Any]] = []
    offset = int(pagination.get("start_offset", 0))
    page = int(pagination.get("start_page", 1))
    cursor = pagination.get("start_cursor")
    list_url = make_api_url(api["base_url"], api["list_path"])

    print(f"[+] Collecting at most {args.limit} matches from official API host {urlsplit(api['base_url']).netloc}")
    print(f"[+] Pagination={mode}; detail_endpoint={'yes' if api.get('detail_path_template') else 'no'}; concurrency={args.concurrency}")

    while len(collected) < args.limit:
        params = dict(static_params)
        if pagination.get("limit_param"):
            params[pagination["limit_param"]] = min(page_size, args.limit - len(collected))
        if mode == "offset":
            params[pagination["offset_param"]] = offset
        elif mode == "page":
            params[pagination["page_param"]] = page
        elif cursor is not None:
            params[pagination["cursor_param"]] = cursor

        try:
            payload = request_json(list_url, headers, params, args.timeout, args.retries)
            (pages_dir / f"page-{page:04d}.json").write_text(
                json.dumps(redact(payload), ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            items = get_path(payload, response_cfg["items_path"])
            if not isinstance(items, list):
                raise ValueError("Configured list_response.items_path is not a JSON array")
        except Exception as exc:
            errors.append({"stage": "list", "page": page, "error": str(exc)})
            print(f"[!] List request failed: {exc}", file=sys.stderr)
            break

        if not items:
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

        print(f"[+] Page {page}: {len(items)} rows, {new_count} new, total {len(collected)}")

        if len(collected) >= args.limit or new_count == 0:
            break
        if mode in ("offset", "page") and len(items) < page_size:
            break
        if mode == "offset":
            offset += len(items)
        elif mode == "page":
            page += 1
        else:
            try:
                next_cursor = get_path(payload, pagination["next_cursor_path"])
            except Exception:
                next_cursor = None
            if next_cursor in (None, "", cursor):
                break
            cursor = next_cursor
        page += 1 if mode == "cursor" else 0
        if args.delay:
            time.sleep(args.delay)

    manifest_rows: list[dict[str, Any]] = []

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        future_map = {
            pool.submit(fetch_one, entry, config, headers, args.timeout, args.retries, matches_dir): entry
            for entry in collected
        }
        for future in concurrent.futures.as_completed(future_map):
            entry = future_map[future]
            try:
                manifest_rows.append(future.result())
            except Exception as exc:
                row = {
                    "source_match_id": entry[0],
                    "source_page": entry[2],
                    "status": "error",
                    "error": str(exc),
                }
                manifest_rows.append(row)
                errors.append({"stage": "detail", **row})

    manifest_rows.sort(key=lambda row: (row.get("source_page", 0), row.get("source_match_id", "")))
    with (out_dir / "manifest.jsonl").open("w", encoding="utf-8") as handle:
        for row in manifest_rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
    with (out_dir / "errors.jsonl").open("w", encoding="utf-8") as handle:
        for row in errors:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    summary = {
        "started_at_utc": started,
        "finished_at_utc": utc_stamp(),
        "requested_limit": args.limit,
        "listed_unique_matches": len(collected),
        "detail_success": sum(row.get("status") == "ok" for row in manifest_rows),
        "list_only_success": sum(row.get("status") == "list_only" for row in manifest_rows),
        "detail_errors": sum(row.get("status") == "error" for row in manifest_rows),
        "list_or_item_errors": sum(row.get("stage") in ("list", "list_item") for row in errors),
        "api_host": urlsplit(api["base_url"]).netloc,
        "pagination_mode": mode,
        "output_directory": str(out_dir),
        "credentials_saved": False,
        "written_authorization_acknowledged": True,
    }
    (out_dir / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0 if not errors and len(collected) else 1


if __name__ == "__main__":
    raise SystemExit(main())
