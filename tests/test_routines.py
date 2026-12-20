"""Regression coverage for session preparation and protected dates."""

from datetime import date

import pytest

from plan.routines import routine_ids


@pytest.mark.parametrize(
    "day,kind,minutes,kinds,expected",
    [
        ("2026-12-20", "sim", 68, [], []),
        ("2026-12-22", "run", 30, ["run"], ["easy", "core"]),
        ("2026-12-23", "strength", 70, ["strength", "run"], ["gym", "easy", "mobility"]),
        ("2026-12-24", "run", 45, ["run"], ["easy", "legs"]),
        ("2026-12-26", "run", 75, ["run"], ["long", "mobility"]),
        ("2026-12-30", "rest", 0, [], ["travel"]),
        ("2027-01-01", "rest", 0, [], []),
        ("2027-01-20", "sim", 60, [], ["diagnostic"]),
        ("2027-02-22", "rest", 0, [], []),
        ("2027-03-07", "rest", 0, [], []),
    ],
)
def test_preparation(
    day: str, kind: str, minutes: int, kinds: list[str], expected: list[str]
) -> None:
    rx = {"steps": [{"kind": k} for k in kinds], "duration_min": minutes}
    assert routine_ids(date.fromisoformat(day), kind, rx) == expected


def test_races_and_existing_warmups() -> None:
    rx = {"steps": [{"kind": "run", "phase": "warmup"}]}
    assert routine_ids(date(2027, 1, 11), "run", rx) == ["quality"]
    assert routine_ids(date(2027, 2, 21), "run", {"race_day": True}) == ["halfRace"]
    assert routine_ids(date(2027, 3, 6), "sim", {"race_day": True}) == ["openRace"]
