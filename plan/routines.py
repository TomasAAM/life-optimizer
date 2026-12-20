"""Select optional preparation and accessory work outside the scored prescription."""

from datetime import date
from typing import Any

from plan.config import TRAVEL_DAYS, TREK_DAYS

_START = date(2026, 12, 21)
_END = date(2027, 3, 7)
# Week numbers are relative to the first recovery Monday. Keep the trek,
# diagnostics, long runs and race tapers clear of extra leg work.
_CORE = {
    0: (1, 4), 1: (0,), 2: (2, 6), 3: (1, 4),
    4: (1, 4), 5: (1, 4), 6: (1, 3), 7: (1, 4),
}
_LEGS = {0: (3,), 2: (4,), 3: (2,), 4: (3,), 5: (3,), 6: (2,), 7: (2,)}


def routine_ids(day: date, kind: str, rx: dict[str, Any]) -> list[str]:
    """Choose ordered routine keys for a published session.

    Parameters
    ----------
    day, kind, rx
        Local session date, session type and structured prescription.

    Returns
    -------
    list[str]
        Preparation first, then optional accessories and mobility.

    Examples
    --------
    >>> routine_ids(date(2027, 1, 1), "rest", {})
    []
    """
    if not _START <= day <= _END or day in TREK_DAYS:
        return []
    week, weekday = divmod((day - _START).days, 7)
    if day in TRAVEL_DAYS:
        return ["travel"]
    if kind == "rest":
        if week == 2 and weekday == 4:
            return ["legs"]
        return ["mobility"] if week in (0, 2) and weekday == 0 else []
    steps = rx.get("steps") or []
    kinds = {step.get("kind") for step in steps}
    if rx.get("race_day"):
        return ["openRace" if kind == "sim" else "halfRace"]
    if kind == "sim":
        return ["diagnostic"]
    result = []
    if kinds.intersection({"station", "strength"}):
        result.append("gym")
    if "run" in kinds:
        if any(step.get("phase") == "warmup" for step in steps):
            result.append("quality")
        elif kind == "run" and (rx.get("duration_min") or 0) >= 65:
            result.append("long")
        else:
            result.append("easy")
    if week >= 8:
        return result
    if weekday in _CORE.get(week, ()):
        result.append("core")
    elif weekday in _LEGS.get(week, ()):
        result.append("legs")
    elif "quality" not in result:
        result.append("mobility")
    return result
