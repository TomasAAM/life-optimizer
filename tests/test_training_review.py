"""Regression cases for race priority, evidence quality and weekly approvals."""

from dataclasses import replace
from datetime import date, timedelta

import pandas as pd
import pytest

from dashboard import adherence
from dashboard.objectives import objectives_html
from plan import checkout, context, persist
from plan.config import DEFAULT_CONFIG, HYROX_DIVISION, HYROX_STANDARDS
from plan.models import PlannedBlock, Step
from plan.review import running_history

_START = date(2026, 12, 21)


def _block(start: date = _START) -> PlannedBlock:
    return PlannedBlock.model_validate({
        "block_start": start,
        "division": HYROX_DIVISION,
        "weeks": [{
            "rationale": "Recover", "methodology": "Easy",
            "sessions": [
                dict(day=(start + timedelta(days=i)).strftime("%A"), session_type="rest",
                     title="Rest", intensity="easy", prescription="Rest",
                     purpose="Recovery", why="Recover", steps=[])
                for i in range(7)
            ],
        }],
    })


def test_consecutive_race_windows() -> None:
    weeks = [
        context._week_context(date(2027, 2, 15) + timedelta(weeks=i), DEFAULT_CONFIG)
        for i in range(3)
    ]
    assert [w.phase_name for w in weeks] == ["race_week", "recovery", "race_week"]
    assert weeks[0].b_races[0].name == "21k"
    assert weeks[1].is_post_race_recovery
    assert weeks[1].race_date == date(2027, 3, 6)
    assert context._week_context(date(2026, 12, 28), DEFAULT_CONFIG).phase_name == "travel"


def test_dated_week_is_not_silently_rebased() -> None:
    block = _block()
    assert len(persist._proposal(block, DEFAULT_CONFIG, _START)["sessions"]) == 7
    with pytest.raises(ValueError, match="stale"):
        persist._proposal(block, DEFAULT_CONFIG, _START + timedelta(days=1))
    block.weeks[0].sessions.pop()
    with pytest.raises(ValueError, match="Monday"):
        persist._proposal(block, DEFAULT_CONFIG, _START)


def test_wrong_division_and_unconfirmed_race_day() -> None:
    block = _block()
    block.division = "Men's Pro"
    with pytest.raises(ValueError, match="Open"):
        persist._proposal(block, DEFAULT_CONFIG, _START)
    race = next(r for r in DEFAULT_CONFIG.races if r.event == "HYROX Santiago")
    assert race.date == date(2027, 3, 6) and race.end_date is None
    pending = replace(DEFAULT_CONFIG, races=(replace(race, end_date=date(2027, 3, 7)),))
    with pytest.raises(ValueError, match="individual race day"):
        persist._proposal(_block(date(2027, 3, 1)), pending, _START)


def test_trip_and_recovery_block_intensity() -> None:
    for day in [date(2026, 12, 28), date(2027, 2, 22)]:
        block = _block(day)
        session = block.weeks[0].sessions[2]
        session.session_type = "run"
        session.intensity = "hard"
        session.steps = [Step(metric="1 km", kind="run", distance_m=1000)]
        with pytest.raises(ValueError, match="travel|recovery"):
            persist._proposal(block, DEFAULT_CONFIG, _START)


def test_open_weight_and_light_press_only() -> None:
    block = _block()
    day = block.weeks[0].sessions[1]
    day.session_type = "strength"
    day.steps = [Step(kind="station", station_id="sled_push", load="202 kg", metric="Push")]
    with pytest.raises(ValueError, match="standard"):
        persist._proposal(block, DEFAULT_CONFIG, _START)
    day.steps[0].load = HYROX_STANDARDS["sled_push"]
    day.steps.append(Step(kind="strength", metric="Overhead press", lift_id="overhead_press",
                          load_action="technique", implement="barbell", working_weight=65,
                          target="3-4 RIR, stop on arching"))
    with pytest.raises(ValueError, match="light"):
        persist._proposal(block, DEFAULT_CONFIG, _START)
    day.steps[-1].working_weight = 20
    persist._proposal(block, DEFAULT_CONFIG, _START)


def test_time_based_completion_and_unverified_station_work() -> None:
    needs = adherence.session_needs("run", {
        "distance_m": 9000, "steps": [{"kind": "run", "duration_s": 2700}],
    })
    for seconds, expected in [(2700, "done"), (3600, "over"), (1000, "partial")]:
        actual = adherence.DayActuals(run_km=6, run_seconds=seconds)
        assert adherence.score_session("run", _START, needs, actual, _START) == expected
    actual = adherence.DayActuals(gym=True)
    mixed = adherence.SessionNeeds(0, True, True)
    assert adherence.score_session("strength", _START, mixed, actual, _START) == "unknown"


def test_public_history_excludes_multisport_and_private_text() -> None:
    data = pd.DataFrame([
        dict(start_time_local="2026-12-20T09:07", activity_type="multi_sport",
             distance_m=8996, duration_s=4077, activity_name="PRIVATE NOTE"),
        dict(start_time_local="2026-12-20T10:33", activity_type="running",
             distance_m=2117, duration_s=777),
    ])
    today = date(2026, 12, 20)
    week = running_history(data, today)[0]
    assert (week.km, week.minutes, week.longest, week.simulations) == (2.1, 13, 13, 1)
    html = objectives_html(data, today)
    assert "Valdivia" in html and "Santiago" in html and "PRIVATE NOTE" not in html


def test_next_day_feedback_travels_with_lift_id() -> None:
    items = checkout.session_items("Press", [
        {"kind": "strength", "metric": "Press 2x6", "lift_id": "overhead_press"},
    ])
    items[0].update(status="planned", rir="4", tech="solid", next_day="worse")
    gates = checkout.lift_gates([{"date": "2026-12-20", "items": {"i1": items[0]}}], _START)
    assert gates[0].lift == "overhead press"
    assert not gates[0].may_step
