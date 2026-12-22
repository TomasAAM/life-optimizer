"""Plan documents for the workout check-out page.

The check-out page (a private Claude artifact, source in ``checkout/index.html``)
shows each day's prescribed session and stores how it actually went. It reads
the prescription from its own database, so after a week is persisted its
sessions are written there as one ``plan/<date>`` document per day. This module
turns persisted sessions into those documents; Claude writes them to the
artifact with its database tool, because nothing in this repo holds an
artifact credential.

Each document lists the items the athlete rates: every strength step, each
station once (repeated rounds collapse into one item with a round count), and
the day's running as a single item. The evening routine is one more document,
``routine/current``.

Going the other way, Claude exports the saved check-outs to
``data/checkouts.json`` (gitignored) at each review. :func:`lift_gates` and
:func:`body_flags` read that export, and the planning brief shows the result as
its CHECK-OUT GATES section: a lift's load only steps up when its latest
check-out allows it.

Usage
-----
    python -m plan.checkout 2026-12-21            # one plan week, by its Monday
    python -m plan.checkout 2026-12-21 2026-12-28 # several weeks, Mondays inclusive
    python -m plan.checkout --routine             # the evening routine document
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from dashboard import query
from plan.config import EVENING_ROUTINE, EVENING_ROUTINE_START_RULE

_PROJECT_ROOT = Path(__file__).parent.parent
CHECKOUTS_FILE = _PROJECT_ROOT / "data" / "checkouts.json"
_ROUND_SUFFIX = re.compile(r",\s*round \d+ of \d+", re.IGNORECASE)
_SET_SCHEME = re.compile(r"\s+\d+\s*x\s*\d+.*$", re.IGNORECASE)
_RX_MAX_CHARS = 200
GATE_WINDOW_DAYS = 14
MIN_RIR_FOR_STEP = 2
REST_PAIN_FLAG = 3
DOCTOR_AFTER_DAYS = 3
_TECHNIQUE_OK = {"solid", "ok"}


def _collapse_runs(metrics: list[str]) -> str:
    """Join run step metrics, folding consecutive repeats into ``Nx metric``."""
    collapsed: list[list[Any]] = []
    for metric in metrics:
        if collapsed and collapsed[-1][0] == metric:
            collapsed[-1][1] += 1
        else:
            collapsed.append([metric, 1])
    return " + ".join(f"{n}x {m}" if n > 1 else m for m, n in collapsed)


def session_items(title: str, steps: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Turn one session's steps into the items the check-out page rates.

    Parameters
    ----------
    title : str
        The session title; it names the run item when the day is a run only.
    steps : list of dict
        The session's typed steps, as persisted in ``planned_sessions``.

    Returns
    -------
    list of dict
        Items with ``id``, ``kind`` (lift, station or run), ``name`` and ``rx``,
        in session order with the run last.

    Examples
    --------
    >>> steps = [
    ...     {"kind": "station", "metric": "Sled push 50 m, round 1 of 2", "load": "202 kg"},
    ...     {"kind": "station", "metric": "Sled push 50 m, round 2 of 2", "load": "202 kg"},
    ...     {"kind": "strength", "metric": "Leg press 4x6", "load": "125 kg of plates"},
    ...     {"kind": "run", "metric": "45 min easy (PM)"},
    ... ]
    >>> [(i["kind"], i["name"], i["rx"]) for i in session_items("Lower", steps)]
    [('station', 'Sled push 50 m', '202 kg, 2 rounds'), ('lift', 'Leg press 4x6', '125 kg of plates'), ('run', 'Run', '45 min easy (PM)')]
    """
    items: list[dict[str, Any]] = []
    stations: dict[str, dict[str, Any]] = {}
    runs: list[str] = []
    for step in steps:
        kind = step.get("kind")
        metric = (step.get("metric") or "").strip()
        if kind == "strength":
            items.append({"kind": "lift", "name": metric, "rx": step.get("load") or ""})
            if step.get("lift_id"):
                items[-1]["lift_id"] = step["lift_id"]
        elif kind == "station":
            name = _ROUND_SUFFIX.sub("", metric).strip()
            if name in stations:
                stations[name]["rounds"] += 1
            else:
                stations[name] = {"kind": "station", "name": name, "load": step.get("load") or "", "rounds": 1}
                if step.get("station_id"):
                    stations[name]["station_id"] = step["station_id"]
                items.append(stations[name])
        elif kind == "run":
            runs.append(metric)

    for item in items:
        if item["kind"] == "station":
            rounds = item.pop("rounds")
            load = item.pop("load")
            item["rx"] = ", ".join(part for part in (load, f"{rounds} rounds" if rounds > 1 else "") if part)
    if runs:
        items.append({"kind": "run", "name": title if not items else "Run", "rx": _collapse_runs(runs)[:_RX_MAX_CHARS]})
    for index, item in enumerate(items, start=1):
        item["id"] = f"i{index}"
    return items


def plan_documents(sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Build the ``plan/<date>`` write operations for persisted sessions.

    Parameters
    ----------
    sessions : list of dict
        Rows of ``planned_sessions``; each carries ``session_date``, ``title``
        and its steps under ``prescription.steps`` (or a top-level ``steps``).

    Returns
    -------
    list of dict
        One ``{"op": "set", "path": ..., "data": ...}`` per session, ready for the
        artifact database's write tool. ``set`` replaces the day's document, so
        re-running after a re-persist is safe.
    """
    documents = []
    for session in sorted(sessions, key=lambda s: s["session_date"]):
        prescription = session.get("prescription") or {}
        steps = prescription.get("steps") or session.get("steps") or []
        documents.append({
            "op": "set",
            "path": f"plan/{session['session_date']}",
            "data": {
                "date": session["session_date"],
                "title": session["title"],
                "items": session_items(session["title"], steps),
            },
        })
    return documents


def routine_document() -> dict[str, Any]:
    """Build the ``routine/current`` write operation for the evening routine.

    Returns
    -------
    dict
        One ``set`` operation whose data holds the start rule and the nights,
        each with its exercises, in the order of ``EVENING_ROUTINE``.
    """
    nights = [{"name": name, "items": list(items)} for name, items in EVENING_ROUTINE.items()]
    return {"op": "set", "path": "routine/current", "data": {"rule": EVENING_ROUTINE_START_RULE, "nights": nights}}


@dataclass(frozen=True)
class LiftGate:
    """Whether a lift's latest check-out allows a load step.

    Parameters
    ----------
    lift : str
        The lift's name without its set scheme, lower case (``overhead press``).
    checked_on : str
        ISO date of the check-out the gate reads.
    rx : str
        The load that was prescribed that day.
    reasons : tuple of str
        Why the load holds; empty when a step is allowed.
    """

    lift: str
    checked_on: str
    rx: str
    reasons: tuple[str, ...]

    @property
    def may_step(self) -> bool:
        """True when nothing in the check-out holds the load."""
        return not self.reasons


def lift_name(name: str) -> str:
    """Strip the set scheme from a lift's name so check-outs of one lift group together.

    Examples
    --------
    >>> lift_name("Overhead press 4x5")
    'overhead press'
    >>> lift_name("One-arm dumbbell row 3x10/side")
    'one-arm dumbbell row'
    """
    return _SET_SCHEME.sub("", name).strip().lower()


def load_checkouts(path: Path = CHECKOUTS_FILE) -> list[dict[str, Any]] | None:
    """Read the check-out export, or ``None`` when there is none.

    Parameters
    ----------
    path : pathlib.Path
        The export Claude writes at each review: a JSON list of ``checkouts/<date>``
        document bodies.

    Returns
    -------
    list of dict or None
        The check-outs, or ``None`` when the file does not exist.
    """
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def app_entries(client: Any, start: date) -> list[dict]:
    """Read a bounded window of athlete submissions for the review.

    Parameters
    ----------
    client, start
        Server client and first proposed Monday.

    Returns
    -------
    list of dict
        Recent feedback and upcoming availability.
    """
    return client.table("athlete_entries").select("kind,day,body").gte(
        "day", (start - timedelta(days=35)).isoformat()
    ).lte("day", (start + timedelta(days=120)).isoformat()).order("day").execute().data or []


def merge_checkouts(local: list[dict] | None, entries: list[dict]) -> list[dict] | None:
    """Use the database entry for an overlapping day without publishing local history.

    Parameters
    ----------
    local, entries
        Legacy check-outs and database entries.

    Returns
    -------
    list of dict or None
        Feedback in date order for the strength gates.
    """
    days = {item["date"]: item for item in local or []}
    for entry in entries:
        if entry["kind"] == "checkout":
            days[entry["day"]] = {**entry["body"], "date": entry["day"]}
    return [days[d] for d in sorted(days)] if days else local


def _hold_reasons(item: dict[str, Any]) -> list[str]:
    """Every reason one lift's check-out holds its load."""
    status = item.get("status") or ""
    if status == "skipped":
        return ["skipped"]
    reasons = []
    if status != "planned":
        actual = (item.get("actual") or "").strip()
        reasons.append(f"changed from the prescription ({actual})" if actual else "not done as prescribed")
    rir = item.get("rir") or ""
    if not rir:
        reasons.append("reps left not recorded")
    elif rir != "5+" and int(rir) < MIN_RIR_FOR_STEP:
        reasons.append(f"{rir} reps left")
    tech = item.get("tech") or ""
    if not tech:
        reasons.append("technique not recorded")
    elif tech not in _TECHNIQUE_OK:
        reasons.append("technique broke down")
    if item.get("next_day") == "pending":
        reasons.append("next morning not reviewed")
    if item.get("next_day") in ("worse", "pain"):
        reasons.append("next-day symptoms")
    pain = item.get("pain") or "none"
    if pain != "none":
        where = item.get("where") or "unspecified"
        reasons.append(f"pain ({pain}, {where})")
    return reasons


def lift_gates(checkouts: list[dict[str, Any]], as_of: date, window_days: int = GATE_WINDOW_DAYS) -> list[LiftGate]:
    """Read each lift's latest check-out in the window and say whether it may step up.

    A step needs the prescription done as written, at least ``MIN_RIR_FOR_STEP``
    reps left on the last set, technique solid or OK, and no pain. A lift with no
    check-out in the window gets no gate here; the brief treats that as a hold.

    Parameters
    ----------
    checkouts : list of dict
        Check-out document bodies, as exported.
    as_of : datetime.date
        The day the window ends (exclusive), usually the block's first Monday.
    window_days : int
        How many days back to look.

    Returns
    -------
    list of LiftGate
        One gate per lift, sorted by lift name.

    Examples
    --------
    >>> day = {"date": "2026-12-16", "items": {"i1": {"kind": "lift", "name": "Overhead press 4x5",
    ...     "rx": "65 kg", "status": "changed", "actual": "3-4 reps", "rir": "0", "tech": "broke",
    ...     "pain": "none"}}}
    >>> lift_gates([day], date(2026, 12, 21))[0].reasons
    ('changed from the prescription (3-4 reps)', '0 reps left', 'technique broke down')
    """
    first = (as_of - timedelta(days=window_days)).isoformat()
    last = as_of.isoformat()
    latest: dict[str, LiftGate] = {}
    for checkout in sorted(checkouts, key=lambda c: c.get("date", "")):
        day = checkout.get("date", "")
        if not first <= day < last:
            continue
        for item in (checkout.get("items") or {}).values():
            if item.get("kind") != "lift":
                continue
            name = (item.get("lift_id") or lift_name(item.get("name") or "")).replace("_", " ")
            latest[name] = LiftGate(name, day, item.get("rx") or "", tuple(_hold_reasons(item)))
    return [latest[name] for name in sorted(latest)]


def body_flags(checkouts: list[dict[str, Any]], as_of: date, window_days: int = GATE_WINDOW_DAYS) -> list[str]:
    """List the body-check findings that turn loaded work into a review question.

    A day with pain of ``REST_PAIN_FLAG``/10 or more at rest is flagged, and so is
    a place that never appeared in an earlier body check. A place with pain on
    ``DOCTOR_AFTER_DAYS`` or more days points to the sports doctor.

    Parameters
    ----------
    checkouts : list of dict
        Check-out document bodies, as exported.
    as_of : datetime.date
        The day the window ends (exclusive).
    window_days : int
        How many days back to look for flags; earlier check-outs only set what
        counts as a known place.

    Returns
    -------
    list of str
        Plain-language flags, oldest first.

    Examples
    --------
    >>> days = [{"date": "2026-12-16", "body": {"state": "pain", "where": ["glute"], "rest": "4"}}]
    >>> body_flags(days, date(2026, 12, 21))
    ['2026-12-16: pain 4/10 at rest (glute)', '2026-12-16: pain in a new place (glute)']
    """
    first = (as_of - timedelta(days=window_days)).isoformat()
    last = as_of.isoformat()
    known: set[str] = set()
    pain_days: dict[str, int] = {}
    flags: list[str] = []
    for checkout in sorted(checkouts, key=lambda c: c.get("date", "")):
        day = checkout.get("date", "")
        if day >= last:
            continue
        body = checkout.get("body") or {}
        places = [p for p in (body.get("where") or []) if p]
        in_window = day >= first
        if in_window and body.get("state") in {"tight", "pain"}:
            rest = body.get("rest") or ""
            label = ", ".join(places) or "unspecified"
            if rest and int(rest) >= REST_PAIN_FLAG:
                flags.append(f"{day}: pain {rest}/10 at rest ({label})")
            for place in places:
                if place not in known:
                    flags.append(f"{day}: pain in a new place ({place})")
                pain_days[place] = pain_days.get(place, 0) + 1
        known.update(places)
    for place, days in sorted(pain_days.items()):
        if days >= DOCTOR_AFTER_DAYS:
            flags.append(f"{place}: pain on {days} days, see the sports doctor before loading it")
    return flags


def routine_nights(checkouts: list[dict[str, Any]], as_of: date, days: int = 7) -> int:
    """Count the evening routines ticked in the last ``days`` days before ``as_of``."""
    first = (as_of - timedelta(days=days)).isoformat()
    last = as_of.isoformat()
    return sum(
        1 for c in checkouts
        if first <= c.get("date", "") < last and (c.get("body") or {}).get("routine") in {"A", "B"}
    )


def render_gates(checkouts: list[dict[str, Any]] | None, as_of: date) -> str:
    """Render the CHECK-OUT GATES section of the planning brief.

    Parameters
    ----------
    checkouts : list of dict or None
        The export, or ``None`` when Claude has not exported check-outs.
    as_of : datetime.date
        The block's first Monday.

    Returns
    -------
    str
        The section text, ending in a newline.
    """
    header = (
        f"CHECK-OUT GATES (the athlete's own report, last {GATE_WINDOW_DAYS} days before {as_of}): a lift's "
        "load may step up ONLY where its gate says STEP OK. A lift with no check-out holds its load.\n"
    )
    if checkouts is None:
        return header + (
            "  No check-out export found (data/checkouts.json): every load HOLDS. Export the check-outs "
            "before writing the block.\n"
        )
    lines = [header]
    for gate in lift_gates(checkouts, as_of):
        verdict = "STEP OK" if gate.may_step else "HOLD: " + "; ".join(gate.reasons)
        lines.append(f"  {gate.lift} ({gate.checked_on}, {gate.rx}): {verdict}\n")
    if len(lines) == 1:
        lines.append("  No lift was checked out in the window: every load HOLDS.\n")
    for day in checkouts:
        if not (as_of - timedelta(days=28)).isoformat() <= day.get("date", "") < as_of.isoformat():
            continue
        for item in day.get("items", {}).values():
            if item.get("kind") != "station" or not item.get("seconds"):
                continue
            lines.append(
                f"  {day['date']} {item.get('station_id') or item.get('name')}: "
                f"{item['seconds']}s, transition {item.get('transition') or '?'}s, "
                f"breaks {item.get('breaks') or '?'}, no-reps {item.get('no_reps') or '?'}, "
                f"next verified km {item.get('next_km') or '?'}s.\n"
            )
    flags = body_flags(checkouts, as_of)
    if flags:
        lines.append("  BODY FLAGS (review triggers, ask before loading these areas): " + "; ".join(flags) + "\n")
    lines.append(f"  Evening routine done on {routine_nights(checkouts, as_of)} of the last 7 nights (optional).\n")
    return "".join(lines)


def main() -> None:
    """Print the plan documents for the persisted weeks named on the command line."""
    parser = argparse.ArgumentParser(description="Plan documents for the check-out page.")
    parser.add_argument("first_week", nargs="?", help="ISO Monday of the first plan week")
    parser.add_argument("last_week", nargs="?", help="ISO Monday of the last plan week (default: first)")
    parser.add_argument("--routine", action="store_true", help="print the evening routine document instead")
    args = parser.parse_args()
    if args.routine:
        print(json.dumps([routine_document()], ensure_ascii=False, indent=1))
        return
    if not args.first_week:
        parser.error("give a plan week's Monday, or --routine")
    load_dotenv(_PROJECT_ROOT / ".env", override=True)
    supabase = query.get_supabase_client()
    frame = query.fetch_planned_sessions_between(supabase, args.first_week, args.last_week or args.first_week)
    print(json.dumps(plan_documents(frame.to_dict("records")), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
