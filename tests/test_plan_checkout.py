"""Tests for the check-out page's plan documents."""

from __future__ import annotations

from plan.checkout import plan_documents, session_items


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
