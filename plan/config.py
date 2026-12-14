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
        ``"A"`` races drive periodization: the phase, the race-week freshen and
        the post-race recovery day. ``"B"`` races are trained through. They
        appear in the generation brief so the race day and the days around it
        are planned, but they shift no phase, trigger no freshen and open no
        recovery block.
    event : str
        The event's own name for display (e.g. ``"Santiago Half Marathon"``).
        Empty falls back to ``name``. Never read by the plan generator.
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
        The athlete's normal base weekly running volume (km). Phase-scaled into a
        weekly-km target so runs are prescribed by volume, not arbitrary minutes.
        This is the single knob that sets the ceiling for the entire macrocycle —
        the phase multipliers only redistribute around it, they never grow it, so
        a volume ramp has to be driven by raising this value block over block.
    peak_weeks : int
        How many weeks before a race (race week included) count as peak, where
        volume trims to the peak multiplier. Earlier weeks stay in build.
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
HYROX_DIVISION = "Men's Pro"
HYROX_STANDARDS: dict[str, str] = {
    "sled_push": "202 kg / 50 m",
    "sled_pull": "153 kg / 50 m",
    "farmers_carry": "2x32 kg / 200 m",
    "sandbag_lunges": "30 kg / 100 m",
    "wall_balls": "9 kg to 3.0 m, 100 reps",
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

# Known athlete capacities, from settled Garmin sets as of 2026-12-14 (the Strength
# tab's load check compares these with what was lifted). Each value leads with the
# heaviest load the evidence supports, so the load check stays meaningful. Prescribe
# from these and progress whenever a top set leaves >2 reps in reserve; where the
# log already shows that headroom (squat, hip thrust), the next block progresses.
ATHLETE_LOADS: dict[str, str] = {
    "back_squat": "118 kg for 4 sets of 3 (2026-11-24)",
    "trap_bar_deadlift": "155 kg for a top triple with back-off triples at 145 kg (2026-12-01), "
    "a 160 kg single (2026-10-27)",
    "hip_thrust": "139 kg for 3 sets of 8 (2026-11-24, as logged)",
    "weighted_step_up": "20 kg per hand",
    "wall_balls": "9 kg, ~20 unbroken (build to 25+)",
    "sandbag_lunges": "30 kg comfortable",
    "pull_up": "bodyweight +22.5 kg for 5x3 (2026-12-02)",
    "overhead_press": "65 kg for 4x4 (2026-12-02) and 3x4 (2026-12-08)",
    "dumbbell_bench_press": "75 lb (34 kg) per hand for 9/8/8 (2026-12-02); 75 lb is the gym's "
    "heaviest dumbbell, so progress by reps",
}

# Evidence-based heavy-strength template for running economy (Blagrove 2018;
# Llanos-Lagos 2024): heavy, low-rep, full rest, explosive intent, ~1-2 reps in
# reserve — never to failure. HR and Garmin training-load UNDER-READ lifting, so
# judge effort by load + RIR, not heart rate. Progress the weight whenever a top
# set leaves more than ~2 reps in reserve (that is the fix for "it felt easy").
STRENGTH_TEMPLATE = (
    "Heavy compound lifts 3-5 sets x 3-5 reps @ RPE 8 (~1-2 RIR, never to failure), "
    "2-3 min full rest, concentric as fast as possible. Judge by load + RIR, NOT HR. "
    "Progress load when a top set leaves >2 reps in reserve. Plyometrics (jumps/hops) "
    "3-5 x 3-5 with full recovery, ONLY on easy-run days. Warm-up ramps are computed "
    "from the working weight (see WARM-UP RAMPS); reps fall as the load rises."
)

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


# Race calendar: Hyrox 2026-08-02, the Hybrid Monkey VI simulator on 2026-11-14
# (the 2026-12-13 Hyrox was cancelled), a B-priority 5k six days before it and a
# B-priority 10k eight days after it, then the A race: HYROX Santiago 2027-03-06,
# singles Men's Pro (set 2026-11-14). Plus a standing 21k. Seven movement days/week (4 runs +
# 2 strength + active recovery), long run Saturday. Sunday is deliberately active
# recovery rather than a full rest day. Blocks span 4 weeks; an A race's week
# freshens over its final 3 days; the week after an A race opens with a single
# recovery day, then trains through. B races are trained through. Add/edit races
# to re-point the whole engine — no other change needed.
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
            name="hyrox",
            date=date(2027, 3, 6),
            event="HYROX Santiago, singles Pro",
            note="HYROX Santiago, singles Men's Pro: every station at Pro loads, no "
            "partner rest. Running is the limiter; pacing is set from the Pro-load "
            "benchmark sims, not from doubles splits",
        ),
    ),
    block_weeks=4,
    pre_race_freshen_days=3,
    post_race_recovery_days=1,
    sessions_per_week=7,
    runs_per_week=7,
    strength_per_week=3,
    rest_days=(),
    long_run_day="Saturday",
    recent_window_days=28,
    secondary_goal="21k",
    goal_weighting="race_priority",
    gym_access="full, mornings only",
    # 53 -> 62 on 2026-08-08, 62 -> 66 on 2026-12-14 for C2 of the Santiago macrocycle
    # (70 planned for C3 from 01-11). Elite Hyrox men run a median ~79 km, so running
    # volume is the gap. The step is ~6% per cycle, well under the >30% weekly jumps
    # the injury reviews flag; easy-run HR <=145 and no pain are the checks on overshoot.
    base_weekly_km=66.0,
    # Full volume into the 11-14 race: only race week is peak, the 3-day freshen
    # does the rest. Chosen 2026-10-20 to match the err-high bias.
    peak_weeks=1,
    # Weeks with no race left on the calendar (after 2027-03-06) hold base volume.
    phase_without_race="base",
)
