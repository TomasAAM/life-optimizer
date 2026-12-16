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
the day's running as a single item.

Usage
-----
    python -m plan.checkout 2026-12-21            # one plan week, by its Monday
    python -m plan.checkout 2026-12-21 2026-12-28 # several weeks, Mondays inclusive
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

from dotenv import load_dotenv

from dashboard import query

_PROJECT_ROOT = Path(__file__).parent.parent
_ROUND_SUFFIX = re.compile(r",\s*round \d+ of \d+", re.IGNORECASE)
_RX_MAX_CHARS = 200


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
        elif kind == "station":
            name = _ROUND_SUFFIX.sub("", metric).strip()
            if name in stations:
                stations[name]["rounds"] += 1
            else:
                stations[name] = {"kind": "station", "name": name, "load": step.get("load") or "", "rounds": 1}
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


def main() -> None:
    """Print the plan documents for the persisted weeks named on the command line."""
    parser = argparse.ArgumentParser(description="Plan documents for the check-out page.")
    parser.add_argument("first_week", help="ISO Monday of the first plan week")
    parser.add_argument("last_week", nargs="?", help="ISO Monday of the last plan week (default: first)")
    args = parser.parse_args()
    load_dotenv(_PROJECT_ROOT / ".env", override=True)
    supabase = query.get_supabase_client()
    frame = query.fetch_planned_sessions_between(supabase, args.first_week, args.last_week or args.first_week)
    print(json.dumps(plan_documents(frame.to_dict("records")), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
