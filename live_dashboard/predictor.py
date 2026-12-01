from pathlib import Path
import os
import joblib
import numpy as np
import pandas as pd

ROOT=Path(__file__).resolve().parent

class MultiFormatPredictor:
    def __init__(self):
        configured=Path(os.getenv("MODEL_PATH",str(ROOT/"models"/"multiformat_models.joblib"))).expanduser()
        self.path=(configured if configured.is_absolute() else ROOT/configured).resolve()
        self.bundle=None
        self.load_error=None
        if self.path.is_file():
            try:
                loaded=joblib.load(self.path)
                if not isinstance(loaded,dict) or not isinstance(loaded.get("formats"),dict):
                    raise ValueError("model bundle must contain a formats mapping")
                self.bundle=loaded
            except Exception as exc:self.load_error=type(exc).__name__+": "+str(exc)
        else:
            self.load_error="Model file not found"
    @property
    def loaded(self):
        return isinstance(self.bundle,dict) and isinstance(self.bundle.get("formats"),dict)
    def available_slots(self):
        if not self.loaded:return []
        return sorted(f"{fmt}:{innings}" for fmt,slots in self.bundle["formats"].items() if isinstance(slots,dict) for innings in slots)
    def predict(self,match):
        if not self.loaded:return {"available":False,"reason":"MODEL_NOT_LOADED"}
        try:
            fmt=str(match.get("format_overs") or match.get("overs") or "")
            innings=str(match.get("innings") or ("2" if match.get("target") else "1"))
            formats=self.bundle["formats"]
            fmt_key=fmt if fmt in formats else (int(fmt) if fmt.isdigit() and int(fmt) in formats else None)
            if fmt_key is None or not isinstance(formats.get(fmt_key),dict):
                return {"available":False,"reason":"MODEL_SLOT_NOT_FOUND"}
            slots=formats[fmt_key]
            innings_key=innings if innings in slots else (int(innings) if innings.isdigit() and int(innings) in slots else None)
            if innings_key is None:
                return {"available":False,"reason":"MODEL_SLOT_NOT_FOUND"}
            entry=slots[innings_key]; model=entry["model"]
            features=entry.get("features",self.bundle.get("features",[]))
            maximum=int(fmt); runs=int(match.get("runs") or 0); wickets=int(match.get("wickets") or 0)
            text=str(match.get("overs_text") or match.get("over") or "0.0")
            over,ball=(text.split(".",1)+["0"])[:2]
            legal=min(maximum*6,max(0,int(float(over)))*6+max(0,min(6,int(float(ball or 0)))))
            remaining=max(0,maximum*6-legal); events=list(match.get("last_balls") or [])[-6:]
            recent=[int(x.get("runs") or 0) for x in events]
            wkts=[int(bool(x.get("kind")=="wicket" or x.get("is_wicket"))) for x in events]
            rr=runs/max(legal/6,1/6); target=int(match.get("target") or 0) if innings=="2" else 0
            need=max(0,target-runs) if innings=="2" else 0
            rrr=need/max(remaining/6,1/6) if innings=="2" and remaining else (99 if innings=="2" else 0)
            row={"innings_number":int(innings),"format_overs":maximum,"progress_pct":legal/max(maximum*6,1),
                 "legal_balls_used":legal,"balls_remaining":remaining,"score":runs,"wickets_lost":wickets,
                 "wickets_in_hand":max(0,10-wickets),"current_run_rate":rr,"runs_per_wicket":runs/max(wickets,1),
                 "last_ball_runs":recent[-1] if recent else 0,"last_ball_is_wicket":wkts[-1] if wkts else 0,
                 "last_ball_is_boundary":int(bool(recent and recent[-1]>=4)),"last_ball_is_dot":int(bool(recent and recent[-1]==0)),
                 "last_ball_is_extra":int(bool(events and events[-1].get("kind")=="extra")),
                 "last3_runs":sum(recent[-3:]),"last6_runs":sum(recent),"last3_wickets":sum(wkts[-3:]),
                 "last6_wickets":sum(wkts),"last6_dots":sum(x==0 for x in recent),
                 "last6_boundaries":sum(x>=4 for x in recent),"consecutive_dots":sum(1 for x in reversed(recent) if x==0),
                 "projected_final_by_rr":rr*maximum,"target":target,"runs_needed":need,"required_run_rate":rrr,
                 "rrr_minus_current_rr":rrr-rr,"score_vs_target":runs/max(target,1) if target else 0,
                 "par_score":target*legal/max(maximum*6,1) if target else 0,
                 "runs_ahead_of_par":runs-target*legal/max(maximum*6,1) if target else 0,
                 "runs_needed_per_wicket":need/max(10-wickets,1) if target else 0}
            X=pd.DataFrame([{k:row.get(k,np.nan) for k in features}],columns=features)
            p=float(model.predict_proba(X)[0][1])
            a=match.get("team_a") or match.get("team1"); b=match.get("team_b") or match.get("team2")
            first=match.get("first_batting_team"); current=match.get("current_batting_team")
            if not first and innings=="1":first=current
            if not first and innings=="2" and current and a and b:first=b if current==a else a
            if first not in (a,b):return {"available":False,"reason":"FIRST_BATTING_TEAM_UNKNOWN"}
            other=b if first==a else a; probs={first:round(p*100,1),other:round((1-p)*100,1)}
            return {"available":True,"team_probabilities":probs,"win_a":probs.get(a),"win_b":probs.get(b),
                    "top_team":max(probs,key=probs.get),"confidence_pct":round(max(p,1-p)*100,1),
                    "model_name":entry.get("model_name","XGBoost"),
                    "note":"Estimate on historical virtual matches; not a guaranteed outcome."}
        except KeyError:return {"available":False,"reason":"MODEL_SLOT_NOT_FOUND"}
        except Exception as exc:return {"available":False,"reason":"PREDICTION_ERROR: "+type(exc).__name__+": "+str(exc)[:160]}
