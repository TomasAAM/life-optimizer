"""Shared running history and private review inputs."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median
from typing import Any

import pandas as pd

from dashboard import adherence, query
from dashboard.activity_metrics import RUN_TYPES
from plan.phase import current_monday


@dataclass(frozen=True)
class TrainingWeek:
    """Standalone running exposure for one local calendar week.

    Parameters
    ----------
    start, km, minutes, longest, simulations
        Monday, running distance, duration, longest run minutes and uncertain records.
    """

    start: date
    km: float
    minutes: int
    longest: int
    simulations: int


def running_history(activities: pd.DataFrame, today: date) -> list[TrainingWeek]:
    """Summarize four complete weeks and the current partial week when applicable.

    Parameters
    ----------
    activities, today
        Garmin summaries and inclusive local date.

    Returns
    -------
    list of TrainingWeek
        Oldest first. Weeks without evidence are omitted.
    """
    first = current_monday(today + timedelta(days=1)) - timedelta(weeks=4)
    days = adherence.day_actuals(activities)
    longest: dict[date, float] = {}
    for row in activities.to_dict("records"):
        if row["activity_type"] not in RUN_TYPES or row.get("is_multisport") is True:
            continue
        day = date.fromisoformat(str(row["start_time_local"])[:10])
        seconds = row.get("duration_s")
        if pd.notna(seconds):
            longest[day] = max(longest.get(day, 0), float(seconds))
    history = []
    while first <= today:
        dates = [d for d in days if first <= d <= min(today, first + timedelta(days=6))]
        if dates:
            history.append(TrainingWeek(
                first, round(sum(days[d].run_km for d in dates), 1),
                round(sum(days[d].run_seconds or 0 for d in dates) / 60),
                round(max(longest.get(d, 0) for d in dates) / 60),
                sum(days[d].multisport for d in dates),
            ))
        first += timedelta(weeks=1)
    return history


def _latest(frame: pd.DataFrame, column: str, fields: list[str], today: date) -> str:
    if frame.empty:
        return "unknown"
    eligible = frame[frame[column].astype(str).str[:10] <= today.isoformat()]
    if eligible.empty:
        return "unknown"
    row = eligible.sort_values(column).iloc[-1]
    return " ".join(f"{key}={row[key]}" for key in [column, *fields])


def private_review(client: Any, activities: pd.DataFrame, today: date) -> str:
    """Collect dated facts before generating a proposal.

    Parameters
    ----------
    client, activities, today
        Existing read client, Garmin summaries and local date.

    Returns
    -------
    str
        Private planning context. Never pass this text to the dashboard.
    """
    history = running_history(activities, today)
    complete = [w for w in history if w.start + timedelta(days=6) <= today]
    lines = [f"PRIVATE REVIEW through {today}. Missing records are unknown."]
    if activities.empty or str(activities["start_time_local"].max())[:10] < today.isoformat():
        lines.append("No activity synced today. Verify directly before treating gaps as missed.")
    if len(complete) >= 3:
        lines.append(f"Recent median {median(w.km for w in complete):.1f} standalone km/week. "
                     "Use as a reference only. Adjust for travel, symptoms and simulation load.")
    first = current_monday(today) - timedelta(weeks=4)
    planned = query.fetch_planned_sessions_between(
        client, first.isoformat(), current_monday(today).isoformat()
    )
    scores = adherence.score_sessions(planned, activities, today)
    weeks = adherence.weekly_adherence(scores, activities, today)
    for week in history:
        lines.append(f"{week.start}: {week.km} km in {week.minutes} min, "
                     f"longest {week.longest} min, uncertain multisport days {week.simulations}.")
    for summary in weeks:
        lines.append(f"{summary.week_start} planned {summary.planned_km:.1f} km. "
                     + " | ".join(summary.misses))
    lines.extend([
        _latest(activities, "start_time_local", ["activity_type"], today),
        _latest(query.fetch_hrv(client), "date", ["hrv_status", "hrv_weekly_avg"], today),
        _latest(query.fetch_readiness(client), "ts", ["score", "recovery_time_h"], today),
        _latest(query.fetch_body_composition(client), "measured_at_local", ["weight_kg"], today),
    ])
    sets = query.fetch_exercise_sets(client)
    if not sets.empty:
        recent = sets[
            (sets["probability_pct"] == 100)
            & (sets["start_time"].astype(str).str[:10] >= first.isoformat())
            & (sets["start_time"].astype(str).str[:10] <= today.isoformat())
            & sets["weight_kg"].notna()
        ]
        for name, group in recent.groupby("exercise_name"):
            lines.append(f"{name}: " + _latest(group, "start_time", ["weight_kg", "reps"], today))
    return "\n".join(lines)
