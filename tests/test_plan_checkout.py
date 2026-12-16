"""Tests for the check-out page's plan documents."""

from __future__ import annotations

from datetime import date
from pathlib import Path

from plan.checkout import (
    body_flags,
    lift_gates,
    load_checkouts,
    plan_documents,
    render_gates,
    routine_document,
    session_items,
)
from plan.config import EVENING_ROUTINE

MONDAY = date(2026, 12, 21)


def _lift(**fields: str) -> dict[str, str]:
    base = {"kind": "lift", "name": "Overhead press 4x5", "rx": "60 kg", "status": "planned",
            "rir": "3", "tech": "solid", "pain": "none"}
    return {**base, **fields}


def _day(day: str, **items: dict[str, str]) -> dict:
    return {"date": day, "items": items}


def test_station_rounds_collapse_into_one_item() -> None:
    steps = [
        {"kind": "station", "metric": "Sled push 50 m, round 1 of 3", "load": "202 kg incl. sled"},
        {"kind": "station", "metric": "Sled pull 50 m, round 1 of 3", "load": "153 kg incl. sled"},
        {"kind": "station", "metric": "Sled push 50 m, round 2 of 3", "load": "202 kg incl. sled"},
        {"kind": "station", "metric": "Sled push 50 m, round 3 of 3", "load": "202 kg incl. sled"},
    ]
    items = session_items("Lower", steps)

    assert [(i["name"], i["rx"]) for i in items] == [
        ("Sled push 50 m", "202 kg incl. sled, 3 rounds"),
        ("Sled pull 50 m", "153 kg incl. sled"),
    ]


def test_runs_fold_into_one_item_with_repeats_counted() -> None:
    steps = [
        {"kind": "run", "metric": "10 min easy"},
        {"kind": "run", "metric": "1 km at threshold"},
        {"kind": "rest", "metric": "60 s jog"},
        {"kind": "run", "metric": "1 km at threshold"},
        {"kind": "run", "metric": "2 km easy"},
    ]
    items = session_items("Threshold 7x1 km (park)", steps)

    assert items == [{
        "kind": "run", "name": "Threshold 7x1 km (park)",
        "rx": "10 min easy + 2x 1 km at threshold + 2 km easy", "id": "i1",
    }]


def test_a_mixed_day_rates_lifts_then_one_run_item() -> None:
    steps = [
        {"kind": "strength", "metric": "Back squat 3x6", "load": "60 kg"},
        {"kind": "note", "metric": "Film one set"},
        {"kind": "strength", "metric": "Leg press 4x6", "load": "125 kg of plates"},
        {"kind": "run", "metric": "45 min easy (PM)"},
    ]
    items = session_items("Lower + easy", steps)

    assert [(i["id"], i["kind"], i["name"]) for i in items] == [
        ("i1", "lift", "Back squat 3x6"),
        ("i2", "lift", "Leg press 4x6"),
        ("i3", "run", "Run"),
    ]


def test_documents_are_one_set_per_day_in_date_order() -> None:
    sessions = [
        {"session_date": "2026-12-22", "title": "Lower", "prescription": {"steps": []}},
        {"session_date": "2026-12-21", "title": "Threshold", "steps": [{"kind": "run", "metric": "7 km"}]},
    ]
    docs = plan_documents(sessions)

    assert [d["path"] for d in docs] == ["plan/2026-12-21", "plan/2026-12-22"]
    assert all(d["op"] == "set" for d in docs)
    assert docs[0]["data"] == {
        "date": "2026-12-21", "title": "Threshold",
        "items": [{"kind": "run", "name": "Threshold", "rx": "7 km", "id": "i1"}],
    }
    assert docs[1]["data"]["items"] == []


def test_a_clean_check_out_allows_one_step() -> None:
    gates = lift_gates([_day("2026-12-16", i1=_lift())], MONDAY)

    assert [(g.lift, g.may_step) for g in gates] == [("overhead press", True)]


def test_each_hold_reason_is_named() -> None:
    cases = {
        "skipped": _lift(status="skipped"),
        "1 reps left": _lift(rir="1"),
        "reps left not recorded": _lift(rir=""),
        "technique broke down": _lift(tech="broke"),
        "technique not recorded": _lift(tech=""),
        "pain (mild, back)": _lift(pain="mild", where="back"),
        "changed from the prescription (55 kg)": _lift(status="changed", actual="55 kg"),
    }
    for reason, item in cases.items():
        gate = lift_gates([_day("2026-12-16", i1=item)], MONDAY)[0]
        assert reason in gate.reasons, reason
        assert not gate.may_step


def test_the_latest_check_out_of_a_lift_decides_and_old_ones_are_ignored() -> None:
    checkouts = [
        _day("2026-12-01", i1=_lift(name="Back squat 3x6")),
        _day("2026-12-09", i1=_lift(tech="broke")),
        _day("2026-12-16", i1=_lift()),
        _day("2026-12-21", i1=_lift(rir="0")),
    ]
    gates = lift_gates(checkouts, MONDAY)

    assert [(g.lift, g.checked_on, g.may_step) for g in gates] == [("overhead press", "2026-12-16", True)]


def test_stations_and_runs_get_no_gate() -> None:
    day = _day("2026-12-16", i1={"kind": "station", "name": "Wall balls 3x20"}, i2={"kind": "run", "name": "Run"})

    assert lift_gates([day], MONDAY) == []


def test_body_flags_rest_pain_new_places_and_the_doctor_rule() -> None:
    checkouts = [
        {"date": "2026-12-08", "body": {"state": "tight", "where": ["calf"], "rest": "1"}},
        {"date": "2026-12-16", "body": {"state": "pain", "where": ["glute"], "rest": "4"}},
        {"date": "2026-12-17", "body": {"state": "pain", "where": ["glute", "calf"], "rest": "2"}},
        {"date": "2026-12-18", "body": {"state": "pain", "where": ["glute"], "rest": "2"}},
        {"date": "2026-12-19", "body": {"state": "none"}},
    ]
    flags = body_flags(checkouts, MONDAY)

    assert flags == [
        "2026-12-08: pain in a new place (calf)",
        "2026-12-16: pain 4/10 at rest (glute)",
        "2026-12-16: pain in a new place (glute)",
        "glute: pain on 3 days, see the sports doctor before loading it",
    ]


def test_no_export_holds_every_load() -> None:
    text = render_gates(None, MONDAY)

    assert "No check-out export found" in text
    assert "every load HOLDS" in text


def test_gates_section_lists_holds_steps_flags_and_the_routine_count() -> None:
    checkouts = [
        {**_day("2026-12-16", i1=_lift(rir="0", tech="broke"), i2=_lift(name="Weighted pull-up 5x3")),
         "body": {"state": "pain", "where": ["glute"], "rest": "4", "routine": "no"}},
        {"date": "2026-12-17", "items": {}, "body": {"state": "none", "routine": "A"}},
    ]
    text = render_gates(checkouts, MONDAY)

    assert "overhead press (2026-12-16, 60 kg): HOLD: 0 reps left; technique broke down" in text
    assert "weighted pull-up (2026-12-16, 60 kg): STEP OK" in text
    assert "BODY FLAGS" in text and "pain 4/10 at rest (glute)" in text
    assert "Evening routine done on 1 of the last 7 nights" in text


def test_missing_export_file_reads_as_none(tmp_path: Path) -> None:
    assert load_checkouts(tmp_path / "checkouts.json") is None


def test_routine_document_carries_every_night() -> None:
    doc = routine_document()

    assert doc["op"] == "set" and doc["path"] == "routine/current"
    assert [n["name"] for n in doc["data"]["nights"]] == list(EVENING_ROUTINE)
    assert "pain-free" in doc["data"]["rule"]
