"""App snapshot and planner integration boundaries."""

from datetime import date

import pandas as pd

from dashboard.web_data import _activities, _benchmarks, _briefs
from plan.checkout import lift_gates, merge_checkouts


def test_public_activity_drops_non_training_fields_and_parent_km() -> None:
    """Even a parent labelled running must not contribute to verified distance."""
    frame = pd.DataFrame([{
        "start_time_local": "2026-12-20T09:07:22",
        "activity_type": "running", "is_multisport": True,
        "distance_m": 8996, "duration_s": 4077, "training_load": 401,
        "avg_hr": 178, "elevation_gain_m": 77,
        "activity_name": "Sensitive activity name", "lat": -33.3, "lng": -70.5,
    }])
    assert _activities(frame) == [{
        "day": "2026-12-20", "kind": "multi_sport", "km": 0, "min": 68.0,
        "hr": 178, "gain": 77, "pace": None, "load": 401,
    }]


def test_app_correction_wins_without_overwriting_legacy() -> None:
    """A newer check-out supersedes a local day, while other log types stay separate."""
    legacy = [{"date": "2026-12-16", "items": {}}]
    body = {"items": {"i1": {
        "kind": "lift", "lift_id": "overhead_press", "status": "planned",
        "tech": "solid", "pain": "none", "rir": "4", "next_day": "pending",
    }}}
    entries = [
        {"kind": "availability", "day": "2026-12-16", "body": {}},
        {"kind": "checkout", "day": "2026-12-16", "body": body},
    ]
    days = merge_checkouts(legacy, entries)
    assert days and len(days) == 1
    assert not lift_gates(days, date(2026, 12, 21))[0].may_step
    assert legacy[0]["items"] == {}
    assert merge_checkouts(None, []) is None


def test_public_week_only_exports_coaching_fields() -> None:
    """Keep legacy input summaries private and preserve recovery intent."""
    frame = pd.DataFrame([{
        "week_start": "2026-12-21", "phase": "base", "rationale": "Absorb the race.",
        "methodology": "Reduce volume.", "input_summary": {
            "intent": "recovery", "objective": "Recover", "week_success": "Feel fresh",
            "checkout": "private",
        },
    }])
    assert _briefs(frame)["2026-12-21"] == {
        "phase": "base", "intent": "recovery", "objective": "Recover",
        "success": "Feel fresh", "why": "Absorb the race.", "principle": "Reduce volume.",
    }


def test_public_benchmarks_exclude_feedback() -> None:
    """Only share station times and benchmark metadata."""
    frame = pd.DataFrame([
        {"day": "2026-12-20", "kind": "checkout", "body": {"note": "private"}},
        {"day": "2026-12-21", "kind": "benchmark", "body": {
            "format": "Solo Open", "note": "private",
            "splits": {"ski_erg": 230, "note": "private"},
        }},
    ])
    entries = _benchmarks(frame)
    assert len(entries) == 1
    assert entries[0]["body"]["splits"] == {"ski_erg": 230}
    assert "private" not in str(entries)
