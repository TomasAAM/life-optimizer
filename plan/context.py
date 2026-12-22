"""Assemble a private, dated review and provisional four-week planning brief."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv

from dashboard import activity_metrics, query
from plan import checkout, phase, review
from plan import zones as anchors
from plan.config import (
    ATHLETE_BODYWEIGHT_KG,
    ATHLETE_LOADS,
    BARBELL_KG,
    DEFAULT_CONFIG,
    DUMBBELL_MAX_LB,
    DUMBBELL_STEP_LB,
    EVENING_ROUTINE,
    GYM_PLATES_KG,
    GYM_CLOSED,
    TRAVEL_DAYS,
    TREK_DAYS,
    HYROX_DIVISION,
    HYROX_STANDARDS,
    HYROX_STATIONS,
    REVIEW_TRIGGERS,
    STACK_MACHINES,
    STRENGTH_LIBRARY,
    STRENGTH_TEMPLATE,
    TRAP_BAR_KG,
    WARMUP_RULES,
    PlanConfig,
    Race,
)
from plan.pace import EasyPaceReference, easy_minutes, reference_easy_pace, seconds_to_pace

logger = logging.getLogger(__name__)

_PROJECT_ROOT = Path(__file__).parent.parent
load_dotenv(_PROJECT_ROOT / ".env", override=True)

PLAN_FILE = _PROJECT_ROOT / "data" / "plan_block.json"


@dataclass(frozen=True)
class WeekContext:
    """Deterministic periodization metadata for one week of a block.

    Parameters
    ----------
    week_start : datetime.date
        Monday of the week.
    phase_name : str
        Periodization phase (base/build/peak/off) against the next race.
    weeks_remaining : int
        Whole weeks from this week to the next race (0 if none upcoming).
    race_name : str or None
        Name of the next race, or ``None`` when no race is upcoming.
    race_date : datetime.date or None
        Date of the next race, or ``None``.
    is_race_week : bool
        Whether the next race falls within this week.
    is_post_race_recovery : bool
        Whether an A race fell in the seven days before this week.
    weekly_km_band : tuple of float
        Legacy fallback estimate, never a required volume.
    b_races : tuple of Race
        B races inside this week, which are trained through.
    """

    week_start: date
    phase_name: str
    weeks_remaining: int
    race_name: str | None
    race_date: date | None
    is_race_week: bool
    is_post_race_recovery: bool
    weekly_km_band: tuple[float, float]
    b_races: tuple[Race, ...] = ()


@dataclass(frozen=True)
class BlockContext:
    """Everything needed to generate and later persist a training block.

    Parameters
    ----------
    cfg : PlanConfig
        The active plan configuration.
    weeks : list of WeekContext
        Per-week deterministic periodization, first week first.
    zones : pandas.DataFrame
        Lactate-anchored training zones.
    easy_pace : EasyPaceReference or None
        Pace that converts planned easy km into prescribed minutes. ``None``
        leaves the conversion out of the brief.
    checkouts : list of dict or None
        The athlete's exported check-outs (``data/checkouts.json``). ``None``
        means no export, and the brief then holds every load.
    """

    cfg: PlanConfig
    weeks: list[WeekContext]
    zones: pd.DataFrame
    easy_pace: EasyPaceReference | None = None
    checkouts: list[dict] | None = None
    review_text: str = ""

    @property
    def block_start(self) -> date:
        """Monday of the block's first week."""
        return self.weeks[0].week_start


def _week_context(week_start: date, cfg: PlanConfig) -> WeekContext:
    """Compute the deterministic periodization metadata for a single week."""
    race = phase.next_race(week_start, cfg.races)
    if race is not None:
        phase_name, remaining = phase.phase_for_week(week_start, race.date, cfg.peak_weeks)
    else:
        phase_name, remaining = cfg.phase_without_race, 0
    recovery = any(
        (r.end_date or r.date) < week_start <=
        (r.end_date or r.date) + timedelta(days=r.recovery_days)
        for r in cfg.races
    )
    local_race = next((r for r in cfg.races if week_start <= r.date <=
                       week_start + timedelta(days=6) and r.recovery_days), None)
    if recovery:
        phase_name = "recovery"
    elif local_race:
        phase_name = "race_week"
        race = local_race
        remaining = 1
    elif any(week_start <= day <= week_start + timedelta(days=6)
             for day in TREK_DAYS + TRAVEL_DAYS):
        phase_name = "travel"
    return WeekContext(
        week_start=week_start,
        phase_name=phase_name,
        weeks_remaining=remaining,
        race_name=race.name if race else None,
        race_date=race.date if race else None,
        is_race_week=phase.is_race_week(week_start, race),
        is_post_race_recovery=recovery or phase.is_post_race_recovery_week(
            week_start, cfg.races, cfg.post_race_recovery_days
        ),
        weekly_km_band=phase.weekly_km_target(cfg.base_weekly_km, "base"),
        b_races=phase.b_races_in_week(week_start, cfg.races),
    )


def compute_block(cfg: PlanConfig = DEFAULT_CONFIG) -> list[WeekContext]:
    """Compute the per-week periodization for the upcoming block (no I/O).

    The block starts on the upcoming Monday and runs ``cfg.block_weeks`` weeks,
    flowing across any race in between (the next-race lookup shifts week by week).

    Parameters
    ----------
    cfg : PlanConfig
        Plan configuration (race calendar, block length, availability).

    Returns
    -------
    list of WeekContext
        One entry per week of the block, in chronological order.
    """
    block_start = phase.upcoming_monday(date.today())
    return [
        _week_context(block_start + timedelta(days=7 * i), cfg)
        for i in range(cfg.block_weeks)
    ]


def _lt1_hr(zones: pd.DataFrame) -> float | None:
    """The LT1 HR ceiling stored with the zones, or ``None`` when unmeasured."""
    if zones.empty or "lt1_hr" not in zones:
        return None
    value = zones.iloc[0].get("lt1_hr")
    return None if pd.isna(value) else float(value)


def easy_pace_from_log(
    activities: pd.DataFrame, zones: pd.DataFrame, cfg: PlanConfig, today: date
) -> EasyPaceReference:
    """Reference easy pace from the activity log, capped at the zones' LT1.

    Parameters
    ----------
    activities : pandas.DataFrame
        Output of :func:`dashboard.query.fetch_activities`.
    zones : pandas.DataFrame
        Training zones carrying ``lt1_hr``.
    cfg : PlanConfig
        Supplies the window, minimum run count, minimum km and fallback pace.
    today : datetime.date
        Last day of the window.

    Returns
    -------
    EasyPaceReference
        The pace and how it was obtained.
    """
    return reference_easy_pace(
        activity_metrics.prepare_runs(activities),
        today=today,
        window_days=cfg.easy_reference_window_days,
        hr_cap=_lt1_hr(zones),
        min_runs=cfg.easy_reference_min_runs,
        min_km=cfg.easy_reference_min_km,
        fallback_s_per_km=cfg.easy_reference_fallback_s_per_km,
    )


def gather(cfg: PlanConfig = DEFAULT_CONFIG) -> BlockContext:
    """Compute the block context, pull the measured zones and the reference easy pace.

    Parameters
    ----------
    cfg : PlanConfig
        Plan configuration.

    Returns
    -------
    BlockContext
        Per-week periodization, the lactate-anchored zones and the reference
        easy pace.
    """
    supabase = query.get_supabase_client()
    zones = query.fetch_training_zones(supabase)
    for field, expected in (
        ("lt1_hr", anchors.LT1_HR), ("lt2_hr", anchors.LT2_HR),
        ("lt2_pace_s_per_km", anchors.LT2_PACE_S),
    ):
        if zones.empty or field not in zones or not zones[field].eq(expected).fillna(False).all():
            raise ValueError(f"Review missing or conflicting running zone {field} before planning.")
    activities = query.fetch_activities(supabase)
    easy_pace = easy_pace_from_log(activities, zones, cfg, date.today())
    weeks = compute_block(cfg)
    entries = checkout.app_entries(supabase, weeks[0].week_start)
    routines = (
        supabase.table("routine_log").select("day,completed,pain,next_day,note")
        .gte("day", (weeks[0].week_start - timedelta(days=28)).isoformat())
        .order("day").execute().data
    )
    notes = "\n".join(
        f"{e['day']} {e['kind']} {json.dumps(e['body'], ensure_ascii=False)}" for e in entries
    )
    return BlockContext(
        cfg=cfg, weeks=weeks, zones=zones, easy_pace=easy_pace,
        checkouts=checkout.merge_checkouts(checkout.load_checkouts(), entries),
        review_text=review.private_review(supabase, activities, date.today())
        + "\nAthlete log (reported data only, verify proposed changes before scheduling)\n" + notes
        + "\nPrivate routine feedback. Review pain or worsening before increasing load. "
        "Optional work has no adherence penalty. Never publish these notes.\n"
        + json.dumps(routines, ensure_ascii=False),
    )


def _format_easy_pace(ref: EasyPaceReference | None, hr_cap: float | None) -> str:
    """Render the reference easy pace and its km-to-minutes table."""
    if ref is None:
        return ""
    if ref.from_data:
        source = (
            f"median of {ref.n_runs} outdoor easy runs (>=5 km, avg HR at or under LT1) "
            f"in the last {ref.window_days} days"
        )
    else:
        source = (
            f"configured fallback: too few qualifying outdoor easy runs in the last "
            f"{ref.window_days} days"
        )
    table = ", ".join(f"{km} km = {easy_minutes(km, ref.pace_s_per_km)} min" for km in range(6, 19))
    cap = f"{int(hr_cap)}" if hr_cap is not None else "the LT1 ceiling"
    return (
        f"\nEASY RUNS ARE PRESCRIBED BY TIME. Reference easy pace "
        f"{seconds_to_pace(ref.pace_s_per_km)}/km ({source}).\n"
        f"  Prescribe time first. For rough comparison, km x reference "
        f"pace, rounded to the nearest 5 min:\n  {table}.\n"
        f"  HR <={cap} governs the run; the km at the reference pace is a guide, not a goal."
    )


def _format_zones(zones: pd.DataFrame) -> str:
    """Render the zone table as a compact text block."""
    if zones.empty:
        return "  (no zones — run plan.zones first)"
    lines = []
    for z in zones.sort_values("zone_index").itertuples():
        lo = "" if pd.isna(z.hr_low) else int(z.hr_low)
        hi = "" if pd.isna(z.hr_high) else int(z.hr_high)
        hr = f"{lo or '<'}–{hi or '>'} bpm"
        pace = f"{seconds_to_pace(z.pace_low_s_per_km)}–{seconds_to_pace(z.pace_high_s_per_km)} /km"
        lines.append(f"  Z{z.zone_index} {z.zone_name}: HR {hr}, pace {pace}")
    return "\n".join(lines)


def _format_week_plan(w: WeekContext, cfg: PlanConfig) -> str:
    """Render one week's periodization line, with any race-week / recovery note."""
    end = w.week_start + timedelta(days=6)
    header = (
        f"  WEEK of {w.week_start.isoformat()}..{end.isoformat()} — "
        f"phase {w.phase_name.upper()}"
    )
    if w.race_name and w.race_date:
        header += f", next race {w.race_name} {w.race_date.isoformat()} ({w.weeks_remaining} wk)"
    else:
        header += ", no upcoming race (maintenance)"
    for race in cfg.races:
        if w.week_start <= race.date <= end:
            label = "RACE WEEK" if race.priority == "A" else "B RACE"
            header += f"\n    >> {label}: {race.name} on {race.date:%A %d %b}"
            if race.note:
                header += f" ({race.note})"
            header += f" {race.goal} Reduce load around the event."
        last = race.end_date or race.date
        if last < w.week_start <= last + timedelta(days=race.recovery_days):
            header += f"\n    Recover through {last + timedelta(days=race.recovery_days)} minimum."
    if w.is_post_race_recovery:
        header += "\n    POST-RACE: reassess movement and recovery before intensity."
    for label, days in (("Travel", TRAVEL_DAYS), ("Trek", TREK_DAYS), ("Gym closed", GYM_CLOSED)):
        for day in days:
            if w.week_start <= day <= end:
                header += f"\n    {day} {label}."
    return header


def render_brief(bundle: BlockContext) -> str:
    """Render the human/agent-readable block-generation brief.

    Parameters
    ----------
    bundle : BlockContext
        Output of :func:`gather`.

    Returns
    -------
    str
        The full brief: role, per-week periodization, zones, loads, guardrails,
        and the exact JSON shape to write to ``data/plan_block.json``.
    """
    cfg = bundle.cfg
    lt1_note = ""
    if not bundle.zones.empty:
        lt1_hr = bundle.zones.iloc[0].get("lt1_hr")
        if pd.isna(lt1_hr):
            lt1_note = (
                "\nNOTE: LT1 has never been measured — keep easy runs genuinely "
                "easy (well below the Z2 ceiling)."
            )
        else:
            lt1_note = (
                f"\nNOTE: LT1 ≈ {int(lt1_hr)} bpm is the athlete's talk-test estimate. "
                f"Cap every easy run at HR <={int(lt1_hr)} bpm, conversational."
            )

    race_line = "; ".join(
        f"{r.event or r.name} {r.date} through {r.end_date or r.date} [{r.priority}] "
        f"{r.division} {r.goal} {r.note}"
        for r in cfg.races if (r.end_date or r.date) >= bundle.block_start
    )
    if any(b.name == "21k" and b.recovery_days for b in cfg.races):
        race_line += " | Primary HYROX still governs recovery when a half falls nearby."
    week_blocks = "\n".join(_format_week_plan(w, cfg) for w in bundle.weeks)
    n_weeks = len(bundle.weeks)

    week_example = {
        "intent": "build | recovery | taper | race | transition",
        "objective": "One plain-English sentence on the adaptation to prioritize.",
        "week_success": "How to finish the week and what extra work to avoid.",
        "rationale": "Public text only. Explain the change from last week, constraints "
        "and what comes next without personal feedback. 2-4 sentences: how this week "
        "reflects its phase and any race-week "
        "freshen or post-race recovery. The athlete self-regulates recovery — do not cite "
        "Garmin readiness/HRV/CTL.",
        "methodology": "3-5 sentences naming the principles applied (pyramidal: mostly easy volume, "
        "threshold to raise LT2, heavy/explosive strength sequenced to protect key running, "
        "gradual load, freshen before a race). Principles only — no invented citations.",
        "sessions": [
            {
                "day": "Monday",
                "session_type": "run | strength | functional | sim | rest | cross",
                "title": "e.g. Threshold 4x8min",
                "zone": "Recovery|Endurance|Tempo|Threshold|VO2max|mixed|null",
                "intensity": "easy | moderate | hard",
                "duration_min": 60,
                "distance_m": 10000,
                "prescription": "Full detail (one-line fallback): intervals, target zone "
                "HR/pace, recoveries, station reps/loads.",
                "steps": [
                    {"phase": "warmup", "kind": "run", "metric": "10 min easy",
                     "target": "Z1 HR and pace from the zone table", "load": None,
                     "duration_s": 600, "hr_max": 145},
                    {"phase": "warmup", "kind": "run", "metric": "5 min easy + 4x20 s strides",
                     "target": "4x20 s relaxed-fast strides spread evenly, easy jog between "
                     "(no walking); HR <=145 outside the strides", "load": None,
                     "duration_s": 300},
                    {"phase": "main", "kind": "run", "metric": "10 min at threshold",
                     "target": "Z4 HR and pace from the zone table", "load": None,
                     "duration_s": 600, "pace_fast_s_per_km": 248, "pace_slow_s_per_km": 252,
                     "hr_max": 178},
                    {"phase": "main", "kind": "rest", "metric": "2:30 jog recovery",
                     "target": "easy", "load": None, "duration_s": 150},
                    {"phase": "main", "kind": "station", "metric": "sled push 4x12.5 m",
                     "station_id": "sled_push", "target": "then 90s walk",
                     "load": HYROX_STANDARDS["sled_push"]},
                    {"phase": "cooldown", "kind": "run", "metric": "2 km easy",
                     "target": "walk until HR is under 145, then jog easy", "load": None,
                     "distance_m": 2000},
                ],
                "priority": "key | supporting | recovery | optional (independent of effort)",
                "effort": "How it should feel, including a cue for each part of mixed days.",
                "success": "Observable stopping or completion cue. Include rest days.",
                "purpose": "Explain the adaptation in one sentence, beyond the title.",
                "why": "Why this session at this dose today, and why not more — tied to a "
                "principle (e.g. 'threshold raises LT2; only one hard run today to keep the week pyramidal').",
                "hyrox_focus": "compromised running | sled | wall balls | ... | null",
            }
        ],
    }
    schema_example = {"block_start": bundle.block_start.isoformat(), "division": HYROX_DIVISION, "weeks": [f"<PlannedWeek for each of the {n_weeks} weeks, first week first>", "..."]}

    return f"""Draft a mostly-easy pyramidal endurance block for solo HYROX and half marathon.
{bundle.review_text}
Use recent execution, symptoms and calendar before volume. Compare similar terrain, weather,
travel and race formats. HRV and readiness inform questions, never automatic clearance.
Never copy private notes to public sessions. Missing evidence is unknown.

RACE CALENDAR: {race_line} | parallel goal: {cfg.secondary_goal} | weighting: {cfg.goal_weighting}
BLOCK TO PLAN: {n_weeks} weeks, {bundle.block_start.isoformat()} onward.

CALENDAR AND RECOVERY WINDOWS, week by week:
{week_blocks}

LACTATE-ANCHORED ZONES (shared across the block):
{_format_zones(bundle.zones)}{lt1_note}{_format_easy_pace(bundle.easy_pace, _lt1_hr(bundle.zones))}

AVAILABILITY & STRUCTURE (every week):
  Aim for 5-6 runs and two integrated morning gym visits only when recovered.
  Protect a continuous Saturday long run and Sunday rest opportunity. Use recent sustainable
  minutes, around 50-60 km when settled. No mileage minimum. No catch-up doubles.
  EQUIPMENT: FREE WEIGHTS + PLATE-LOADED MACHINES — barbell, dumbbell, kettlebell, bodyweight, bands, \
and plate-loaded machines such as the leg press (load = kg of plates, sled not counted). PIN-AND-STACK \
machines ONLY for these lifts, which have a logged stack load in this gym: {", ".join(STACK_MACHINES)}; prescribe \
the stack number as `load` text with no working_weight or implement, warm up with one set two or three pins \
lighter, and progress one pin at a time. Do NOT prescribe cable machines (lat pulldown, pec deck, cable rows) \
or any other stack machine: an unlogged stack carries no comparable kg. The \
Hyrox stations (ski erg, rower, sleds) are also permitted, since they are the event itself; the ski erg, rower \
and bike (air or upright) may also carry EASY aerobic work (HR <=145).
  Gym frequency: ONE gym visit available EVERY day, but GYM ACCESS IS MORNING-ONLY. Never prescribe
  an afternoon/evening gym session. A run can happen later outdoors.
  NO TREADMILL AT HOME: runs happen outdoors (park or street) or on the gym treadmill inside the
  same gym visit. The natural double is GYM in the morning + an OUTDOOR run later. Prefer splitting a
  high-km day into two shorter runs (AM/PM) over one oversized run — same km, lower per-session tissue
  load. Santiago summer evenings are hot, so HR-governed quality runs go in the morning.
  GYM LOGISTICS: a Hyrox class starts at 07:00 on Thursdays, so Thursday station work must finish by
  06:45 and uses no sleds. The Hyrox zone is busy on Fridays: no sims and no sleds on Friday.
  Hyrox stations: {", ".join(HYROX_STATIONS)}.
  Strength/explosive movements: {", ".join(STRENGTH_LIBRARY)}.

LOADS ({HYROX_DIVISION}) — prescribe station work AT these competition standards (the athlete handles them):
{chr(10).join(f"  {k}: {v}" for k, v in HYROX_STANDARDS.items())}
  Athlete bodyweight: {ATHLETE_BODYWEIGHT_KG:.0f} kg — read the loads below as relative strength.
  Historical references only. Newer feedback overrides these: {"; ".join(f"{k} {v}" for k, v in ATHLETE_LOADS.items())}.
  STRENGTH STRUCTURE (evidence-based): {STRENGTH_TEMPLATE}
  REVIEW TRIGGERS (no load is ever capped; these turn an increase into a question): do NOT raise the
  load of a lift when any of these holds; keep the load and write the question for the athlete in the
  session's `why` instead: {"; ".join(REVIEW_TRIGGERS)}.
  {checkout.render_gates(bundle.checkouts, bundle.block_start).rstrip().replace(chr(10), chr(10) + "  ")}
  EVENING ROUTINE: optional short targeted work at home ({"; ".join(EVENING_ROUTINE)}).
  Split displays optional work separately, so never write it as steps in the main workout.
  Include reported effort and next-day feedback in recovery review.
  WARM-UP RAMPS: every barbell, trap-bar, weighted pull-up/dip and dumbbell strength step carries
  `working_weight` + `implement` (barbell / trap_bar = total kg incl. the {BARBELL_KG:g} / {TRAP_BAR_KG:g} kg bar;
  belt = kg ADDED to bodyweight; plate_machine = kg of PLATES on a plate-loaded machine such as the leg
  press, two equal sides, the sled NOT counted; dumbbell = lb PER HAND, a multiple of {DUMBBELL_STEP_LB:g} lb and at most
  {DUMBBELL_MAX_LB:g} lb (the heaviest dumbbell; past it, progress by reps or tempo), since this gym's
  dumbbells are in pounds: convert the kg capacities above and write the `load` text in lb too). The working
  weight must be buildable from plates of {", ".join(f"{p:g}" for p in GYM_PLATES_KG)} kg per side, or
  persist rejects the week. Set `ramp` to "full" on the first heavy lift of a session, "short" on later heavy
  lifts, "single" on accessories, null for bodyweight-only or station work. The code derives the warm-up
  sets and the plates to add, so do NOT write warm-up sets as steps. Add to the first lift's `target`: \
{WARMUP_RULES}

GUARDRAILS (apply to EVERY week of the block):
  - Each week has exactly 7 entries, one per weekday Monday..Sunday (use session_type "rest" for rest days).
  - Separate hard work by an easy day. Include lifting, hills and trekking in recovery decisions.
  - Use one quality run, one Open exposure and one continuous long run. A hard long run replaces
    another quality session. No mandatory VO2 alternation, jumps, high-rep circuit or overload.
  - Monday: threshold in the park if fresh. Initially controlled 1 km reps at 4:10-4:14/km,
    60 s jog, aim <=176 at finish. Stop after two finishes above 180 or earlier for symptoms.
    Progress one variable only after checking execution and next-day recovery.
  - Optional half-specific blocks around 4:15-4:16/km replace quality if supported by longer runs.
    Keep Friday easy. Thursday station work must finish by 06:45. Cover stations over 10-14 days.
  - Trek or flight days: no extra training. Re-enter gradually, no automatic maximal tests.
    Use measured Open circuits, log transitions separately. No full rehearsal between races.
    Protect the 13-14 day bridge. Recovery first, then at most a brief primer before Santiago.
  - One dated week for approval, later weeks provisional. Record the exact race date before release.
  - Mark the competition session with race_day=true. Give station steps station_id from the
    standards list and exact Open load text. Use lift_id for strength (e.g. overhead_press)
    and load_action (repeat, reduce, progress, technique). For overhead pressing use technique,
    a light load, 3-4 RIR and stop on arching. No progression without a matching check-out.
  - Keep steps in execution order. For separate workouts mark the first step of EACH
    with start_block: title, timing (only if scheduled), optional, purpose, effort,
    duration_min (if known), preparation (gym/easy/long/quality/diagnostic/halfRace/openRace
    or null). Leave start_block null on other steps. Keep alternating HYROX rounds together.
    Use technique for expandable coaching tips. Keep safety and rest cues in target.
    Do not add optional preparation to planned minutes.
  - STEPS = typed segments rendered as Runna-style rows. Each segment has: phase (warmup/main/
    cooldown, or null), kind (run/rest/station/strength/note), metric (the bold dose), target
    (sub-line: HR/pace/effort or a note), load (kg for station/strength, else null). List a repeated
    block (e.g. 3x threshold) as its individual work + rest segments, all phase "main". For a
    compromised-running sim, alternate run segments and station segments (with load), each round.
    Every workout, including a trivial single-effort session, MUST have at least one `steps` entry
    so the dashboard can render its structured visual card. Only a full rest day may use `steps: []`.
    Always also fill the one-line `prescription` as a legacy fallback.
  - WATCH FIELDS (read by `python -m plan.garmin_sync` to build the Garmin workout): every RUN step
    MUST carry `duration_s` or `distance_m` (never both, never neither), so the watch knows when the
    step ends. Add `pace_fast_s_per_km` + `pace_slow_s_per_km` (e.g. 4:08-4:12/km -> 248/252) for
    fixed-pace work, `hr_max` (and optionally `hr_min`) for HR-capped work: easy steps carry the LT1
    ceiling as `hr_max`. Pace wins when both are given; set `watch_target: "hr"` for a treadmill
    threshold session, where watch pace is unreliable. Give jog recoveries `duration_s`.
    EASY RUNS END ON TIME: every run step of an easy session (easy runs, the long run, recovery runs
    and the easy half of a double day) carries `duration_s`, never `distance_m`. Its metric reads in
    minutes ("55 min easy (PM)") and its target reads "HR <=145 governs; ~9 km is a guide, not a
    goal." Threshold reps, race pace, sims and quality warm-ups/cooldowns keep their current dose.
    On the TREADMILL use familiar speed and ventilation. Cut rule: HR 5+ bpm above usual at this speed
    means slow or shorten. Do not chase distance.
    The watch shows each step as "metric: target" and CUTS it at 250 characters, so keep every
    step's metric + target under 250; the cut rule must be readable mid-run.
    STRIDES happen INSIDE the run, never as their own step at the end: split the easy run (or warm-up)
    into two run steps of the same phase. The first part carries `hr_max` 145 (about the first third:
    e.g. 20 min of a 55 min run, 10 min of a 15 min warm-up); the second part carries NO `hr_max`, since a
    stride lifts HR past the cap and the watch would alert on every one, and its `target` holds the
    stride instruction, e.g. "6x20 s relaxed-fast strides spread evenly, easy jog between (no
    walking); HR <=145 outside the strides". Do not use `repeats` for strides.
    A COOLDOWN after threshold, a race or pace work carries NO `hr_max`: HR is still far above the cap,
    so the target reads "walk until HR is under 145, then jog easy".
    Stations and walk rests may omit the dose and end on the lap button. A run step whose length
    depends on earlier steps ("jog to 9 km total") must state its own distance.
  - DETAIL & CONSISTENCY: be explicit and unambiguous. State the exact number of rounds/sets/reps.
    `duration_min` MUST equal the sum across the steps. `distance_m` MUST equal the sum of step
    distances for distance-based runs; for a time-based easy session it is the PLANNED km (the km the
    minutes were converted from), for forecasting only.
  - LOADS: give a concrete weight for every strength/station movement — station work at the Hyrox
    division standard above, barbell lifts by RPE. State reps and rest. Never write a loadless station.
  - Fill `why` for every session (the justification AND the trade-off — why not more), and the
    week-level `methodology` (principles only). Do NOT invent citations; sources are curated separately.

OUTPUT: write JSON matching this shape to {PLAN_FILE}, preview via `python -m plan.persist` and wait for approval. The top level is
a PlannedBlock with a `weeks` list of {n_weeks} PlannedWeek objects (first week first). Each PlannedWeek is:
{json.dumps(week_example, indent=2)}

...wrapped as:
{json.dumps(schema_example, indent=2)}
"""


def main() -> None:
    """Print the block-generation brief to stdout."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
    print(render_brief(gather()))


if __name__ == "__main__":
    main()
