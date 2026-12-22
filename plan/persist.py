"""Preview a dated week, then publish only the explicitly approved revision."""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from dashboard import query
from plan import checkout, context, garmin_workout
from plan.config import (
    DEFAULT_CONFIG, GYM_CLOSED, HYROX_DIVISION, HYROX_STANDARDS,
    TRAVEL_DAYS, TREK_DAYS, PlanConfig,
)
from plan.models import PlannedBlock, PlannedWeek

logger = logging.getLogger(__name__)

_DAY_INDEX = {
    "Monday": 0, "Tuesday": 1, "Wednesday": 2, "Thursday": 3,
    "Friday": 4, "Saturday": 5, "Sunday": 6,
}


def _to_rows(week: PlannedWeek, week_start: date) -> list[dict[str, Any]]:
    """Map a validated ``PlannedWeek`` to ``planned_sessions`` rows."""
    rows: list[dict[str, Any]] = []
    for s in week.sessions:
        session_date = week_start + timedelta(days=_DAY_INDEX[s.day])
        rows.append(
            {
                "week_start": week_start.isoformat(),
                "session_date": session_date.isoformat(),
                "session_type": s.session_type,
                "title": s.title,
                "zone": s.zone,
                "intensity": s.intensity,
                "prescription": {
                    "detail": s.prescription,
                    "duration_min": s.duration_min,
                    "distance_m": s.distance_m,
                    "steps": [step.model_dump() for step in s.steps],
                    "why": s.why,
                    "priority": s.priority,
                    "effort": s.effort,
                    "success": s.success,
                    "race_day": s.race_day,
                },
                "purpose": s.purpose,
                "hyrox_focus": s.hyrox_focus,
            }
        )
    return rows


def _validate_week(
    week: PlannedWeek, start: date, cfg: PlanConfig, entries: list[dict] | None = None
) -> None:
    if [s.day for s in week.sessions] != list(_DAY_INDEX):
        raise ValueError("Expected Monday through Sunday exactly once and in order.")
    races = [r for r in cfg.races if start <= r.date < start + timedelta(days=7)]
    feedback = checkout.merge_checkouts(checkout.load_checkouts(), entries or [])
    gates = {
        gate.lift.replace("-", "_").replace(" ", "_"): gate
        for gate in checkout.lift_gates(feedback or [], start)
    }
    for race in races:
        if race.end_date and race.end_date != race.date:
            raise ValueError("Confirm the individual race day before releasing race week.")
    ctx_phase = context._week_context(start, cfg).phase_name
    marked = {start + timedelta(days=i) for i, s in enumerate(week.sessions) if s.race_day}
    if marked != {r.date for r in races}:
        raise ValueError("Race markers disagree with the calendar.")
    for index, session in enumerate(week.sessions):
        day = start + timedelta(days=index)
        kinds = {step.kind for step in session.steps}
        if session.session_type == "rest" and (session.steps or session.intensity != "easy"):
            raise ValueError(f"{day}: rest must have no workout.")
        if session.session_type == "run" and "run" not in kinds:
            raise ValueError(f"{day}: missing running steps.")
        if session.race_day and session.session_type not in ("run", "sim"):
            raise ValueError(f"{day}: expected a race workout.")
        if day in TRAVEL_DAYS + TREK_DAYS and session.session_type != "rest":
            raise ValueError(f"{day}: no additional workout on travel or trek days.")
        if day in GYM_CLOSED and kinds.intersection({"strength", "station"}):
            raise ValueError(f"{day}: gym closed.")
        if session.intensity == "hard" and index and week.sessions[index-1].intensity == "hard":
            raise ValueError(f"{day}: adjacent hard days.")
        for race in cfg.races:
            last = race.end_date or race.date
            if last < day <= last + timedelta(days=race.recovery_days):
                if session.intensity != "easy" or kinds.intersection({"strength", "station"}):
                    raise ValueError(f"{day}: protected post-race recovery.")
            if 0 < (race.date - day).days <= 2 and session.intensity == "hard":
                raise ValueError(f"{day}: protect the race approach.")
        for step in session.steps:
            if step.kind == "station":
                if step.station_id not in HYROX_STANDARDS:
                    raise ValueError(f"{day}: unknown Open station.")
                if step.load != HYROX_STANDARDS[step.station_id]:
                    raise ValueError(f"{day}: use the exact Open standard.")
                if index in (3, 4) and step.station_id in ("sled_push", "sled_pull"):
                    raise ValueError(f"{day}: sleds unavailable.")
            if step.kind != "strength":
                continue
            if not step.lift_id or not step.load_action:
                raise ValueError(f"{day}: specify lift_id and load_action.")
            gate = gates.get(step.lift_id)
            if step.load_action == "progress" and (
                not gate or not gate.may_step or races
                or ctx_phase in ("travel", "recovery", "peak")
            ):
                raise ValueError(f"{day}: progression requires an eligible check-out.")
            if gate and step.load_action == "repeat" and any(
                reason.startswith(("pain", "0 reps", "technique broke", "next-day"))
                for reason in gate.reasons
            ):
                raise ValueError(f"{day}: reduce demand or omit after adverse feedback.")
            if step.lift_id == "overhead_press" or "overhead press" in step.metric.lower():
                if (step.load_action != "technique" or step.working_weight is None
                        or step.implement != "barbell" or step.working_weight >= 62.5
                        or "rir" not in (step.target or "").lower()):
                    raise ValueError(f"{day}: light barbell technique press only.")
        if garmin_workout.has_run_steps(session):
            garmin_workout.build_workout(session, day)


def _proposal(
    block: PlannedBlock, cfg: PlanConfig, today: date, entries: list[dict] | None = None
) -> dict[str, Any]:
    start = block.block_start
    if not start or start.weekday() or start < today:
        raise ValueError("Supply a non-stale Monday block_start. Never re-date an old draft.")
    if block.division != HYROX_DIVISION:
        raise ValueError(f"Expected {HYROX_DIVISION}.")
    if not 1 <= len(block.weeks) <= cfg.block_weeks:
        raise ValueError("Expected one to four proposed weeks.")
    week = block.weeks[0]
    _validate_week(week, start, cfg, entries)
    ctx = context._week_context(start, cfg)
    return {
        "header": {
            "week_start": start.isoformat(),
            "target_race": ctx.race_name or "none",
            "race_date": ctx.race_date.isoformat() if ctx.race_date else None,
            "phase": ctx.phase_name,
            "weeks_to_race": ctx.weeks_remaining,
            "model": "reviewed-week",
            "input_summary": {
                "division": block.division,
                "intent": week.intent,
                "objective": week.objective,
                "week_success": week.week_success,
            },
            "rationale": week.rationale,
            "methodology": week.methodology,
        },
        "sessions": _to_rows(week, start),
    }


def persist(
    path: Path, cfg: PlanConfig = DEFAULT_CONFIG, approval: str = ""
) -> int:
    """Preview one week or publish an explicitly approved unchanged preview.

    Parameters
    ----------
    path, cfg, approval
        Dated proposal, planning settings and optional reviewed digest.

    Returns
    -------
    int
        Number published, zero for preview.
    """
    block = PlannedBlock.model_validate_json(path.read_text(encoding="utf-8"))
    if not block.block_start:
        raise ValueError("A dated draft is required.")
    client = query.get_supabase_client()
    entries = checkout.app_entries(client, block.block_start)
    proposal = _proposal(block, cfg, date.today(), entries)
    start = proposal["header"]["week_start"]
    current = client.table("training_plan_weeks").select("generated_at").eq(
        "week_start", start
    ).execute().data
    previous = current[0]["generated_at"] if current else None
    proposal["previous"] = previous
    digest = hashlib.sha256(json.dumps(proposal, sort_keys=True).encode()).hexdigest()
    if not approval:
        old = query.fetch_planned_sessions(client, start)
        week = block.weeks[0]
        if not (week.intent and week.objective and week.week_success) or any(
            not (s.priority and s.effort and s.success) for s in week.sessions
        ):
            print("Coaching review: incomplete week or session cues. "
                  "Review intent, objective, week_success, priority, effort and success.")
        print("Currently scheduled:", old.to_json(orient="records"))
        print("Proposed first week only:", json.dumps(proposal, indent=2))
        for session, row in zip(block.weeks[0].sessions, proposal["sessions"]):
            if garmin_workout.has_run_steps(session):
                workout = garmin_workout.build_workout(session, date.fromisoformat(row["session_date"]))
                print("Watch preview:", json.dumps(workout, indent=2))
        print("Approval digest:", digest)
        return 0
    if approval != digest:
        raise ValueError("Preview changed. Review again before approval.")
    client.rpc("publish_training_week", {"proposal": proposal, "revision": digest}).execute()
    return len(proposal["sessions"])


def main() -> None:
    """Preview by default.

    Examples
    --------
    python -m plan.persist data/draft.json
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", nargs="?", default=str(context.PLAN_FILE))
    parser.add_argument("--approve", default="", help="Explicitly reviewed first-week digest")
    args = parser.parse_args()
    persist(Path(args.path), approval=args.approve)


if __name__ == "__main__":
    main()
