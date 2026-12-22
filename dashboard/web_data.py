"""Export only public training facts for the Pages application."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
from dotenv import load_dotenv

from dashboard import adherence, query, strength_metrics
from dashboard.activity_metrics import RUN_TYPES
from dashboard.objectives import _BUDGET
from plan.checkout import session_items
from plan.routines import routine_ids
from plan.config import DEFAULT_CONFIG, HYROX_STANDARDS

ROOT = Path(__file__).resolve().parents[1]


def _records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    return json.loads(frame.to_json(orient="records", date_format="iso"))


def _activities(frame: pd.DataFrame) -> list[dict[str, Any]]:
    rows = []
    for row in _records(frame):
        kind = row["activity_type"]
        if row.get("is_multisport"):
            kind = "multi_sport"
        seconds = row["duration_s"]
        km = (row["distance_m"] or 0) / 1000 if kind in RUN_TYPES else 0
        rows.append({
            "day": row["start_time_local"][:10], "kind": kind,
            "km": round(km, 3), "min": round((seconds or 0) / 60, 1),
            "hr": row["avg_hr"], "gain": row["elevation_gain_m"],
            "pace": round(seconds / km) if km and seconds else None,
            "load": row["training_load"],
        })
    return sorted(rows, key=lambda row: row["day"])


def _public_steps(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result = []
    for step in steps:
        fields = ("metric", "target", "load", "phase", "kind", "technique")
        public = {k: step.get(k) for k in fields}
        block = step.get("start_block")
        if block:
            public["start_block"] = {
                key: block.get(key) for key in (
                    "title", "timing", "optional", "purpose", "effort",
                    "duration_min", "preparation",
                )
            }
        result.append(public)
    return result


def _sessions(planned: pd.DataFrame, activities: pd.DataFrame, today: date) -> list[dict]:
    result = []
    for row in _records(adherence.score_sessions(planned, activities, today)):
        rx = row["prescription"] or {}
        steps = rx.get("steps") or []
        result.append({
            "day": row["session_date"][:10], "title": row["title"],
            "routines": routine_ids(
                date.fromisoformat(row["session_date"][:10]), row["session_type"], rx
            ),
            "purpose": row.get("purpose"), "intensity": row["intensity"],
            "priority": rx.get("priority"), "effort": rx.get("effort"),
            "success": rx.get("success"), "key": row["is_key"],
            "rest": row["session_type"] == "rest", "km": row["planned_km"],
            "comparison": row["status_detail"],
            "status": row["status"], "min": rx.get("duration_min"),
            "detail": rx.get("detail"), "why": rx.get("why"),
            "steps": _public_steps(steps),
            "items": session_items(row["title"], steps),
        })
    return result


def _benchmarks(frame: pd.DataFrame) -> list[dict[str, Any]]:
    result = []
    for row in reversed(_records(frame)):
        if row["kind"] != "benchmark":
            continue
        body = row["body"] or {}
        splits = body.get("splits") or {}
        public = {key: body.get(key) for key in ("format", "time", "run", "zone")}
        public["splits"] = {key: splits[key] for key in _BUDGET if key in splits}
        result.append({"day": row["day"], "kind": "benchmark", "body": public})
    return result


def _briefs(frame: pd.DataFrame) -> dict[str, dict[str, Any]]:
    briefs = {}
    for row in _records(frame):
        summary = row.get("input_summary") or {}
        briefs[row["week_start"][:10]] = {
            "phase": row["phase"], "why": row["rationale"],
            "principle": row["methodology"],
            "intent": summary.get("intent"), "objective": summary.get("objective"),
            "success": summary.get("week_success"),
        }
    return briefs


def _lifts(sets: pd.DataFrame, activities: pd.DataFrame) -> list[dict]:
    clean = strength_metrics.prepare_sets(sets, activities)
    return [
        {"day": row["day"][:10], "name": row["label"],
         "kg": row["weight_kg"], "reps": row["reps"]}
        for row in _records(clean) if row["settled"] and row["reps"]
    ]


def main() -> None:
    """Generate the standalone public snapshot.

    Examples
    --------
    python -m dashboard.web_data
    """
    load_dotenv(ROOT / ".env")
    client = query.get_supabase_client()
    today = date.today()
    activities = query.fetch_activities(client)
    planned = query._fetch_all(
        client, "planned_sessions",
        "week_start,session_date,session_type,title,intensity,purpose,prescription", "session_date",
    )
    wellness = query._fetch_all(client, "garmin_daily_wellness", "date,resting_hr", "date")
    readiness = query._fetch_all(
        client, "garmin_training_readiness", "date,ts,context,score,sleep_score", "ts"
    )
    latest = readiness.sort_values("ts").drop_duplicates("date", keep="last")
    recovery = query.fetch_hrv(client).merge(wellness, on="date", how="outer")
    recovery = recovery.merge(latest, on="date", how="outer").sort_values("date")
    snapshot = {
        "asOf": today.isoformat(),
        "activities": _activities(activities),
        "briefs": _briefs(query._fetch_all(
            client, "training_plan_weeks",
            "week_start,phase,rationale,methodology,input_summary", "week_start",
        )),
        "sessions": _sessions(planned, activities, today),
        "sets": _lifts(query.fetch_exercise_sets(client), activities),
        "recovery": _records(recovery),
        "weight": _records(query.fetch_body_composition(client).reindex(
            columns=["measured_at_local", "weight_kg"])),
        "races": [
            {"day": r.date.isoformat(), "end": (r.end_date or r.date).isoformat(),
             "event": r.event or r.name, "goal": r.goal, "priority": r.priority,
             "division": r.division, "result": r.result}
            for r in DEFAULT_CONFIG.races
        ],
        "stations": [{"id": name, "standard": HYROX_STANDARDS[name], "seconds": value}
                     for name, value in _BUDGET.items()],
        "entries": _benchmarks(query._fetch_all(
            client, "athlete_entries", "day,kind,body", "day"
        )),
    }
    out = ROOT / "web" / "public" / "training.json"
    out.write_text(json.dumps(snapshot, allow_nan=False, ensure_ascii=False), encoding="utf-8")
    print(f"Generated {len(snapshot['activities'])} activities and {len(snapshot['sessions'])} sessions.")


if __name__ == "__main__":
    main()
