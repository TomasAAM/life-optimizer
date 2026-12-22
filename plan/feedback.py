"""Record dated training feedback locally through the service account."""

import argparse
import json
import sys
from datetime import date
from typing import Any

from dotenv import load_dotenv

from dashboard import query

_KINDS = ("routine", "checkout", "availability", "adjustment", "objective", "benchmark")


def _merge(existing: dict, patch: dict) -> dict:
    result = existing.copy()
    for key, value in patch.items():
        if isinstance(value, dict):
            value = _merge(existing.get(key) or {}, value)
        result[key] = value
    return result


def _record(client: Any, day: date, kind: str, patch: dict, save: bool) -> None:
    if not isinstance(patch, dict) or not patch or kind not in _KINDS:
        raise ValueError("Provide a nonempty feedback object and a known kind.")
    key = day.isoformat()
    if kind == "routine":
        if patch.keys() - {"completed", "pain", "next_day", "note"}:
            raise ValueError("Unknown private routine field.")
        if day > date.today() or (patch.get("next_day") and day >= date.today()):
            raise ValueError("Record next-day symptoms after the routine date.")
        table = client.table("routine_log")
        existing = table.select("*").eq("day", key).execute().data
        row = {**(existing[0] if existing else {}), **patch, "day": key}
        conflict = "day"
    else:
        if patch.keys() - {"body", "note", "rpe", "items", "outcome", "time",
                           "format", "splits", "zone", "run"}:
            raise ValueError("Unexpected public field. Use routine for private feedback.")
        table = client.table("athlete_entries")
        existing = table.select("body").eq("day", key).eq("kind", kind).execute().data
        body = _merge(existing[0]["body"] if existing else {}, patch)
        for item in body.get("items", {}).values():
            if not isinstance(item, dict) or not item.get("kind"):
                raise ValueError("Include the planned item metadata on first entry.")
            if item.get("kind") == "lift":
                if item.get("rir", "") not in ("", "0", "1", "2", "3", "4", "5+"):
                    raise ValueError("Use string RIR from 0 to 4 or 5+.")
                item.setdefault("next_day", "pending")
        row = {"day": key, "kind": kind, "body": {**body, "date": key}}
        conflict = "kind,day"
    if save:
        table.upsert(row, on_conflict=conflict).execute()
        print(f"Saved {kind} for {key}.")
    else:
        print("Private preview" if kind == "routine" else "PUBLIC preview")
        print(json.dumps(row, indent=2))


def main() -> None:
    """Preview feedback from standard input or save it explicitly.

    Examples
    --------
    echo '{"pain":"none"}' | python -m plan.feedback routine 2026-12-20
    """
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kind", choices=_KINDS)
    parser.add_argument("day", type=date.fromisoformat)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--save-private", action="store_true")
    mode.add_argument("--save-public", action="store_true")
    args = parser.parse_args()
    if args.save_private and args.kind != "routine" or args.save_public and args.kind == "routine":
        parser.error("Only routine uses --save-private. Other entries require --save-public.")
    load_dotenv()
    _record(query.get_supabase_client(), args.day, args.kind, json.load(sys.stdin),
            args.save_private or args.save_public)


if __name__ == "__main__":
    main()
