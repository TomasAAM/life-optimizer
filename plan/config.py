"""Immutable training-plan configuration.

Holds the race target, the athlete's weekly availability, and the model used for
generation. Edit ``DEFAULT_CONFIG`` when the target race, schedule, or weekly
availability changes — everything downstream reads from here.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Literal


@dataclass(frozen=True)
class Race:
    """A target race on the calendar.

    Parameters
    ----------
    name : str
        Race label (e.g. ``"hyrox"``); stored per planned week as ``target_race``.
    date : datetime.date
        Race day. The periodization phase for any week is computed from the next
        race on or after that week.
    note : str
        Format details the generator should plan around (e.g. a doubles race
        where partners split the stations). Empty for a standard solo race.
    priority : {"A", "B"}, default "A"
        A races anchor the season. A race of either priority can protect
        its approach and recovery using the event-specific recovery window.
    event : str
        The event's own name for display (e.g. ``"Santiago Half Marathon"``).
        Empty falls back to ``name``.
    result : str or None
        The official result once raced (e.g. ``"1st, 1:06:53"``). ``None`` means
        no official result was recorded, so the recap shows the watch time of
        the race-day activity instead. Never read by the plan generator.
    """

    name: str
    date: date
    note: str = ""
    priority: Literal["A", "B"] = "A"
    event: str = ""
    result: str | None = None
    division: str = ""
    end_date: date | None = None
    recovery_days: int = 0
    goal: str = ""


@dataclass(frozen=True)
class PlanConfig:
    """Static configuration for the training-plan generator.

    Parameters
    ----------
    races : tuple of Race
        The athlete's calendar of target races, in date order. For any planned
        week the phase is computed against the next race on or after that week, so
        one multi-week block can flow across a race into the next build with no
        manual re-pointing.
    block_weeks : int
        How many weeks a generated block spans by default.
    pre_race_freshen_days : int
        In the week containing a race, ease off (reduce volume, keep intensity,
        short openers) over this many final days before race day. This is the
        athlete's chosen "half-week" freshen — deliberately shorter than the
        classic ~2-week taper, which the shorter Hyrox effort and his err-high
        bias justify.
    post_race_recovery_days : int
        Number of easy/recovery days at the very start of the week following a
        race, before normal training resumes. The athlete prefers a single
        recovery day and then to train through, not a full recovery week.
    sessions_per_week : int
        Total training sessions per week (the remainder are rest days).
    runs_per_week : int
        How many of the weekly sessions should be runs.
    strength_per_week : int
        How many of the weekly sessions should be strength/functional work.
    rest_days : tuple of str
        Weekday names that default to rest.
    long_run_day : str
        Preferred weekday for the week's long/endurance run.
    recent_window_days : int
        Retained for compatibility; recent Garmin data no longer feeds generation
        (the athlete self-regulates recovery on the day).
    secondary_goal : str
        The parallel goal trained alongside the races (e.g. "21k").
    goal_weighting : str
        How to balance the race and the secondary goal — "equal" or
        "race_priority". "equal" splits running quality and race-specific work
        roughly 50/50; "race_priority" biases toward the race.
    gym_access : str
        Equipment availability — "full" enables heavy barbell and plyometric
        prescriptions, not just bodyweight/station circuits.
    base_weekly_km : float
        Fallback estimate only. Actual time and recovery govern the week.
    peak_weeks : int
        Number of weeks with a sharpening focus.
    phase_without_race : str
        The phase for weeks with no race left on the calendar: ``"base"`` holds
        base volume until a new race is added, ``"off"`` cuts to maintenance.
    easy_reference_window_days : int
        How far back the reference easy pace looks. Easy runs are prescribed in
        minutes, converted from the planned km at this pace, so the window sets
        how quickly the conversion follows a change in easy pace.
    easy_reference_min_runs : int
        Fewest qualifying runs the reference pace needs. With fewer, the brief
        uses ``easy_reference_fallback_s_per_km`` and says so.
    easy_reference_min_km : float
        Shortest run that counts toward the reference pace, so race warm-ups and
        short shakeouts do not set it.
    easy_reference_fallback_s_per_km : int
        Easy pace used when too few qualifying runs exist, in seconds per km.
    """

    races: tuple[Race, ...]
    block_weeks: int
    pre_race_freshen_days: int
    post_race_recovery_days: int
    sessions_per_week: int
    runs_per_week: int
    strength_per_week: int
    rest_days: tuple[str, ...]
    long_run_day: str
    recent_window_days: int
    secondary_goal: str
    goal_weighting: str
    gym_access: str
    base_weekly_km: float
    peak_weeks: int = 3
    phase_without_race: str = "base"
    # Six weeks spans a full block plus its run-in, long enough for ~20 outdoor easy
    # runs, short enough to follow a fitness change within one block.
    easy_reference_window_days: int = 42
    easy_reference_min_runs: int = 6
    easy_reference_min_km: float = 5.0
    # 5:45/km: the median outdoor easy pace (avg HR <=145, >=5 km) from 2026-09-28
    # to 2026-11-07. Only used when the log has too few qualifying runs.
    easy_reference_fallback_s_per_km: int = 345


# The eight Hyrox stations, in race order, the generator draws functional work from.
HYROX_STATIONS: tuple[str, ...] = (
    "ski_erg",
    "sled_push",
    "sled_pull",
    "burpee_broad_jump",
    "rowing",
    "farmers_carry",
    "sandbag_lunges",
    "wall_balls",
)

# Heavy and explosive gym movements (full-gym access) that drive running economy
# and station power. Kept off hard-run days to avoid the one real interference
# risk — explosive-strength loss in same-session concurrent training.
STRENGTH_LIBRARY: tuple[str, ...] = (
    "back_squat",
    "trap_bar_deadlift",
    "hip_thrust",
    "leg_press",
    "bulgarian_split_squat",
    "walking_lunge",
    "box_jump",
    "hurdle_hop",
    "weighted_step_up",
    "pull_up",
    "overhead_press",
    "dumbbell_bench_press",
)

# The athlete's target Hyrox division and its official station standards. Station
# work is prescribed AT these competition loads (specificity); see hycrew.com/hyrox/weights.
HYROX_DIVISION = "Men's Open"
HYROX_STANDARDS: dict[str, str] = {
    "sled_push": "152 kg / 50 m",
    "sled_pull": "103 kg / 50 m",
    "farmers_carry": "2x24 kg / 200 m",
    "sandbag_lunges": "20 kg / 100 m",
    "wall_balls": "6 kg to 3.0 m, 100 reps",
    "ski_erg": "1000 m",
    "rowing": "1000 m",
    "burpee_broad_jump": "bodyweight, 80 m",
}
# Athlete bodyweight (kg): mean of 14 morning smart-scale weigh-ins,
# 2026-11-01..11-14 (range 82.05-84.45). The previous value, 84.4, was the
# 2026-09-07..09-22 mean; the self-reported 75.0 before that understated weight by
# ~9 kg and inflated every relative-strength ratio by ~13%. Power-to-weight is what the running half of Hyrox rewards, so
# loads are read against this. The Body tab flags drift from the measured trend.
ATHLETE_BODYWEIGHT_KG = 83.2

# Known athlete capacities, from settled Garmin sets as of 2026-12-15 (the Strength
# tab's load check compares these with what was lifted). Each value leads with the
# heaviest load the evidence supports, so the load check stays meaningful. A logged
# load is what moved, not what moved well: the squat's 118 kg was lifted with a
# technique the athlete never learned, so the squat restarts in the technique tier
# (2026-12-15). Progress only under STRENGTH_TEMPLATE's conditions, and check
# REVIEW_TRIGGERS before any increase.
HISTORICAL_LOADS_KG = {
    "back_squat": 118.0, "trap_bar_deadlift": 155.0,
    "hip_thrust": 139.0, "overhead_press": 65.0,
}

ATHLETE_LOADS: dict[str, str] = {
    "back_squat": "118 kg historical only, invalidated by technique. Reassess unloaded.",
    "trap_bar_deadlift": "155 kg historical triple. Optional light technique work only.",
    "hip_thrust": "139 kg on the stack for 3 sets of 8 (2026-11-24 and 2026-12-15, as logged; "
    "unchanged since 2026-11-03) on a pin-and-stack hip-thrust MACHINE, not a barbell (athlete, "
    "2026-12-15). Prescribe the stack number as load text, no working_weight or implement. "
    "HEAVY TIER",
    "leg_press": "121.5 kg plates 4x3 on Dec 15. Reassess before loading.",
    "weighted_step_up": "20 kg per hand",
    "wall_balls": "Open 6 kg. Verify breaks under fatigue.",
    "sandbag_lunges": "Open 20 kg",
    "pull_up": "+25 kg at zero reserve on Dec 16. Reduce.",
    "overhead_press": "65 kg failed with arching. TECHNIQUE TIER. Restart light.",
    "dumbbell_bench_press": "75 lb per hand missed final reps (Dec 16). Reduce. 75 lb is the gym's "
    "heaviest dumbbell, so progress by reps",
}

# Pin-and-stack machines the planner may prescribe (2026-12-15). Stack numbers do not
# compare across gyms, which is why selectorized machines were banned on 2026-08-09;
# the athlete trains at one gym, so a machine with a logged load in ATHLETE_LOADS is
# comparable to itself and may be used. Keys are ATHLETE_LOADS keys. Cable machines,
# and stack machines without a logged load, stay out.
STACK_MACHINES: tuple[str, ...] = ("hip_thrust",)

# Two-tier strength (2026-12-15, after the squat stopped at the empty bar; the
# overhead press joined the technique tier on 2026-12-16 after its back arched).
# Running economy improves with heavy loads (>=80% 1RM; Llanos-Lagos 2024 MA), and a
# machine carries that load as well as a free weight for strength and hypertrophy
# (Haugen 2023 MA), so the heavy dose moves to the leg press and hip thrust while
# the free-weight squat and trap bar are relearned at loads the athlete controls
# (convention: no review tests technique-first progression). Reps-in-reserve
# autoregulation matches percentage plans for 1RM (Hickmott 2022 MA). Lighter weeks
# cut sets, not load (Bell 2023, Delphi consensus of strength coaches). Load is
# never capped: limits are raised as review questions (REVIEW_TRIGGERS), because
# the athlete can improve. A load step also needs the lift's latest check-out to
# allow it (plan.checkout.lift_gates): logged sets record what moved, not how.
STRENGTH_TEMPLATE = (
    "TECHNIQUE TIER (back squat, trap-bar deadlift, overhead press) is optional. "
    "Use light overhead pressing only when comfortable, 2x6 at 3-4 RIR, film from side. "
    "Stop if the lower back arches or symptoms return. Never prescribe from the failed 65 kg. "
    "HEAVY TIER (leg press, hip thrust) is optional. Pick one tolerated primary pattern. "
    "Use 2-3 work sets, 2-3 RIR and full recovery. Stop any painful lift. "
    "DOUBLE PROGRESSION: add reps before the smallest buildable step. Require top reps, "
    "clean technique, no pain during or next morning, >=2 RIR and "
    "the lift's latest CHECK-OUT GATE allows a step (no check-out means hold). "
    "At most one load step per lift every 2 weeks. No increases on lighter or race weeks. "
    "Regress after missed reps or technical failure. Maintenance is a valid goal."
)

# Conditions that stop a load increase and turn it into a question at the weekly
# review (2026-12-15). They replace hard ceilings on purpose: the athlete asked to
# be questioned, not capped. The elite reference is the 2025 HYROX Elite 15 survey
# (median 3RM, men: squat 132 kg, deadlift 165 kg at 82 kg bodyweight; self-reported).
REVIEW_TRIGGERS: tuple[str, ...] = (
    "a lift has not progressed in 3 or more sessions despite a development goal",
    "a set took much longer than usual for its reps (grinding)",
    "the athlete reported pain or poor technique on the lift",
    "a lift is at or past the HYROX Elite 15 median (3RM squat 132 kg, deadlift 165 kg): "
    "ask whether more strength is still the limiter, or running is",
    "planned and executed sessions have diverged for 2 weeks in a row",
    "the athlete's body check shows pain of 3/10 or more at rest, or pain in a new place: "
    "loaded work for that area becomes a question, and pain on 3 or more days points to "
    "the sports doctor",
)

# Evening routine (2026-12-16): 15-20 min at home, 4-5 nights a week, alternating
# nights A and B. Strength-type work, not stretching: strength training cut sports
# injuries to about a third while stretching showed no effect (Lauersen 2014 MA,
# mostly team sports), runner-specific trials are weaker and favour programmes that
# are actually done (2024 Sports Med MA), and elite marathoners do a similar posterior
# chain + core routine twice a week (Kipchoge's group, secondhand). The exercise
# choices are convention. Floor and wall only until the athlete's home equipment is
# known. It is not a planned session: it lives on the check-out page, where the
# athlete ticks it, and is never written as plan steps.
EVENING_ROUTINE_START_RULE = (
    "Start when pain at rest is 0-1/10. Every exercise is pain-free: stop any exercise that brings on "
    "back or glute pain, and note it in the check-out."
)
EVENING_ROUTINE: dict[str, tuple[str, ...]] = {
    "Night A: hips and trunk": (
        "Dead bug, 2 x 8 per side, slow, lower back pressed to the floor",
        "Side plank, 2 x 30-40 s per side (knees bent to start)",
        "Single-leg glute bridge, 2 x 10 per side, 2 s hold at the top",
        "Side-lying hip abduction, 2 x 12 per side, toes pointing forward",
        "Bird dog, 2 x 8 per side, 2 s hold",
    ),
    "Night B: calves, hamstrings, overhead": (
        "Single-leg calf raise on a step, 2 x 12 per side, 3 s down",
        "Bent-knee calf raise, 2 x 15 per side",
        "Hamstring bridge with heels on a chair, 2 x 10",
        "Upper-back extension over a rolled towel, 2 x 8 slow reps",
        "Wall slide with the lower back flat on the wall, 2 x 10",
    ),
}

# Gym equipment, confirmed by the athlete on 2026-11-09. Plate sizes are what can
# go on ONE side of a bar (or on a dip belt). Dumbbells in this gym are in pounds,
# so dumbbell loads are prescribed and ramped in lb while everything else stays kg.
GYM_PLATES_KG: tuple[float, ...] = (25.0, 20.0, 15.0, 10.0, 5.0, 2.5, 1.25)
BARBELL_KG = 20.0
# Trap bars vary by model (roughly 20-30 kg). 20 kg is the athlete's understanding,
# not a weighed value; if the sleeve says otherwise, change it here and every
# trap-bar ramp follows.
TRAP_BAR_KG = 20.0
DUMBBELL_STEP_LB = 5.0
# The heaviest dumbbell in the gym (confirmed by the athlete on 2026-12-13; there
# is no 80 lb pair). A dumbbell lift at this load progresses by reps or tempo.
DUMBBELL_MAX_LB = 75.0


@dataclass(frozen=True)
class RampStep:
    """One warm-up set of a ramp, as a fraction of the working weight.

    Parameters
    ----------
    fraction : float
        Target load as a fraction of the working weight. ``0.0`` means the empty
        implement: the bare bar, or bodyweight on a dip belt. Dumbbell ramps skip it.
    reps : str
        Reps for this set, e.g. ``"5"`` or ``"1-2"``.
    """

    fraction: float
    reps: str


# Warm-up ramps (2026-11-09). The working weight is fixed by the plan; the ramp is
# derived from it so the athlete only ever ADDS plates between sets. Reps fall as
# the load rises so the warm-up does not build fatigue, and the last set lands near
# the working weight: a specific warm-up close to the training load is what the
# warm-up literature supports (Ribeiro et al. 2021, systematic review; see
# METHODOLOGY.md). "full" is for the first heavy lift of a session, "short" for a
# later heavy lift whose pattern is already warm, "single" for accessories.
RAMP_SCHEMES: dict[str, tuple[RampStep, ...]] = {
    "full": (RampStep(0.0, "8-10"), RampStep(0.5, "5"), RampStep(0.7, "3"), RampStep(0.87, "1-2")),
    "short": (RampStep(0.6, "5"), RampStep(0.85, "2")),
    "single": (RampStep(0.7, "5"),),
}
WARMUP_RULES = (
    "Rest ~60 s after the light warm-up sets and ~2 min before the first working set. "
    "Use each warm-up set to rehearse one cue (brace, bar path, depth). Film the last "
    "warm-up and one working set from the side every two weeks."
)


# Availability exceptions expire on their own dates.
TRAVEL_DAYS = (date(2026, 12, 30), date(2027, 1, 5))
TREK_DAYS = (date(2026, 12, 31), date(2027, 1, 1), date(2027, 1, 2), date(2027, 1, 3))
GYM_CLOSED = (date(2026, 12, 25),)

DEFAULT_CONFIG = PlanConfig(
    races=(
        # Raced before the race calendar was kept here; recorded as B so they
        # change no block, only the yearly recap's race card.
        Race(
            name="21k",
            date=date(2026, 4, 26),
            priority="B",
            event="Santiago Half Marathon",
        ),
        Race(name="hyrox", date=date(2026, 8, 2), event="HYROX-format race, San Bernardo"),
        Race(name="10k", date=date(2026, 8, 30), priority="B", event="10 km road race"),
        Race(
            name="hyrox",
            date=date(2026, 11, 14),
            note="Hybrid Monkey VI, La Reina: a HYROX simulator raced as mixed doubles "
            "Open with the athlete's sister. Partners run each 1 km together and split the "
            "stations, so station efforts are shorter and harder with partner rest",
            event="Hybrid Monkey VI, mixed doubles",
            result="1st, 1:06:53",
        ),
        Race(
            name="5k",
            date=date(2026, 11, 8),
            note="Road 5k raced all-out six days before the doubles race. Trained "
            "through: easy days either side, no freshen",
            priority="B",
            event="5 km road race",
        ),
        Race(
            name="10k",
            date=date(2026, 11, 22),
            note="Road 10k eight days after the doubles race, trained through. Also "
            "the next check of the LT2 anchor, as the 2026-08-30 10k was",
            priority="B",
            event="10 km road race",
        ),
        Race(
            name="21k", date=date(2027, 2, 21), priority="B",
            event="Maratón de Valdivia", recovery_days=3,
            goal="Improve half best, provisional sub-90. Protect Santiago.",
        ),
        Race(
            name="hyrox", date=date(2027, 3, 6), end_date=date(2027, 3, 7),
            event="HYROX Santiago", division=HYROX_DIVISION, recovery_days=3,
            goal="Solo sub-70 and competitive in Chile. Confirm individual race day.",
        ),
    ),
    block_weeks=4,
    pre_race_freshen_days=3,
    post_race_recovery_days=1,
    sessions_per_week=7,
    runs_per_week=6,
    strength_per_week=2,
    rest_days=("Sunday",),
    long_run_day="Saturday",
    recent_window_days=28,
    secondary_goal="21k",
    goal_weighting="race_priority",
    gym_access="full, mornings only",
    # Fallback planning reference when recent comparable weeks are unavailable.
    base_weekly_km=55.0,
    peak_weeks=2,
    # Weeks with no race left on the calendar (after 2027-03-06) hold base volume.
    phase_without_race="base",
)
