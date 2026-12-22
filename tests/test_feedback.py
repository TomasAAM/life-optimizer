"""Local feedback boundaries with no database writes."""

from datetime import date
from unittest.mock import MagicMock

import pytest

from plan.feedback import _record

_DAY = date(2026, 1, 1)


def test_private_followup_preserves_original_fields() -> None:
    """A next-day update retains the routine and note."""
    client = MagicMock()
    table = client.table.return_value
    prior = {"day": _DAY.isoformat(), "completed": ["hips"], "note": "private"}
    table.select.return_value.eq.return_value.execute.return_value.data = [prior]
    _record(client, _DAY, "routine", {"next_day": "same"}, True)
    client.table.assert_called_once_with("routine_log")
    table.upsert.assert_called_once_with({**prior, "next_day": "same"}, on_conflict="day")


def test_public_preview_and_lift_update() -> None:
    """Preview is read-only and a partial update retains the lift metadata."""
    client = MagicMock()
    table = client.table.return_value
    lookup = table.select.return_value.eq.return_value.eq.return_value
    item = {"kind": "lift", "lift_id": "squat", "rir": "2"}
    lookup.execute.return_value.data = [{"body": {"items": {"i1": item}}}]
    patch = {"items": {"i1": {"rir": "3"}}}
    _record(client, _DAY, "checkout", patch, False)
    table.upsert.assert_not_called()
    _record(client, _DAY, "checkout", patch, True)
    row = table.upsert.call_args.args[0]
    assert row["body"]["items"]["i1"] == {**item, "rir": "3", "next_day": "pending"}


def test_reject_misplaced_symptoms() -> None:
    """Prevent future follow-ups and accidental routing of private fields."""
    client = MagicMock()
    with pytest.raises(ValueError):
        _record(client, date.today(), "routine", {"next_day": "same"}, True)
    with pytest.raises(ValueError):
        _record(client, _DAY, "checkout", {"next_day": "same"}, True)
    client.table.assert_not_called()
