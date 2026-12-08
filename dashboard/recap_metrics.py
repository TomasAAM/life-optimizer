"""Monthly recap: one month of training reduced to the figures a story card shows.

Pure pandas over frames the build already holds -- no Supabase, no I/O -- so
the recap can never disagree with the tabs it summarises. Every rule is
inherited rather than restated:

* **Runs** come from :func:`dashboard.activity_metrics.prepare_runs`, so only
  outdoor and treadmill runs count as running distance and corrupt paces are
  excluded *and* counted.
* **Zones** come from :func:`dashboard.activity_metrics.assign_zones`, which
  buckets a run by its *average* heart rate. That is a proxy, and the card says
  so.
* **Planned km** on the weekly bars comes from
  :func:`dashboard.adherence.score_sessions`, the same per-session figure the
  Training plan tab uses.
* **Lifts** come from :func:`dashboard.strength_metrics.top_sets`, settled sets
  only, so no lift is named on Garmin's guess.

A month still in progress is compared with the same elapsed span of the month
before it, never with the whole of it, so on the 2nd the recap does not read as
a collapse.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field, replace
from datetime import date, timedelta

import pandas as pd

from dashboard import activity_metrics as am
from dashboard import body_metrics as bm
from dashboard import strength_metrics as sm
from plan.config import Race

# How each Garmin activity type is drawn on the calendar. Hyrox work is recorded
# as a multisport simulation or as an indoor-cardio class, so both map to it.
KIND_RUN = "run"
KIND_GYM = "gym"
KIND_HYROX = "hyrox"
KIND_OTHER = "other"
KIND_ORDER = (KIND_RUN, KIND_GYM, KIND_HYROX, KIND_OTHER)
_KIND_BY_TYPE = {
    "running": KIND_RUN,
    "treadmill_running": KIND_RUN,
    "strength_training": KIND_GYM,
    "multi_sport": KIND_HYROX,
    "indoor_cardio": KIND_HYROX,
}

# Short calendar labels for activities that are neither runs, gym nor Hyrox.
_OTHER_LABEL = {"hiking": "Hike", "cycling": "Ride", "walking": "Walk",
                "swimming": "Swim", "lap_swimming": "Swim"}

# The five lactate zones folded into the three bands a story card can show.
# Endurance runs up to LT1, so "easy" is everything at or below it.
INTENSITY_BANDS: dict[str, tuple[str, ...]] = {
    "Easy": ("Recovery", "Endurance"),
    "Tempo": ("Tempo",),
    "Threshold+": ("Threshold", "VO2max"),
}

# A lift card can hold this many rows before the type gets too small to read
# on a phone.
MAX_TOP_LIFTS = 4


def month_start(day: date) -> date:
    """First day of the month containing ``day``.

    Examples
    --------
    >>> month_start(date(2026, 9, 17))
    datetime.date(2026, 9, 1)
    """
    return day.replace(day=1)


def month_end(first: date) -> date:
    """Last day of the month starting on ``first``.

    Examples
    --------
    >>> month_end(date(2026, 2, 1))
    datetime.date(2026, 2, 28)
    """
    return first.replace(day=calendar.monthrange(first.year, first.month)[1])


def previous_month(first: date) -> date:
    """First day of the month before the one starting on ``first``.

    Examples
    --------
    >>> previous_month(date(2026, 1, 1))
    datetime.date(2025, 12, 1)
    """
    return month_start(first - timedelta(days=1))


def comparison_window(first: date, through: date) -> tuple[date, date]:
    """The span of the previous month that is comparable with ``first..through``.

    A completed month is compared with the whole previous month. A month in
    progress is compared with the same number of elapsed days, clamped to the
    previous month's length.

    Parameters
    ----------
    first : datetime.date
        First day of the month being recapped.
    through : datetime.date
        Last day counted in it.

    Returns
    -------
    tuple of datetime.date
        Inclusive start and end of the comparison span.

    Examples
    --------
    >>> comparison_window(date(2026, 3, 1), date(2026, 3, 31))
    (datetime.date(2026, 2, 1), datetime.date(2026, 2, 28))
    >>> comparison_window(date(2026, 10, 1), date(2026, 10, 2))
    (datetime.date(2026, 9, 1), datetime.date(2026, 9, 2))
    """
    prev_first = previous_month(first)
    prev_last = month_end(prev_first)
    if through >= month_end(first):
        return prev_first, prev_last
    return prev_first, min(prev_first + timedelta(days=through.day - 1), prev_last)


@dataclass(frozen=True)
class DayMark:
    """What one calendar day held, for the cover's month grid.

    Parameters
    ----------
    day : datetime.date
        The calendar day.
    kinds : tuple of str
        Activity kinds recorded that day, in :data:`KIND_ORDER`.
    run_km : float
        Running distance that day (outdoor plus treadmill).
    others : tuple of str
        A short label per "other" activity, e.g. ``"Ride 21"`` with its km.
    """

    day: date
    kinds: tuple[str, ...] = ()
    run_km: float = 0.0
    others: tuple[str, ...] = ()


@dataclass(frozen=True)
class WeekBar:
    """Running km for the days of one plan week that fall inside the month.

    Parameters
    ----------
    week_start : datetime.date
        Monday of the week.
    first_day, last_day : datetime.date
        The week's days that fall inside the month and are counted.
    km : float
        Run km recorded on the week's days inside the month.
    planned_km : float or None
        Planned run km on those same days, ``None`` with no plan for the week.
    """

    week_start: date
    first_day: date
    last_day: date
    km: float
    planned_km: float | None


@dataclass(frozen=True)
class RunningRecap:
    """The running card.

    Parameters
    ----------
    km, prev_km : float
        Run km this month and in the comparison span.
    runs : int
        Number of runs.
    hours : float
        Moving hours (elapsed where no moving time was recorded).
    outdoor_km, treadmill_km : float
        The surface split of ``km``.
    longest_km : float
        Longest single run, 0 with no runs.
    longest_label : str
        Name and date of the longest run.
    weeks : tuple of WeekBar
        Week-by-week km inside the month.
    band_km : dict of str to float
        Km per intensity band (:data:`INTENSITY_BANDS`) by average HR.
    unzoned_km : float
        Km on runs with no heart rate, which no band can hold.
    easy_pace_s, prev_easy_pace_s : float or None
        Median pace of outdoor easy runs this month and last.
    excluded_runs : int
        Runs dropped for an implausible pace.
    """

    km: float
    prev_km: float
    runs: int
    hours: float
    outdoor_km: float
    treadmill_km: float
    longest_km: float
    longest_label: str
    weeks: tuple[WeekBar, ...]
    band_km: dict[str, float]
    unzoned_km: float
    easy_pace_s: float | None
    prev_easy_pace_s: float | None
    excluded_runs: int


@dataclass(frozen=True)
class LiftLine:
    """One lift on the strength card.

    Parameters
    ----------
    label : str
        Exercise name.
    weight_kg : float
        Heaviest settled set this month.
    reps : float or None
        Reps of that set.
    day : datetime.date
        When it was lifted.
    is_pr : bool
        Heavier than any settled set of this lift in earlier months. A lift
        with no earlier history is never a PR, only a first entry.
    """

    label: str
    weight_kg: float
    reps: float | None
    day: date
    is_pr: bool


@dataclass(frozen=True)
class StrengthRecap:
    """The strength card.

    Parameters
    ----------
    sessions, prev_sessions : int
        Strength-training activities this month and in the comparison span.
    hours : float
        Elapsed hours. Moving time is never used: it drops inter-set rest and
        reads a 60-minute session as 13 minutes.
    working_sets, settled_sets : int
        Working sets recorded, and how many Garmin identified with certainty.
    tonnage_kg : float
        Load times reps over every working set, unidentified ones included.
    lifts : tuple of LiftLine
        Heaviest settled lifts, heaviest first.
    """

    sessions: int
    prev_sessions: int
    hours: float
    working_sets: int
    settled_sets: int
    tonnage_kg: float
    lifts: tuple[LiftLine, ...]


@dataclass(frozen=True)
class BodyRecap:
    """The body-and-recovery card.

    Parameters
    ----------
    weigh_ins : int
        Weigh-ins this month.
    trend_start_kg, trend_end_kg : float or None
        Trailing-mean weight entering and leaving the month. The trend rather
        than single readings, because a day's water swings exceed a month's
        real change.
    hrv_avg, prev_hrv_avg : float or None
        Mean nightly HRV this month and in the comparison span.
    hrv_nights : int
        Nights with an HRV reading.
    baseline_low, baseline_high : float or None
        Garmin's HRV baseline band on the last night of the month.
    load, prev_load : float
        Summed Garmin training load this month and in the comparison span.
    """

    weigh_ins: int
    trend_start_kg: float | None
    trend_end_kg: float | None
    hrv_avg: float | None
    prev_hrv_avg: float | None
    hrv_nights: int
    baseline_low: float | None
    baseline_high: float | None
    load: float
    prev_load: float


@dataclass(frozen=True)
class RaceRecap:
    """The race-calendar card.

    Parameters
    ----------
    raced : tuple of Race
        Races that fell inside the month.
    next_race : Race or None
        The first race after the month's last counted day.
    days_to_next : int or None
        Days from the month's last counted day to ``next_race``.
    """

    raced: tuple[Race, ...]
    next_race: Race | None
    days_to_next: int | None


@dataclass(frozen=True)
class MonthRecap:
    """Everything one month's story shows.

    Parameters
    ----------
    month : datetime.date
        First day of the month.
    through : datetime.date
        Last day counted: the month's end, or the build date mid-month.
    in_progress : bool
        Whether the month has not finished yet.
    active_days : int
        Days with at least one activity.
    sessions, prev_sessions : int
        Activities this month and in the comparison span.
    kind_counts : dict of str to int
        Activities this month per kind, in :data:`KIND_ORDER`.
    hours, prev_hours : float
        Elapsed hours across every activity.
    longest_streak : int
        Longest run of consecutive active days inside the month.
    calendar : tuple of DayMark
        One mark per day of the month, including days after ``through``.
    running : RunningRecap
        The running card.
    strength : StrengthRecap or None
        The strength card, ``None`` with no strength sessions.
    body : BodyRecap
        The body-and-recovery card.
    races : RaceRecap
        The race-calendar card.
    takeaways : tuple of str
        Short rule-based lines for the closing card.
    """

    month: date
    through: date
    in_progress: bool
    active_days: int
    sessions: int
    prev_sessions: int
    kind_counts: dict[str, int]
    hours: float
    prev_hours: float
    longest_streak: int
    calendar: tuple[DayMark, ...]
    running: RunningRecap
    strength: StrengthRecap | None
    body: BodyRecap
    races: RaceRecap
    takeaways: tuple[str, ...] = field(default_factory=tuple)

    @property
    def key(self) -> str:
        """``YYYY-MM`` identifier, used to namespace the month's elements."""
        return self.month.strftime("%Y-%m")

    @property
    def title(self) -> str:
        """Display name, e.g. ``"September 2026"``."""
        return self.month.strftime("%B %Y")


def _between(days: pd.Series, start: date, end: date) -> pd.Series:
    """Boolean mask of ``days`` falling in the inclusive span."""
    return (days >= start) & (days <= end)


def _activity_frame(activities: pd.DataFrame) -> pd.DataFrame:
    """Activities reduced to day, kind, km, elapsed hours and load."""
    if activities.empty:
        return pd.DataFrame(columns=["day", "type", "kind", "km", "hours", "load"])
    types = activities["activity_type"].fillna("").astype(str)
    frame = pd.DataFrame(
        {
            "day": pd.to_datetime(activities["start_time_local"], errors="coerce").dt.date,
            "type": types,
            "kind": types.map(_KIND_BY_TYPE).fillna(KIND_OTHER),
            "km": pd.to_numeric(activities["distance_m"], errors="coerce").fillna(0.0) / 1000.0,
            "hours": pd.to_numeric(activities["duration_s"], errors="coerce").fillna(0.0) / 3600.0,
            "load": pd.to_numeric(activities["training_load"], errors="coerce").fillna(0.0),
        }
    )
    return frame.dropna(subset=["day"])


def available_months(activities: pd.DataFrame, today: date) -> list[date]:
    """Every month from the first recorded activity to the build month.

    Parameters
    ----------
    activities : pandas.DataFrame
        Output of :func:`dashboard.query.fetch_activities`.
    today : datetime.date
        The build date.

    Returns
    -------
    list of datetime.date
        First days of the months, newest first. Empty with no activities.
    """
    frame = _activity_frame(activities)
    frame = frame[frame["day"] <= today]
    if frame.empty:
        return []
    months = []
    cursor = month_start(today)
    first = month_start(min(frame["day"]))
    while cursor >= first:
        months.append(cursor)
        cursor = previous_month(cursor)
    return months


def _longest_streak(days: set[date], start: date, end: date) -> int:
    """Longest run of consecutive days in ``days`` inside ``start..end``."""
    best = current = 0
    cursor = start
    while cursor <= end:
        current = current + 1 if cursor in days else 0
        best = max(best, current)
        cursor += timedelta(days=1)
    return best


def _calendar(frame: pd.DataFrame, first: date, last: date) -> tuple[DayMark, ...]:
    """One :class:`DayMark` per day of the month."""
    marks = []
    for offset in range((last - first).days + 1):
        day = first + timedelta(days=offset)
        today_rows = frame[frame["day"] == day]
        present = set(today_rows["kind"])
        run_km = float(today_rows.loc[today_rows["kind"] == KIND_RUN, "km"].sum())
        other_rows = today_rows[today_rows["kind"] == KIND_OTHER]
        others = tuple(
            _OTHER_LABEL.get(t, t.replace("_", " ").title()) + (f" {km:.0f}" if km >= 1 else "")
            for t, km in zip(other_rows["type"], other_rows["km"])
        )
        marks.append(
            DayMark(
                day=day,
                kinds=tuple(k for k in KIND_ORDER if k in present),
                run_km=round(run_km, 2),
                others=others,
            )
        )
    return tuple(marks)


def _median_easy_pace(trend: pd.DataFrame, start: date, end: date) -> float | None:
    """Median pace of outdoor easy runs in the span, ``None`` with none."""
    if trend.empty:
        return None
    days = trend["date"].dt.date
    easy = trend[
        _between(days, start, end)
        & trend["zone"].isin(am.EASY_ZONES)
        & ~trend["is_treadmill"]
    ]
    if easy.empty:
        return None
    return float(easy["pace_s_km"].median())


def _running(
    runs: pd.DataFrame,
    trend: pd.DataFrame,
    scored: pd.DataFrame,
    first: date,
    through: date,
    prev: tuple[date, date],
) -> RunningRecap:
    """Build the running card for ``first..through``."""
    days = runs["date"].dt.date if not runs.empty else pd.Series(dtype=object)
    in_month = runs[_between(days, first, through)] if not runs.empty else runs
    excluded = int(in_month["implausible"].sum()) if not in_month.empty else 0
    valid = am.valid_runs(in_month)

    prev_runs = runs[_between(days, *prev)] if not runs.empty else runs
    prev_km = float(am.valid_runs(prev_runs)["km"].sum()) if not prev_runs.empty else 0.0

    if valid.empty:
        longest_km, longest_label = 0.0, ""
    else:
        top = valid.loc[valid["km"].idxmax()]
        longest_km = float(top["km"])
        longest_label = f"{top['activity_name']} · {top['date']:%d %b}"

    weeks = _week_bars(valid, scored, first, through)

    band_km = {band: 0.0 for band in INTENSITY_BANDS}
    unzoned = 0.0
    if not trend.empty:
        month_trend = trend[_between(trend["date"].dt.date, first, through)]
        for band, zone_names in INTENSITY_BANDS.items():
            band_km[band] = round(
                float(month_trend.loc[month_trend["zone"].isin(zone_names), "km"].sum()), 1
            )
        unzoned = round(float(month_trend.loc[month_trend["zone"].isna(), "km"].sum()), 1)

    return RunningRecap(
        km=round(float(valid["km"].sum()), 1) if not valid.empty else 0.0,
        prev_km=round(prev_km, 1),
        runs=len(valid),
        hours=round(float(valid["seconds"].sum()) / 3600.0, 1) if not valid.empty else 0.0,
        outdoor_km=round(float(valid.loc[~valid["is_treadmill"], "km"].sum()), 1)
        if not valid.empty else 0.0,
        treadmill_km=round(float(valid.loc[valid["is_treadmill"], "km"].sum()), 1)
        if not valid.empty else 0.0,
        longest_km=round(longest_km, 1),
        longest_label=longest_label,
        weeks=weeks,
        band_km=band_km,
        unzoned_km=unzoned,
        easy_pace_s=_median_easy_pace(trend, first, through),
        prev_easy_pace_s=_median_easy_pace(trend, *prev),
        excluded_runs=excluded,
    )


def _week_bars(
    valid: pd.DataFrame, scored: pd.DataFrame, first: date, through: date
) -> tuple[WeekBar, ...]:
    """Run km per Monday-anchored week, clipped to the month's counted days."""
    bars = []
    monday = first - timedelta(days=first.weekday())
    run_days = valid["date"].dt.date if not valid.empty else pd.Series(dtype=object)
    plan_days = (
        pd.to_datetime(scored["session_date"]).dt.date
        if not scored.empty else pd.Series(dtype=object)
    )
    while monday <= through:
        lo, hi = max(monday, first), min(monday + timedelta(days=6), through)
        km = float(valid.loc[_between(run_days, lo, hi), "km"].sum()) if not valid.empty else 0.0
        planned = None
        if not scored.empty:
            week_plan = scored[_between(plan_days, lo, hi)]
            if not week_plan.empty:
                planned = round(float(week_plan["planned_km"].sum()), 1)
        bars.append(WeekBar(week_start=monday, first_day=lo, last_day=hi,
                            km=round(km, 1), planned_km=planned))
        monday += timedelta(days=7)
    return tuple(bars)


def _strength(
    frame: pd.DataFrame,
    sets: pd.DataFrame,
    first: date,
    through: date,
    prev: tuple[date, date],
) -> StrengthRecap | None:
    """Build the strength card, ``None`` when no strength session happened."""
    gym = frame[frame["kind"] == KIND_GYM]
    month_gym = gym[_between(gym["day"], first, through)]
    if month_gym.empty:
        return None
    prev_sessions = int(_between(gym["day"], *prev).sum())

    if sets.empty:
        month_sets = sets
    else:
        month_sets = sets[_between(sets["day"], first, through)]
    working = len(month_sets)
    settled = int(month_sets["settled"].sum()) if working else 0
    tonnage = (
        float((month_sets["weight_kg"].fillna(0) * month_sets["reps"].fillna(0)).sum())
        if working else 0.0
    )

    lifts: list[LiftLine] = []
    tops = sm.top_sets(sets)
    if not tops.empty:
        month_tops = tops[_between(tops["day"], first, through)]
        earlier = tops[tops["day"] < first]
        prior_best = earlier.groupby("label")["weight_kg"].max().to_dict()
        best = (
            month_tops.sort_values(["weight_kg", "day"], ascending=[False, True])
            .groupby("label", as_index=False)
            .first()
            .sort_values("weight_kg", ascending=False)
            .head(MAX_TOP_LIFTS)
        )
        for row in best.itertuples():
            previous = prior_best.get(row.label)
            lifts.append(
                LiftLine(
                    label=row.label,
                    weight_kg=float(row.weight_kg),
                    reps=None if pd.isna(row.reps) else float(row.reps),
                    day=row.day,
                    is_pr=previous is not None and float(row.weight_kg) > float(previous),
                )
            )

    return StrengthRecap(
        sessions=len(month_gym),
        prev_sessions=prev_sessions,
        hours=round(float(month_gym["hours"].sum()), 1),
        working_sets=working,
        settled_sets=settled,
        tonnage_kg=round(tonnage),
        lifts=tuple(lifts),
    )


def _mean_or_none(values: pd.Series) -> float | None:
    """Mean of the non-null values, ``None`` when there are none."""
    clean = values.dropna()
    return None if clean.empty else round(float(clean.mean()), 1)


def _body(
    frame: pd.DataFrame,
    weigh_ins: pd.DataFrame,
    hrv_series: pd.DataFrame,
    first: date,
    through: date,
    prev: tuple[date, date],
) -> BodyRecap:
    """Build the body-and-recovery card."""
    trend_start = trend_end = None
    count = 0
    if not weigh_ins.empty:
        trend = bm.trend_series(weigh_ins)
        trend_days = trend["measured_at_local"].dt.date
        in_month = trend[_between(trend_days, first, through)]
        count = len(in_month)
        if count:
            before = trend[trend_days < first]
            start_row = before.iloc[-1] if not before.empty else in_month.iloc[0]
            trend_start = round(float(start_row["trend_kg"]), 1)
            trend_end = round(float(in_month.iloc[-1]["trend_kg"]), 1)

    hrv_avg = prev_hrv = low = high = None
    nights = 0
    if not hrv_series.empty:
        hrv_days = pd.Series(hrv_series.index.date, index=hrv_series.index)
        month_hrv = hrv_series[_between(hrv_days, first, through).to_numpy()]
        prev_hrv_rows = hrv_series[_between(hrv_days, *prev).to_numpy()]
        hrv_avg = _mean_or_none(month_hrv["hrv_night"])
        prev_hrv = _mean_or_none(prev_hrv_rows["hrv_night"])
        nights = int(month_hrv["hrv_night"].notna().sum())
        banded = month_hrv.dropna(subset=["baseline_low", "baseline_high"])
        if not banded.empty:
            low = float(banded["baseline_low"].iloc[-1])
            high = float(banded["baseline_high"].iloc[-1])

    return BodyRecap(
        weigh_ins=count,
        trend_start_kg=trend_start,
        trend_end_kg=trend_end,
        hrv_avg=hrv_avg,
        prev_hrv_avg=prev_hrv,
        hrv_nights=nights,
        baseline_low=low,
        baseline_high=high,
        load=round(float(frame.loc[_between(frame["day"], first, through), "load"].sum())),
        prev_load=round(float(frame.loc[_between(frame["day"], *prev), "load"].sum())),
    )


def _races(races: tuple[Race, ...], first: date, through: date) -> RaceRecap:
    """Races inside the month and the countdown to the next one."""
    raced = tuple(r for r in races if first <= r.date <= through)
    upcoming = [r for r in races if r.date > through]
    next_race = min(upcoming, key=lambda r: r.date) if upcoming else None
    return RaceRecap(
        raced=raced,
        next_race=next_race,
        days_to_next=(next_race.date - through).days if next_race else None,
    )


def _pct_change(now: float, before: float) -> float | None:
    """Percentage change, ``None`` when there is no baseline to compare with."""
    if before <= 0:
        return None
    return 100.0 * (now - before) / before


def takeaways(recap: MonthRecap) -> tuple[str, ...]:
    """Derive the closing card's lines from fixed rules.

    Each line is a comparison the reader could check against the other cards;
    none is generated free-form, so none can claim what the data does not show.

    Parameters
    ----------
    recap : MonthRecap
        The month, with every card already built.

    Returns
    -------
    tuple of str
        Up to four lines, most important first.
    """
    lines: list[str] = []
    prev_name = previous_month(recap.month).strftime("%B")
    running = recap.running

    change = _pct_change(running.km, running.prev_km)
    if change is not None and running.km > 0:
        direction = "up" if change >= 0 else "down"
        lines.append(
            f"Running km {direction} {abs(change):.0f}% on {prev_name} "
            f"({running.prev_km:.0f} → {running.km:.0f} km)."
        )
    elif running.km > 0:
        lines.append(f"{running.km:.0f} km run across {running.runs} runs.")

    if running.easy_pace_s is not None and running.prev_easy_pace_s is not None:
        delta = running.easy_pace_s - running.prev_easy_pace_s
        if abs(delta) >= 3:
            word = "faster" if delta < 0 else "slower"
            lines.append(
                f"Easy outdoor pace {abs(delta):.0f} s/km {word} than {prev_name}."
            )

    easy_km = running.band_km.get("Easy", 0.0)
    zoned = sum(running.band_km.values())
    if zoned > 0:
        lines.append(f"{100 * easy_km / zoned:.0f}% of run km at easy heart rate.")

    if recap.strength is not None:
        prs = [lift.label for lift in recap.strength.lifts if lift.is_pr]
        if prs:
            lines.append("New top set: " + ", ".join(prs) + ".")

    if recap.longest_streak >= 5:
        lines.append(f"Longest streak: {recap.longest_streak} active days in a row.")

    return tuple(lines[:4])


def build_month_recap(
    month: date,
    today: date,
    activities: pd.DataFrame,
    runs: pd.DataFrame,
    zones: pd.DataFrame,
    scored_sessions: pd.DataFrame,
    strength_sets: pd.DataFrame,
    weigh_ins: pd.DataFrame,
    hrv_series: pd.DataFrame,
    races: tuple[Race, ...],
) -> MonthRecap:
    """Reduce one month of every data source to a :class:`MonthRecap`.

    Parameters
    ----------
    month : datetime.date
        Any day of the month to recap.
    today : datetime.date
        The build date; a month containing it is counted up to it.
    activities : pandas.DataFrame
        Output of :func:`dashboard.query.fetch_activities`.
    runs : pandas.DataFrame
        Output of :func:`dashboard.activity_metrics.prepare_runs`.
    zones : pandas.DataFrame
        Output of :func:`dashboard.query.fetch_training_zones`.
    scored_sessions : pandas.DataFrame
        Planned sessions scored by :func:`dashboard.adherence.score_sessions`;
        may be empty.
    strength_sets : pandas.DataFrame
        Output of :func:`dashboard.strength_metrics.prepare_sets`.
    weigh_ins : pandas.DataFrame
        Output of :func:`dashboard.body_metrics.prepare_weigh_ins`.
    hrv_series : pandas.DataFrame
        Output of :func:`dashboard.metrics.build_hrv_series`.
    races : tuple of Race
        The race calendar.

    Returns
    -------
    MonthRecap
        The month's figures, ready to render.
    """
    first = month_start(month)
    last = month_end(first)
    through = min(last, today)
    prev = comparison_window(first, through)

    frame = _activity_frame(activities)
    month_rows = frame[_between(frame["day"], first, through)]
    prev_rows = frame[_between(frame["day"], *prev)]
    active = set(month_rows["day"])

    trend = am.pace_trend(runs, zones)

    recap = MonthRecap(
        month=first,
        through=through,
        in_progress=through < last,
        active_days=len(active),
        sessions=len(month_rows),
        prev_sessions=len(prev_rows),
        kind_counts={k: int((month_rows["kind"] == k).sum()) for k in KIND_ORDER},
        hours=round(float(month_rows["hours"].sum()), 1),
        prev_hours=round(float(prev_rows["hours"].sum()), 1),
        longest_streak=_longest_streak(active, first, through),
        calendar=_calendar(frame, first, last),
        running=_running(runs, trend, scored_sessions, first, through, prev),
        strength=_strength(frame, strength_sets, first, through, prev),
        body=_body(frame, weigh_ins, hrv_series, first, through, prev),
        races=_races(races, first, through),
    )
    return replace(recap, takeaways=takeaways(recap))


# --------------------------------------------------------------------------
# Year in review ("Wrapped")
# --------------------------------------------------------------------------

# Hours are ranked per display group, not per Garmin type: an indoor-cardio
# class and a multisport simulation are both Hyrox work to the reader.
_YEAR_GROUP = {
    "running": "Outdoor runs",
    "treadmill_running": "Treadmill",
    "strength_training": "Strength",
    "indoor_cardio": "Hyrox and classes",
    "multi_sport": "Hyrox and classes",
    "hiit": "HIIT",
    "hiking": "Hikes",
    "cycling": "Rides",
    "indoor_cycling": "Rides",
}

# The ranked list on the top-five card.
YEAR_TOP_GROUPS = 5

# A lift needs settled top sets in at least this many months before its
# first-to-best change is reported: one month is a single session, not a climb.
MIN_GAIN_MONTHS = 3

# Sessions starting before this hour count as early.
EARLY_HOUR = 8


@dataclass(frozen=True)
class RaceDay:
    """One race of the year with what the watch recorded that day.

    Parameters
    ----------
    race : Race
        The calendar entry, including the official result when recorded.
    seconds : float or None
        Elapsed time of the race-day activity, ``None`` when none was found.
    km : float or None
        Its distance in km, ``None`` for a station race or no activity.
    """

    race: Race
    seconds: float | None
    km: float | None

    @property
    def label(self) -> str:
        """Display name: the event's own name, else the race label."""
        return self.race.event or self.race.name


@dataclass(frozen=True)
class LiftGain:
    """The year's largest settled top-set climb on one lift.

    Parameters
    ----------
    label : str
        Lift name, as on the strength tab.
    monthly : tuple of (datetime.date, float)
        First day of each month with a settled top set, and that month's
        heaviest top set in kg.
    """

    label: str
    monthly: tuple[tuple[date, float], ...]

    @property
    def start_kg(self) -> float:
        """Top set of the first month with data."""
        return self.monthly[0][1]

    @property
    def best_kg(self) -> float:
        """Heaviest monthly top set of the year."""
        return max(kg for _, kg in self.monthly)


@dataclass(frozen=True)
class YearRecap:
    """One calendar year, reduced to what the Wrapped cards show.

    Parameters
    ----------
    year : int
        The calendar year.
    through : datetime.date
        Last counted day: 31 December, or the build date for the current year.
    days_elapsed : int
        Days from 1 January to ``through``, inclusive.
    active_days : int
        Days with at least one recorded activity.
    sessions : int
        Activities recorded.
    hours : float
        Elapsed hours across them.
    longest_streak : int
        Longest run of consecutive active days.
    streak_end : datetime.date or None
        Last day of that streak (the earliest, on a tie).
    group_hours : tuple of (str, float)
        Hours per display group, most first.
    calendar : tuple of DayMark
        One mark per day from 1 January to 31 December.
    month_km : tuple of float
        Valid run km per month, January first; months after ``through`` are 0.
    run_km : float
        Valid run km for the year.
    runs : int
        Valid runs.
    outdoor_km, treadmill_km : float
        The run km split by surface.
    excluded_runs : int
        Runs dropped for an implausible pace.
    longest_run_km : float
        Longest valid run.
    longest_run_day : datetime.date or None
        Its date.
    best_week_start : datetime.date or None
        Monday of the week with the most run km.
    best_week_km : float
        That week's run km.
    start_hours : tuple of int
        Sessions by local starting hour, index 0 being 00:00-00:59.
    weekday_counts : tuple of int
        Sessions by weekday, Monday first.
    earliest_start : pandas.Timestamp or None
        The session that started earliest in the day.
    reps : int
        Reps across every working set, guessed movements included.
    working_sets : int
        Working sets recorded.
    tonnage_kg : float
        Load times reps across those sets.
    gain : LiftGain or None
        The lift with the largest first-month-to-best climb, settled sets only.
    races : tuple of RaceDay
        Races raced by ``through``, in date order.
    next_race : Race or None
        The first race after ``through``.
    days_to_next : int or None
        Days from ``through`` to it.
    takeaways : tuple of str
        Closing lines from fixed rules.
    """

    year: int
    through: date
    days_elapsed: int
    active_days: int
    sessions: int
    hours: float
    longest_streak: int
    streak_end: date | None
    group_hours: tuple[tuple[str, float], ...]
    calendar: tuple[DayMark, ...]
    month_km: tuple[float, ...]
    run_km: float
    runs: int
    outdoor_km: float
    treadmill_km: float
    excluded_runs: int
    longest_run_km: float
    longest_run_day: date | None
    best_week_start: date | None
    best_week_km: float
    start_hours: tuple[int, ...]
    weekday_counts: tuple[int, ...]
    earliest_start: pd.Timestamp | None
    reps: int
    working_sets: int
    tonnage_kg: float
    gain: LiftGain | None
    races: tuple[RaceDay, ...]
    next_race: Race | None
    days_to_next: int | None
    takeaways: tuple[str, ...] = field(default_factory=tuple)

    @property
    def key(self) -> str:
        """``YYYY`` identifier, used to namespace the year's elements."""
        return str(self.year)

    @property
    def title(self) -> str:
        """Display name, e.g. ``"2026 Wrapped"``."""
        return f"{self.year} Wrapped"

    @property
    def in_progress(self) -> bool:
        """Whether the year is still being counted."""
        return self.through < date(self.year, 12, 31)

    @property
    def early_share(self) -> float:
        """Share of sessions starting before :data:`EARLY_HOUR`."""
        total = sum(self.start_hours)
        return sum(self.start_hours[:EARLY_HOUR]) / total if total else 0.0


def available_years(activities: pd.DataFrame, today: date) -> list[int]:
    """Every calendar year with a recorded activity, newest first.

    Parameters
    ----------
    activities : pandas.DataFrame
        Output of :func:`dashboard.query.fetch_activities`.
    today : datetime.date
        The build date; later activities are ignored.

    Returns
    -------
    list of int
        Years, newest first. Empty with no activities.

    Examples
    --------
    >>> frame = pd.DataFrame({"start_time_local": ["2025-12-31T07:00:00",
    ...                                            "2026-01-02T07:00:00"],
    ...                       "activity_type": ["running"] * 2,
    ...                       "distance_m": [5000] * 2, "duration_s": [1500] * 2,
    ...                       "training_load": [50] * 2})
    >>> available_years(frame, date(2026, 12, 8))
    [2026, 2025]
    """
    frame = _activity_frame(activities)
    days = [d for d in frame["day"] if d <= today]
    return sorted({d.year for d in days}, reverse=True)


def wrapped_season_year(today: date) -> int | None:
    """The year whose Wrapped the Recap tab opens on, if it is Wrapped season.

    December opens the current year, still in progress; January opens the year
    just finished. The rest of the year the tab opens on the last finished
    month.

    Parameters
    ----------
    today : datetime.date
        The build date.

    Returns
    -------
    int or None
        The year to open, or ``None`` outside December and January.

    Examples
    --------
    >>> wrapped_season_year(date(2026, 12, 8))
    2026
    >>> wrapped_season_year(date(2027, 1, 15))
    2026
    >>> wrapped_season_year(date(2027, 2, 1)) is None
    True
    """
    if today.month == 12:
        return today.year
    if today.month == 1:
        return today.year - 1
    return None


def _streak_with_end(days: set[date], start: date, end: date) -> tuple[int, date | None]:
    """Longest consecutive-day run inside ``start..end`` and its last day."""
    best, best_end, current = 0, None, 0
    cursor = start
    while cursor <= end:
        current = current + 1 if cursor in days else 0
        if current > best:
            best, best_end = current, cursor
        cursor += timedelta(days=1)
    return best, best_end


def _start_times(activities: pd.DataFrame, first: date, through: date) -> pd.DataFrame:
    """Local start timestamp and name of every activity in the span.

    ``start_time_local`` is the wall clock in Santiago; it is parsed as-is and
    never converted, or a 07:12 session would read as a 10:12 one.
    """
    if activities.empty:
        return pd.DataFrame(columns=["start", "activity_name"])
    start = pd.to_datetime(activities["start_time_local"], errors="coerce")
    out = pd.DataFrame({"start": start, "activity_name": activities["activity_name"]})
    out = out.dropna(subset=["start"])
    return out[_between(out["start"].dt.date, first, through)]


def _group_hours(frame: pd.DataFrame) -> tuple[tuple[str, float], ...]:
    """Hours per display group, most first, ties broken by name."""
    if frame.empty:
        return ()
    groups = frame["type"].map(_YEAR_GROUP)
    groups = groups.fillna(frame["type"].str.replace("_", " ").str.capitalize())
    totals = frame.groupby(groups)["hours"].sum()
    ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    return tuple((str(name), round(float(h), 1)) for name, h in ranked if h > 0)


def _best_week(valid: pd.DataFrame, first: date, through: date) -> tuple[date | None, float]:
    """Monday and km of the week with the most run km, clipped to the year."""
    if valid.empty:
        return None, 0.0
    days = valid["date"].dt.date
    mondays = days.map(lambda d: d - timedelta(days=d.weekday()))
    totals = valid.groupby(mondays.to_numpy())["km"].sum()
    if totals.empty:
        return None, 0.0
    best = max(totals.items(), key=lambda item: (item[1], -item[0].toordinal()))
    return best[0], round(float(best[1]), 1)


def _lift_gain(sets: pd.DataFrame, first: date, through: date) -> LiftGain | None:
    """The settled lift whose year-best top set rose most over its first month.

    Measured in kg, first month with data to the heaviest month after it. A
    lift whose best came in its first month has no climb and is skipped.
    """
    tops = sm.top_sets(sets)
    if tops.empty:
        return None
    tops = tops[_between(tops["day"], first, through)]
    best: LiftGain | None = None
    best_gain = 0.0
    for label, rows in tops.groupby("label"):
        monthly = (
            rows.assign(month=rows["day"].map(month_start))
            .groupby("month")["weight_kg"].max()
            .sort_index()
        )
        if len(monthly) < MIN_GAIN_MONTHS:
            continue
        candidate = LiftGain(
            label=str(label),
            monthly=tuple((m, float(kg)) for m, kg in monthly.items()),
        )
        gain = candidate.best_kg - candidate.start_kg
        if gain > best_gain:
            best, best_gain = candidate, gain
    return best


def _race_day(race: Race, activities: pd.DataFrame) -> RaceDay:
    """Find the race-day activity: the longest for a station race, else the
    run with the highest average heart rate (warm-ups and cool-downs are
    easier, so the effort itself is the hardest run that day)."""
    if activities.empty:
        return RaceDay(race=race, seconds=None, km=None)
    days = pd.to_datetime(activities["start_time_local"], errors="coerce").dt.date
    today_rows = activities[days == race.date]
    if today_rows.empty:
        return RaceDay(race=race, seconds=None, km=None)
    runs = today_rows[today_rows["activity_type"].isin(am.RUN_TYPES)]
    if race.name != "hyrox" and not runs.empty:
        pick = runs.loc[pd.to_numeric(runs["avg_hr"], errors="coerce").fillna(0).idxmax()]
        km = float(pick["distance_m"]) / 1000.0 if pd.notna(pick["distance_m"]) else None
    else:
        pick = today_rows.loc[pd.to_numeric(today_rows["duration_s"], errors="coerce").fillna(0).idxmax()]
        km = None
    seconds = pd.to_numeric(pd.Series([pick["duration_s"]]), errors="coerce").iloc[0]
    return RaceDay(
        race=race,
        seconds=None if pd.isna(seconds) else float(seconds),
        km=None if km is None else round(km, 2),
    )


def year_takeaways(recap: YearRecap) -> tuple[str, ...]:
    """Derive the closing card's lines from fixed rules.

    Parameters
    ----------
    recap : YearRecap
        The year, with every figure already built.

    Returns
    -------
    tuple of str
        Up to four lines, each checkable against another card.
    """
    lines: list[str] = []
    if recap.run_km > 0:
        busiest = max(range(12), key=lambda i: (recap.month_km[i], -i))
        month_name = date(recap.year, busiest + 1, 1).strftime("%B")
        lines.append(f"Busiest month: {month_name}, {recap.month_km[busiest]:.0f} km run.")
    if recap.best_week_start is not None:
        end = recap.best_week_start + timedelta(days=6)
        lines.append(
            f"Biggest week: {recap.best_week_km:.1f} km, "
            f"{recap.best_week_start.day} {recap.best_week_start:%b} to {end.day} {end:%b}."
        )
    if recap.longest_run_day is not None:
        lines.append(
            f"Longest run: {recap.longest_run_km:.1f} km on "
            f"{recap.longest_run_day.day} {recap.longest_run_day:%B}."
        )
    if recap.sessions:
        lines.append(f"{100 * recap.early_share:.0f}% of sessions started before {EARLY_HOUR} a.m.")
    return tuple(lines[:4])


def build_year_recap(
    year: int,
    today: date,
    activities: pd.DataFrame,
    runs: pd.DataFrame,
    strength_sets: pd.DataFrame,
    races: tuple[Race, ...],
) -> YearRecap:
    """Reduce one calendar year of training to a :class:`YearRecap`.

    Parameters
    ----------
    year : int
        The calendar year to recap.
    today : datetime.date
        The build date; the current year is counted up to it.
    activities : pandas.DataFrame
        Output of :func:`dashboard.query.fetch_activities`.
    runs : pandas.DataFrame
        Output of :func:`dashboard.activity_metrics.prepare_runs`.
    strength_sets : pandas.DataFrame
        Output of :func:`dashboard.strength_metrics.prepare_sets`.
    races : tuple of Race
        The race calendar.

    Returns
    -------
    YearRecap
        The year's figures, ready to render.

    Examples
    --------
    >>> recap = build_year_recap(2026, date(2026, 12, 8), activities, runs,
    ...                          sets, DEFAULT_CONFIG.races)  # doctest: +SKIP
    >>> recap.title  # doctest: +SKIP
    '2026 Wrapped'
    """
    first = date(year, 1, 1)
    last = date(year, 12, 31)
    through = min(last, today)

    frame = _activity_frame(activities)
    rows = frame[_between(frame["day"], first, through)]
    active = set(rows["day"])
    streak, streak_end = _streak_with_end(active, first, through)

    run_days = runs["date"].dt.date if not runs.empty else pd.Series(dtype=object)
    in_year = runs[_between(run_days, first, through)] if not runs.empty else runs
    valid = am.valid_runs(in_year)
    excluded = int(in_year["implausible"].sum()) if not in_year.empty else 0
    if valid.empty:
        month_km = (0.0,) * 12
        longest_km, longest_day = 0.0, None
    else:
        by_month = valid.groupby(valid["date"].dt.month)["km"].sum()
        month_km = tuple(round(float(by_month.get(m, 0.0)), 1) for m in range(1, 13))
        top = valid.loc[valid["km"].idxmax()]
        longest_km, longest_day = round(float(top["km"]), 1), top["date"].date()
    best_week_start, best_week_km = _best_week(valid, first, through)

    starts = _start_times(activities, first, through)
    hours = starts["start"].dt.hour.value_counts()
    start_hours = tuple(int(hours.get(h, 0)) for h in range(24))
    weekdays = starts["start"].dt.dayofweek.value_counts()
    weekday_counts = tuple(int(weekdays.get(d, 0)) for d in range(7))
    earliest = None
    if not starts.empty:
        minutes = starts["start"].dt.hour * 60 + starts["start"].dt.minute
        earliest = starts.loc[minutes.idxmin(), "start"]

    if strength_sets.empty:
        year_sets = strength_sets
    else:
        year_sets = strength_sets[_between(strength_sets["day"], first, through)]
    reps = int(year_sets["reps"].fillna(0).sum()) if not year_sets.empty else 0
    tonnage = (
        float((year_sets["weight_kg"].fillna(0) * year_sets["reps"].fillna(0)).sum())
        if not year_sets.empty else 0.0
    )

    raced = tuple(
        _race_day(r, activities)
        for r in sorted(races, key=lambda r: r.date)
        if first <= r.date <= through
    )
    upcoming = [r for r in races if r.date > through]
    next_race = min(upcoming, key=lambda r: r.date) if upcoming else None

    recap = YearRecap(
        year=year,
        through=through,
        days_elapsed=(through - first).days + 1,
        active_days=len(active),
        sessions=len(rows),
        hours=round(float(rows["hours"].sum()), 1),
        longest_streak=streak,
        streak_end=streak_end,
        group_hours=_group_hours(rows),
        calendar=_calendar(frame, first, last),
        month_km=month_km,
        run_km=round(float(valid["km"].sum()), 1) if not valid.empty else 0.0,
        runs=len(valid),
        outdoor_km=round(float(valid.loc[~valid["is_treadmill"], "km"].sum()), 1)
        if not valid.empty else 0.0,
        treadmill_km=round(float(valid.loc[valid["is_treadmill"], "km"].sum()), 1)
        if not valid.empty else 0.0,
        excluded_runs=excluded,
        longest_run_km=longest_km,
        longest_run_day=longest_day,
        best_week_start=best_week_start,
        best_week_km=best_week_km,
        start_hours=start_hours,
        weekday_counts=weekday_counts,
        earliest_start=earliest,
        reps=reps,
        working_sets=len(year_sets),
        tonnage_kg=round(tonnage),
        gain=_lift_gain(strength_sets, first, through),
        races=raced,
        next_race=next_race,
        days_to_next=(next_race.date - through).days if next_race else None,
    )
    return replace(recap, takeaways=year_takeaways(recap))
