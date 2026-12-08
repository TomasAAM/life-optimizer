"""The Recap tab: each month as a set of Instagram-story cards.

Every card is a fixed 360 x 640 CSS-pixel frame -- exactly 9:16 -- so a PNG
exported at a pixel ratio of 3 is a 1080 x 1920 story with nothing cropped.
The viewer scales the stage around the cards with a CSS transform rather than
resizing the cards themselves, which keeps the exported image identical on a
phone and on a laptop.

The cards are styled as a printed race poster: paper, black ink and one signal
orange, set in a condensed grotesque. They carry their own fixed palette rather
than the page's light and dark tokens, because an image meant to leave the
dashboard has to look the same whichever scheme the browser was in. How each
number is derived is explained under the viewer, not printed on the images.

Three things html-to-image does not carry into the exported image, each of
which the markup below works around: stylesheet rules on SVG ``<text>``, CSS
counters, and rules whose colour comes from a page-level custom property.

The page is static, so every month is rendered at build time and switched
client-side, the same way the plan tab's week strip works.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, timedelta
from html import escape

from dashboard import recap_metrics as rm
from plan.pace import seconds_to_pace

# Pinned rather than "latest" so a release can never change the export
# silently. ``htmlToImage`` is the global the UMD build defines.
HTML_TO_IMAGE_SRC = "https://cdn.jsdelivr.net/npm/html-to-image@1.11.13/dist/html-to-image.js"

# Archivo's width axis gives the condensed poster numerals and the normal-width
# text from one family.
RECAP_FONTS_HREF = (
    "https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@62..125,300..900&display=swap"
)

CARD_WIDTH_PX = 360
CARD_HEIGHT_PX = 640
EXPORT_WIDTH_PX = 1080

PAPER = "#ECE6DA"
INK = "#16130F"
SIGNAL = "#FF4D00"

KIND_LABEL = {
    rm.KIND_RUN: ("run", "runs"),
    rm.KIND_GYM: ("gym", "gym"),
    rm.KIND_HYROX: ("Hyrox", "Hyrox"),
    rm.KIND_OTHER: ("other", "other"),
}

_GRAIN = (
    "url(\"data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='160' "
    "height='160'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' "
    "baseFrequency='.85' numOctaves='2'/%3E%3C/filter%3E%3Crect width='100%25' "
    "height='100%25' filter='url(%23n)'/%3E%3C/svg%3E\")"
)


def _change(now: float, before: float, prev_name: str, unit: str = "%",
            decimals: int = 0) -> str:
    """Plain-text change against the comparison span, e.g. ``"+3% on Aug"``.

    Parameters
    ----------
    now, before : float
        This month's value and the comparison span's.
    prev_name : str
        Short name of the previous month.
    unit : str, optional
        ``"%"`` for a relative change, anything else for an absolute one with
        that unit appended.
    decimals : int, optional
        Decimals shown for an absolute change.

    Returns
    -------
    str
        The change, or an empty string when there is no baseline.

    Examples
    --------
    >>> _change(204, 198, "Aug")
    '+3% on Aug'
    >>> _change(7, 8, "Aug", unit="", decimals=0)
    '−1 on Aug'
    """
    if unit == "%":
        if before <= 0:
            return ""
        change = 100.0 * (now - before) / before
        text = f"{abs(change):.0f}%"
        shown = round(change)
    else:
        change = now - before
        text = f"{abs(change):.{decimals}f}{unit}"
        shown = round(change, decimals)
    if shown == 0:
        return f"same as {prev_name}"
    sign = "+" if change > 0 else "−"
    return f"{sign}{text} on {prev_name}"


def _fmt_km(km: float) -> str:
    """Kilometres with one decimal under 100 and none above."""
    return f"{km:.0f}" if km >= 100 else f"{km:.1f}"


def _prev(recap: rm.MonthRecap) -> str:
    """Short name of the month before the recapped one."""
    return rm.previous_month(recap.month).strftime("%b")


# The title is set at 66 px, at which nine condensed capitals ("SEPTEMBER")
# fill the card's width; longer titles scale down so they never run off it.
_TITLE_PX = 66
_TITLE_FITS = 9


def _title_fit(title: str) -> str:
    """Inline font size for a title longer than the card's width allows."""
    if len(title) <= _TITLE_FITS:
        return ""
    return f" style='font-size:{_TITLE_PX * _TITLE_FITS / len(title):.0f}px'"


def _card(recap: rm.MonthRecap, card_id: str, title: str, body: str) -> str:
    """Wrap a card body in the shared 9:16 poster frame.

    The page number is left as a ``__PAGE__`` placeholder and filled in by
    :func:`story_cards`, which is the only place that knows how many cards the
    month ends up with.
    """
    when = f"{recap.month:%m} / {recap.month:%Y}" + (" · so far" if recap.in_progress else "")
    return (
        f"<article class='story-card' data-card='{card_id}' "
        f"data-file='recap-{recap.key}-{card_id}.png' aria-label='{escape(title)}'>"
        f"<div class='p-grain'></div>"
        f"<div class='p-top'><span>Training log</span><span>{when}</span>"
        f"<span>__PAGE__</span></div>"
        f"<h1 class='p-title'{_title_fit(title)}>{escape(title)}</h1>"
        f"<div class='p-body'>{body}</div></article>"
    )


def _cell(mark: rm.DayMark, through) -> str:
    """One calendar square. Every kind of session gets its own treatment."""
    day = f"<b>{mark.day.day}</b>"
    if mark.day > through:
        return f"<i class='c future'>{day}</i>"
    kinds = set(mark.kinds)
    if not kinds:
        return f"<i class='c rest'>{day}</i>"

    if rm.KIND_RUN in kinds:
        extras = [k for k in (rm.KIND_GYM, rm.KIND_HYROX) if k in kinds]
        if rm.KIND_OTHER in kinds:
            extras.append(rm.KIND_OTHER)
        band = ""
        if extras:
            short = len(extras) > 1
            band = "<u class='band'>" + "".join(
                f"<span class='t-{k}'>{_tag(k, short)}</span>" for k in extras
            ) + "</u>"
        return (f"<i class='c run{' has-band' if band else ''}'>{day}"
                f"<em>{mark.run_km:.0f}</em>{band}</i>")

    if rm.KIND_HYROX in kinds:
        if rm.KIND_GYM in kinds:
            return (f"<i class='c hyrox has-band'>{day}<s>HYROX</s>"
                    f"<u class='band'><span class='t-gym'>GYM</span></u></i>")
        return f"<i class='c hyrox'>{day}<s>HYROX</s></i>"
    if rm.KIND_GYM in kinds:
        # Labelled on the same band as a run double: text laid straight onto
        # the hatching is unreadable.
        return (f"<i class='c gym'><span class='hatch'></span>{day}"
                f"<u class='band'><span class='t-gym'>GYM</span></u></i>")
    label = escape(mark.others[0].upper()) if mark.others else "OTHER"
    return f"<i class='c other'>{day}<s>{label}</s></i>"


def _tag(kind: str, short: bool) -> str:
    """Band label for a session done on the same day as a run."""
    if kind == rm.KIND_HYROX:
        return "HX" if short else "HYROX"
    if kind == rm.KIND_GYM:
        return "GYM"
    return "+"


def _calendar_html(recap: rm.MonthRecap) -> str:
    """Monday-first month grid with a legend that doubles as the session count."""
    lead = "".join("<i class='c pad'></i>" for _ in range(recap.month.weekday()))
    cells = "".join(_cell(m, recap.through) for m in recap.calendar)
    rows = -(-(recap.month.weekday() + len(recap.calendar)) // 7)
    dow = "".join(f"<span>{d}</span>" for d in ("M", "T", "W", "T", "F", "S", "S"))
    legend = "".join(
        f"<span><i class='sw sw-{k}'></i>{recap.kind_counts.get(k, 0)} "
        f"{KIND_LABEL[k][0 if recap.kind_counts.get(k, 0) == 1 else 1]}</span>"
        for k in rm.KIND_ORDER
    )
    cls = "cal rows-6" if rows > 5 else "cal"
    return (f"<div class='dow'>{dow}</div><div class='{cls}'>{lead}{cells}</div>"
            f"<div class='legend'>{legend}</div>")


def _row(items: list[tuple[str, str]]) -> str:
    """A ruled row of figures, each with a small caption underneath."""
    cols = "".join(f"<div><strong>{v}</strong>{escape(c)}</div>" for v, c in items)
    return f"<div class='p-row cols-{len(items)}'>{cols}</div>"


def _cover_card(recap: rm.MonthRecap) -> str:
    """Card 1: the month at a glance, and every day of it."""
    run = recap.running
    change = _change(run.km, run.prev_km, _prev(recap))
    body = (
        f"<div class='big'><strong>{_fmt_km(run.km)}</strong>"
        f"<span>km<br>run</span></div>"
        + (f"<p class='sub'>{change}</p>" if change else "")
        + _row([(f"{recap.hours:.0f}h", "trained"),
                (f"{recap.active_days}", f"of {recap.through.day} days"),
                (f"{recap.sessions}", "sessions")])
        + _calendar_html(recap)
    )
    return _card(recap, "cover", f"{recap.month:%B}", body)


# SVG text is styled with presentation attributes, not stylesheet classes:
# html-to-image does not carry class rules onto SVG text.
_SVG_FONT = "font-family=\"Archivo, sans-serif\" text-anchor='middle'"


def _week_bars_svg(weeks: tuple[rm.WeekBar, ...]) -> str:
    """Weekly run km as ink bars, with the planned km of the same days in orange."""
    if not weeks:
        return ""
    width, height, top, bottom = 320, 150, 14, 20
    peak = max([w.km for w in weeks] + [w.planned_km or 0 for w in weeks] + [1.0])
    slot = width / len(weeks)
    bar_w = min(44.0, slot * 0.66)
    scale = (height - top - bottom) / peak
    base = height - bottom
    parts = [f"<svg class='bars' viewBox='0 0 {width} {height}' role='img' "
             f"aria-label='Run km per week'>"]
    for i, week in enumerate(weeks):
        cx = slot * (i + 0.5)
        h = max(week.km * scale, 0)
        parts.append(f"<rect x='{cx - bar_w / 2:.1f}' y='{base - h:.1f}' width='{bar_w:.1f}' "
                     f"height='{h:.1f}' fill='{INK}'/>")
        if week.planned_km:
            py = base - week.planned_km * scale
            parts.append(f"<rect x='{cx - bar_w / 2 - 3:.1f}' y='{py - 1.5:.1f}' "
                         f"width='{bar_w + 6:.1f}' height='3' fill='{SIGNAL}'/>")
        # Inside the foot of the bar, where the planned line can never cross it.
        inside = h > 22
        ty = base - 7 if inside else base - h - 5
        fill = PAPER if inside else INK
        parts.append(f"<text x='{cx:.1f}' y='{ty:.1f}' {_SVG_FONT} font-size='14' "
                     f"font-weight='800' fill='{fill}'>{week.km:.0f}</text>")
        days = (f"{week.first_day.day}" if week.first_day == week.last_day
                else f"{week.first_day.day}–{week.last_day.day}")
        parts.append(f"<text x='{cx:.1f}' y='{height - 5}' {_SVG_FONT} font-size='10' "
                     f"font-weight='500' fill='{INK}'>{days}</text>")
    parts.append("</svg>")
    return "".join(parts)


def _intensity_html(band_km: dict[str, float]) -> str:
    """One bar split by intensity: ink easy, orange tempo, hatched threshold."""
    total = sum(band_km.values())
    if total <= 0:
        return ""
    cls = {"Easy": "b-easy", "Tempo": "b-tempo", "Threshold+": "b-hard"}
    segs = "".join(
        f"<span class='{cls[b]}' style='width:{100 * km / total:.1f}%'></span>"
        for b, km in band_km.items() if km > 0
    )
    keys = "".join(
        f"<span><i class='sw {cls[b]}'></i>{b} {100 * km / total:.0f}%</span>"
        for b, km in band_km.items()
    )
    return f"<div class='stack'>{segs}</div><div class='legend'>{keys}</div>"


def _line(label: str, value: str) -> str:
    """A ruled label/value line."""
    return f"<div class='p-line'><span>{escape(label)}</span><strong>{value}</strong></div>"


def _running_card(recap: rm.MonthRecap) -> str:
    """Card 2: volume, the shape of the weeks, intensity and easy pace."""
    run = recap.running
    surface = ("all outdoors" if run.treadmill_km == 0
               else f"{_fmt_km(run.treadmill_km)} on the treadmill")
    change = _change(run.km, run.prev_km, _prev(recap))
    sub = " · ".join(x for x in (f"{run.runs} runs", f"{run.hours:.1f} h", surface, change) if x)
    lines = ""
    if run.longest_km:
        lines += _line("Longest run", f"{run.longest_km:.1f} km · "
                       f"{escape(run.longest_label.split(' · ')[-1])}")
    if run.easy_pace_s is not None:
        before = (f" <em>{_prev(recap)} {seconds_to_pace(run.prev_easy_pace_s)}</em>"
                  if run.prev_easy_pace_s is not None else "")
        lines += _line("Easy pace", f"{seconds_to_pace(run.easy_pace_s)}/km{before}")
    body = (
        f"<div class='big'><strong>{_fmt_km(run.km)}</strong><span>km</span></div>"
        f"<p class='sub'>{sub}</p>"
        f"<h3>Week by week <em>— orange is the plan</em></h3>{_week_bars_svg(run.weeks)}"
        f"<h3>Intensity <em>— by average heart rate</em></h3>{_intensity_html(run.band_km)}"
        f"<div class='p-lines'>{lines}</div>"
    )
    return _card(recap, "running", "Running", body)


def _strength_card(recap: rm.MonthRecap) -> str:
    """Card 3: sessions, work and the heaviest named lifts."""
    st = recap.strength
    if st is None:
        return ""
    lifts = "".join(
        f"<li><div><span class='lift'>{escape(l.label)}</span>"
        + ("<i class='pr'>PR</i>" if l.is_pr else "")
        + f"<small>{l.day:%d %b}</small></div>"
        + f"<strong>{l.weight_kg:g}<span>kg</span>"
        + (f" × {l.reps:g}" if l.reps else "") + "</strong></li>"
        for l in st.lifts
    )
    diff = st.sessions - st.prev_sessions
    change = (f"same as {_prev(recap)}" if diff == 0
              else f"{abs(diff)} {'more' if diff > 0 else 'fewer'} than {_prev(recap)}")
    body = (
        f"<div class='big'><strong>{st.sessions}</strong><span>gym<br>sessions</span></div>"
        + (f"<p class='sub'>{change}</p>" if change else "")
        + _row([(f"{st.tonnage_kg / 1000:.1f}t", "moved"),
                (str(st.working_sets), "working sets"),
                (f"{st.hours:.1f}h", "under the bar")])
        + (f"<h3>Heaviest sets</h3><ul class='lifts'>{lifts}</ul>" if lifts else "")
    )
    return _card(recap, "strength", "Strength", body)


def _hrv_bar(body: rm.BodyRecap, prev_name: str) -> str:
    """HRV baseline band (hatched) with this month's mean in orange."""
    if body.hrv_avg is None:
        return ""
    points = [body.hrv_avg] + [v for v in (body.prev_hrv_avg, body.baseline_low,
                                           body.baseline_high) if v is not None]
    lo, hi = min(points) - 8, max(points) + 8

    def x(v: float) -> float:
        return 100.0 * (v - lo) / (hi - lo)

    band = ""
    if body.baseline_low is not None and body.baseline_high is not None:
        band = (f"<span class='hrv-band' style='left:{x(body.baseline_low):.1f}%;"
                f"width:{x(body.baseline_high) - x(body.baseline_low):.1f}%'></span>")
    prev = (f"<span class='hrv-mark prev' style='left:{x(body.prev_hrv_avg):.1f}%'></span>"
            if body.prev_hrv_avg is not None else "")
    return (f"<div class='hrv'>{band}{prev}<span class='hrv-mark' "
            f"style='left:{x(body.hrv_avg):.1f}%'></span></div>")


def _body_card(recap: rm.MonthRecap) -> str:
    """Card 4: weight trend, HRV and training load."""
    body = recap.body
    prev = _prev(recap)
    parts = []
    if body.trend_end_kg is not None and body.trend_start_kg is not None:
        change = _change(body.trend_end_kg, body.trend_start_kg, "the start", " kg", 1)
        parts.append(
            f"<div class='block'><h3>Weight</h3><div class='pair'>"
            f"<span>{body.trend_start_kg:.1f}</span><i>→</i>"
            f"<strong>{body.trend_end_kg:.1f}</strong><span>kg</span></div>"
            f"<p class='sub'>{change.replace(' on the start', '')} · "
            f"{body.weigh_ins} weigh-ins, weekly average</p></div>"
        )
    if body.hrv_avg is not None:
        base = (f" · baseline {body.baseline_low:.0f}–{body.baseline_high:.0f} (hatched)"
                if body.baseline_low is not None else "")
        was = f"{prev} {body.prev_hrv_avg:.0f} (black line)" if body.prev_hrv_avg is not None else ""
        parts.append(
            f"<div class='block'><h3>Overnight HRV</h3><div class='pair'>"
            f"<strong>{body.hrv_avg:.0f}</strong><span>ms</span></div>"
            f"{_hrv_bar(body, prev)}<p class='sub'>{was}{base}</p></div>"
        )
    parts.append(
        f"<div class='block'><h3>Training load</h3><div class='pair'>"
        f"<strong>{body.load:,.0f}</strong></div>"
        f"<p class='sub'>{prev} {body.prev_load:,.0f} · "
        f"{_change(body.load, body.prev_load, prev)}</p></div>"
    )
    return _card(recap, "body", "Body", "".join(parts))


def _closing_card(recap: rm.MonthRecap) -> str:
    """Card 5: the month in a few lines, and the race countdown."""
    # Numbered in the markup: CSS counters do not survive the image export.
    lines = "".join(
        f"<li><span class='n'>{i}</span><span>{escape(t)}</span></li>"
        for i, t in enumerate(recap.takeaways, start=1)
    ) or "<li><span class='n'>–</span><span>A quiet month.</span></li>"
    races = recap.races
    raced = "".join(
        f"<p class='raced'>Raced {escape(r.name.title())}, {r.date:%d %b}.</p>"
        for r in races.raced
    )
    countdown = ""
    if races.next_race is not None:
        countdown = (
            f"<div class='count'><strong>{races.days_to_next}</strong>"
            f"<span>days to {escape(races.next_race.name.title())}<br>"
            f"{races.next_race.date:%d %B}</span></div>"
        )
    return _card(recap, "closing", "In short",
                 f"<ol class='notes'>{lines}</ol>{raced}{countdown}")


def story_cards(recap: rm.MonthRecap) -> list[str]:
    """Render the month's cards, skipping those with nothing to show.

    Parameters
    ----------
    recap : MonthRecap
        Output of :func:`dashboard.recap_metrics.build_month_recap`.

    Returns
    -------
    list of str
        One ``<article>`` per card, cover first and the closing card last,
        each numbered ``n/total``.
    """
    cards = [_cover_card(recap)]
    if recap.running.km > 0:
        cards.append(_running_card(recap))
    if recap.strength is not None:
        cards.append(_strength_card(recap))
    body = recap.body
    if body.weigh_ins or body.hrv_avg is not None or body.load:
        cards.append(_body_card(recap))
    cards.append(_closing_card(recap))
    total = len(cards)
    return [c.replace("__PAGE__", f"{i:02d}/{total:02d}", 1) for i, c in enumerate(cards, 1)]


# --------------------------------------------------------------------------
# Year in review ("Wrapped"): one idea per card, three backgrounds in rotation
# --------------------------------------------------------------------------

_MONTH_LETTERS = "JFMAMJJASOND"

# Year cards come in three tones (``tone-ink``, ``tone-paper``, ``tone-signal``)
# that alternate so the story has a rhythm when swiped; each chart is drawn in
# the foreground colour of its card's tone.

# A muted fill that reads on both paper and ink, for the fourth group on the
# mix card and the faint bars behind the cover.
_INK_SOFT = "#5F574E"
_INK_SHADOW = "#2E2924"


@dataclass(frozen=True)
class CardFormat:
    """A frame size for the year cards and the chart sizes that follow from it.

    Parameters
    ----------
    key : str
        Short name, used in class names and exported file names.
    height_px : int
        Card height in CSS px; every card is 360 wide.
    header : bool
        Whether the card carries the ``YYYY Wrapped`` line and ``n/total``. The
        feed post leaves both off: Instagram shows its own dots, and its title
        slide names the year.
    hero_px : int
        Font size of each card's big figure.
    backdrop_px, bar_max_px : int
        Height of the cover's bar backdrop and of its tallest bar.
    grid_row_px : float
        Row pitch of the every-day grid.
    climb_px : int
        Height of the running card's cumulative-km chart.
    clock_px : int
        Width of the hour dial.
    mix_px : int
        Height of the mix column.
    """

    key: str
    height_px: int
    header: bool
    hero_px: int
    backdrop_px: int
    bar_max_px: int
    grid_row_px: float
    climb_px: int
    clock_px: int
    mix_px: int


# The 9:16 story the Recap tab shows, and the 3:4 feed post built by
# :mod:`dashboard.wrapped_post`, which is 160 px shorter at the same width.
STORY = CardFormat("story", CARD_HEIGHT_PX, True, 150, 420, 250, 21, 230, 320, 330)
POST = CardFormat("post", 480, False, 112, 300, 150, 16, 150, 268, 262)


def _day_label(day) -> str:
    """``5 Sep`` without a leading zero."""
    return f"{day.day} {day:%b}"


def _hour_label(hour: int) -> str:
    """``6 a.m.``, ``noon``, ``5 p.m.``."""
    if hour == 12:
        return "noon"
    return f"{hour % 12 or 12} {'a.m.' if hour < 12 else 'p.m.'}"


def _svg_text(x: float, y: float, text: str, size: float, fill: str, *,
              weight: int = 800, anchor: str = "middle", extra: str = "") -> str:
    """An SVG label styled by attributes, which the PNG export keeps."""
    return (f"<text x='{x:.1f}' y='{y:.1f}' font-family=\"Archivo, sans-serif\" "
            f"text-anchor='{anchor}' font-size='{size}' font-weight='{weight}' "
            f"fill='{fill}'{extra}>{escape(text)}</text>")


def wrapped_card(recap: rm.YearRecap, card_id: str, label: str, tone: str, body: str,
                 fmt: CardFormat, backdrop: str = "") -> str:
    """Wrap a year card body in its toned frame.

    Parameters
    ----------
    recap : YearRecap
        The year the card belongs to.
    card_id : str
        Short name of the card, used in its exported file name.
    label : str
        Accessible name of the card.
    tone : str
        ``ink``, ``paper`` or ``signal``.
    body : str
        The card's content.
    fmt : CardFormat
        The frame size.
    backdrop : str, optional
        Markup drawn behind the body, edge to edge.

    Returns
    -------
    str
        One ``<article>``. With a header the page number is left as
        ``__PAGE__`` for :func:`year_story_cards`.
    """
    top = ""
    if fmt.header:
        when = f"{recap.year} Wrapped" + (" · so far" if recap.in_progress else "")
        top = f"<div class='yr-top'><span>{when}</span><span>__PAGE__</span></div>"
    name = card_id if fmt is STORY else f"{fmt.key}-{card_id}"
    return (
        f"<article class='story-card yr fmt-{fmt.key} tone-{tone}' data-card='{card_id}' "
        f"data-file='wrapped-{recap.key}-{name}.png' aria-label='{escape(label)}'>"
        f"<div class='p-grain'></div>{backdrop}"
        f"{top}"
        f"<div class='p-body'>{body}</div></article>"
    )


def kicker(text: str) -> str:
    """The small condensed headline above a card's figure."""
    return f"<div class='yr-kick'>{escape(text)}</div>"


def hero(value: str, unit: str = "", size: int = STORY.hero_px) -> str:
    """The card's one big figure; strings longer than five characters shrink to fit."""
    fit = min(size, int(size * 5 / max(len(value), 5)))
    small = f"<small>{escape(unit)}</small>" if unit else ""
    return f"<div class='yr-hero' style='font-size:{fit}px'>{escape(value)}{small}</div>"


def _caption(text: str) -> str:
    return f"<p class='yr-cap'>{escape(text)}</p>"


@dataclass(frozen=True)
class CardPhoto:
    """A photo placed inside a year card.

    Parameters
    ----------
    src : str
        Image URL or ``data:`` URI. The feed post inlines its photos, so the
        page needs no file access.
    focus : str
        CSS ``object-position``: the part of the photo kept when it is cropped.
    credit : str
        Photographer, printed small; empty for none.
    """

    src: str
    focus: str = "50% 50%"
    credit: str = ""


def _photo_backdrop(photo: CardPhoto, tone: str) -> str:
    """The photo edge to edge behind the card, treated in the card's tone.

    Ink cards keep the photo in colour under dark fades where the text sits.
    Orange and paper cards print it in black and white through their own
    colour (``mix-blend-mode: multiply``), so it reads as part of the poster.
    """
    credit = (f"<div class='yr-credit'>Photo: {escape(photo.credit)}</div>"
              if photo.credit else "")
    return (f"<div class='yr-bg t-{tone}'><img src='{escape(photo.src)}' alt='' "
            f"style='object-position:{escape(photo.focus)}'>"
            f"<div class='yr-tint'></div><div class='yr-fade'></div>{credit}</div>")


# ---- 1. cover -------------------------------------------------------------

def _cover_backdrop(month_km: tuple[float, ...], through_month: int, height: int,
                    tallest: int, muted: str = _INK_SHADOW) -> str:
    """Run km per month as full-bleed bars behind the cover, the peak in orange."""
    width = CARD_WIDTH_PX
    base = height - 20
    peak = max(month_km + (1.0,))
    busiest = max(range(12), key=lambda i: (month_km[i], -i))
    slot = width / 12
    parts = [f"<svg class='yr-backdrop' viewBox='0 0 {width} {height}' width='{width}' "
             f"height='{height}' aria-hidden='true'>"]
    for i, km in enumerate(month_km):
        is_peak = i == busiest and km > 0
        colour = SIGNAL if is_peak else muted
        if i < through_month and km > 0:
            h = tallest * km / peak
            parts.append(f"<rect x='{i * slot + 1.5:.1f}' y='{base - h:.1f}' "
                         f"width='{slot - 3:.1f}' height='{h:.1f}' fill='{colour}'/>")
            if is_peak:
                parts.append(_svg_text(i * slot + slot / 2, base - h - 6, f"{km:.0f}", 11, SIGNAL))
        parts.append(_svg_text(i * slot + slot / 2, height - 6, _MONTH_LETTERS[i], 9,
                               SIGNAL if is_peak else "#8A8279"))
    parts.append("</svg>")
    return "".join(parts)


def _year_cover(recap: rm.YearRecap, fmt: CardFormat, photo: CardPhoto | None = None) -> str:
    """The year's run km over its months, and three totals.

    With a photo, the photo fills the card, the figures sit low on it and the
    monthly bars shrink to a strip along the bottom edge.
    """
    if recap.run_km > 0:
        figure, unit = f"{recap.run_km:,.0f}", "kilometres run"
    else:
        figure, unit = f"{recap.hours:,.0f}", "hours trained"
    trio = "".join(
        f"<div><b>{value}</b><span>{escape(label)}</span></div>"
        for value, label in ((f"{recap.active_days}", "days trained"),
                             (f"{recap.hours:,.0f}", "hours"),
                             (f"{recap.sessions}", "sessions"))
    )
    body = (f"<div class='yr-year'>{recap.year}</div>{hero(figure, size=fmt.hero_px)}"
            f"<div class='yr-unit'>{unit}</div><div class='yr-trio'>{trio}</div>")
    if photo is None:
        backdrop = _cover_backdrop(recap.month_km, recap.through.month,
                                   fmt.backdrop_px, fmt.bar_max_px)
        return wrapped_card(recap, "cover", f"{recap.year} Wrapped", "ink", body, fmt,
                            backdrop=backdrop)
    strip = 84
    backdrop = (_photo_backdrop(photo, "ink")
                + _cover_backdrop(recap.month_km, recap.through.month, strip, 52,
                                  muted="rgba(236,230,218,.3)"))
    body = f"<div class='yr-low' style='padding-bottom:{strip + 6}px'>{body}</div>"
    return wrapped_card(recap, "cover", f"{recap.year} Wrapped", "ink has-photo", body, fmt,
                        backdrop=backdrop)


# ---- 2. every day ---------------------------------------------------------

def _day_class(mark: rm.DayMark) -> str:
    """One kind per day for the year grid: a run first, then Hyrox, then gym."""
    for kind in (rm.KIND_RUN, rm.KIND_HYROX, rm.KIND_GYM, rm.KIND_OTHER):
        if kind in mark.kinds:
            return kind
    return "rest"


def _year_grid_svg(recap: rm.YearRecap, row_h: float) -> str:
    """Every day of the year, one row per month, the longest streak underlined."""
    cell, gap, label_w = 8.2, 1.6, 14
    streak_days: set[date] = set()
    if recap.streak_end is not None:
        streak_days = {recap.streak_end - timedelta(days=n) for n in range(recap.longest_streak)}
    parts = [f"<svg class='bars' viewBox='0 0 {label_w + 31 * (cell + gap):.0f} {12 * row_h:.0f}' "
             f"role='img' aria-label='Every day of the year'>"]
    for m in range(12):
        parts.append(_svg_text(0, m * row_h + cell, _MONTH_LETTERS[m], 9, INK, anchor="start"))
    for mark in recap.calendar:
        x = label_w + (mark.day.day - 1) * (cell + gap)
        y = (mark.day.month - 1) * row_h
        if mark.day in streak_days:
            parts.append(f"<rect x='{x:.1f}' y='{y + cell + 2:.1f}' width='{cell + gap:.1f}' "
                         f"height='2.4' fill='{SIGNAL}'/>")
        kind = "future" if mark.day > recap.through else _day_class(mark)
        if kind in ("future", "rest"):
            opacity = ".2" if kind == "future" else ".45"
            parts.append(f"<rect x='{x + 2.6:.1f}' y='{y + 2.6:.1f}' width='3' height='3' "
                         f"fill='{INK}' opacity='{opacity}'/>")
        elif kind == rm.KIND_RUN:
            parts.append(f"<rect x='{x:.1f}' y='{y:.1f}' width='{cell}' height='{cell}' fill='{INK}'/>")
        elif kind == rm.KIND_HYROX:
            parts.append(f"<rect x='{x:.1f}' y='{y:.1f}' width='{cell}' height='{cell}' "
                         f"fill='{SIGNAL}'/>")
        else:
            parts.append(f"<rect x='{x + .7:.1f}' y='{y + .7:.1f}' width='{cell - 1.4:.1f}' "
                         f"height='{cell - 1.4:.1f}' fill='none' stroke='{INK}' stroke-width='1.4'/>")
    parts.append("</svg>")
    return "".join(parts)


def _year_days(recap: rm.YearRecap, fmt: CardFormat, photo: CardPhoto | None = None) -> str:
    """Every day of the year, and the longest streak on it. The grid fills the
    card, so it takes no photo."""
    if photo is not None:
        raise ValueError("the days card has no room for a photo")
    streak = ""
    if recap.streak_end is not None:
        streak = f"Longest streak: {recap.longest_streak} days, to {_day_label(recap.streak_end)}"
    legend = (
        "<span><i class='sw sw-run'></i>Run</span>"
        "<span><i class='sw sw-hyrox'></i>Hyrox</span>"
        "<span><i class='sw sw-other'></i>Gym or other</span>"
        "<span><i class='sw sw-streak'></i>Streak</span>"
    )
    body = (
        kicker("Days trained")
        + hero(f"{recap.active_days}", f"/{recap.days_elapsed}", size=fmt.hero_px)
        + (_caption(streak) if streak else "")
        + f"<div class='yr-fill'>{_year_grid_svg(recap, fmt.grid_row_px)}"
        f"<div class='legend'>{legend}</div></div>"
    )
    return wrapped_card(recap, "days", "Days trained", "paper", body, fmt)


# ---- 3. running -----------------------------------------------------------

def _climb_svg(month_km: tuple[float, ...], through_month: int, fg: str, height: int) -> str:
    """Cumulative run km as a solid stepped mass, the total at its summit."""
    width, bottom = 320, 16
    total = sum(month_km) or 1.0
    slot = width / 12
    points = [f"0,{height - bottom}"]
    running = 0.0
    for i in range(through_month):
        running += month_km[i]
        y = height - bottom - (height - bottom - 22) * running / total
        points += [f"{slot * i:.1f},{y:.1f}", f"{slot * (i + 1):.1f},{y:.1f}"]
    points.append(f"{slot * through_month:.1f},{height - bottom}")
    labels = "".join(_svg_text(slot * i + 4, height - 3, _MONTH_LETTERS[i], 9, fg, anchor="start")
                     for i in range(0, 12, 3))
    summit = _svg_text(min(slot * through_month, width) - 2, 13, f"{sum(month_km):,.0f} km",
                       14, SIGNAL, weight=900, anchor="end")
    return (f"<svg class='bars' viewBox='0 0 {width} {height}' role='img' "
            f"aria-label='Run km added up through the year'>"
            f"<polygon points='{' '.join(points)}' fill='{fg}'/>{summit}{labels}</svg>")


def _year_running(recap: rm.YearRecap, fmt: CardFormat, photo: CardPhoto | None = None) -> str:
    """The runs, the km piling up, and where they were run.

    With a photo, the photo fills the card and the climb rises over its lower
    part.
    """
    if not recap.runs:
        return ""
    total = recap.outdoor_km + recap.treadmill_km or 1.0
    split = (
        "<div class='yr-split'>"
        f"<span class='out' style='width:{100 * recap.outdoor_km / total:.1f}%'></span>"
        f"<span class='mill' style='width:{100 * recap.treadmill_km / total:.1f}%'></span></div>"
        "<div class='yr-split-lab'>"
        f"<span>{recap.outdoor_km:,.0f} km outdoors</span>"
        f"<span>{recap.treadmill_km:,.0f} km treadmill</span></div>"
    )
    climb_px = fmt.climb_px if photo is None else fmt.climb_px - 30
    body = (kicker("Running") + hero(f"{recap.runs}", "runs", size=fmt.hero_px)
            + "<div class='yr-fill'>"
            f"{_climb_svg(recap.month_km, recap.through.month, PAPER, climb_px)}{split}</div>")
    if photo is None:
        return wrapped_card(recap, "running", "Running", "ink", body, fmt)
    return wrapped_card(recap, "running", "Running", "ink has-photo", body, fmt,
                        backdrop=_photo_backdrop(photo, "ink"))


# ---- 4. top hour ----------------------------------------------------------


def _clock_svg(start_hours: tuple[int, ...]) -> str:
    """Sessions by starting hour on a 24-hour dial, midnight at the top.

    Drawn for the orange card: ink spokes, the top hour in paper.
    """
    size, centre, inner, outer = 320, 160, 70, 158
    peak = max(start_hours + (1,))
    top_hour = max(range(24), key=lambda h: (start_hours[h], -h))
    parts = [f"<svg class='bars' viewBox='0 0 {size} {size}' role='img' "
             f"aria-label='Sessions by starting hour'>"]
    for hour in range(24):
        angle = math.radians(hour / 24 * 360 - 90)
        tick = 7 if hour % 6 == 0 else 3
        parts.append(
            f"<line x1='{centre + (inner - 6) * math.cos(angle):.1f}' "
            f"y1='{centre + (inner - 6) * math.sin(angle):.1f}' "
            f"x2='{centre + (inner - 6 - tick) * math.cos(angle):.1f}' "
            f"y2='{centre + (inner - 6 - tick) * math.sin(angle):.1f}' "
            f"stroke='{INK}' stroke-width='1.5' opacity='.5'/>")
    for hour, n in enumerate(start_hours):
        if n == 0:
            continue
        angle = math.radians((hour + .5) / 24 * 360 - 90)
        length = (outer - inner) * n / peak
        x1, y1 = centre + inner * math.cos(angle), centre + inner * math.sin(angle)
        x2 = centre + (inner + max(length, 2)) * math.cos(angle)
        y2 = centre + (inner + max(length, 2)) * math.sin(angle)
        colour = PAPER if hour == top_hour else INK
        parts.append(f"<line x1='{x1:.1f}' y1='{y1:.1f}' x2='{x2:.1f}' y2='{y2:.1f}' "
                     f"stroke='{colour}' stroke-width='14'/>")
    for hour, text in ((0, "12am"), (6, "6am"), (12, "noon"), (18, "6pm")):
        angle = math.radians(hour / 24 * 360 - 90)
        parts.append(_svg_text(centre + 44 * math.cos(angle), centre + 44 * math.sin(angle) + 3,
                               text, 9, INK, weight=700, extra=" opacity='.7'"))
    parts.append("</svg>")
    return "".join(parts)


def _year_hours(recap: rm.YearRecap, fmt: CardFormat, photo: CardPhoto | None = None) -> str:
    """When the sessions started. With a photo, the photo is printed through
    the orange, and the dial and caption move to a solid strip along the bottom,
    out of its way."""
    if not sum(recap.start_hours):
        return ""
    top = max(range(24), key=lambda h: (recap.start_hours[h], -h))
    head = (
        kicker("Early riser" if top < rm.EARLY_HOUR else "Your hour")
        + hero(f"{top % 12 or 12}", "a.m." if top < 12 else "p.m.", size=fmt.hero_px)
    )
    # A no-break space keeps "8 a.m." on one line when the caption wraps.
    caption = _caption(f"{100 * recap.early_share:.0f}% of sessions started before "
                       f"{_hour_label(rm.EARLY_HOUR).replace(' ', chr(160))}")
    if photo is None:
        body = (head + caption + f"<div class='yr-centre' style='width:{fmt.clock_px}px'>"
                f"{_clock_svg(recap.start_hours)}</div>")
        return wrapped_card(recap, "hours", "Top hour", "signal", body, fmt)
    body = (head + f"<div class='yr-foot'><div class='yr-corner'>{_clock_svg(recap.start_hours)}"
            f"</div>{caption}</div>")
    return wrapped_card(recap, "hours", "Top hour", "signal has-photo", body, fmt,
                        backdrop=_photo_backdrop(photo, "signal"))


# ---- 5. the mix -----------------------------------------------------------

# Fill, text colour and border of each block, in rank order. "Everything else"
# always takes the dashed outline.
_MIX_STYLES = (
    (INK, PAPER, INK),
    (SIGNAL, INK, SIGNAL),
    (PAPER, INK, INK),
    (_INK_SOFT, PAPER, _INK_SOFT),
    (PAPER, INK, INK),
)
# A group gets its own block when it would be at least this tall in the story
# format, so the story and the post list the same groups.
_MIX_MIN_BLOCK_PX = 30


def _year_mix(recap: rm.YearRecap, fmt: CardFormat, photo: CardPhoto | None = None) -> str:
    """Hours by activity as one column, each block sized by its share. With a
    photo, the photo is printed through the paper and the column narrows to
    leave it room."""
    if not recap.group_hours:
        return ""
    total = sum(h for _, h in recap.group_hours) or 1.0
    shown = [(name, h) for name, h in recap.group_hours[:rm.YEAR_TOP_GROUPS]
             if STORY.mix_px * h / total >= _MIX_MIN_BLOCK_PX]
    rest = total - sum(h for _, h in shown)
    blocks = []
    for i, (name, hours) in enumerate(shown):
        fill, text, border = _MIX_STYLES[i]
        blocks.append((name, hours, f"background:{fill};color:{text};border:1.5px solid {border}"))
    if rest >= 1:
        blocks.append(("Everything else", rest, f"background:{PAPER};color:{INK};"
                                                f"border:1.5px dashed {INK}"))
    html = "".join(
        f"<div class='yr-block' style='flex:{hours:.1f} 1 0;{style}'>"
        f"<span>{escape(name)}</span><strong>{hours:.0f}<small>h</small></strong></div>"
        for name, hours, style in blocks
    )
    body = (kicker("The mix") + hero(f"{recap.hours:,.0f}", "hours", size=fmt.hero_px)
            + f"<div class='yr-fill yr-mix' style='height:{fmt.mix_px}px'>{html}</div>")
    if photo is None:
        return wrapped_card(recap, "mix", "The mix", "paper", body, fmt)
    return wrapped_card(recap, "mix", "The mix", "paper has-photo", body, fmt,
                        backdrop=_photo_backdrop(photo, "paper"))


# The cards in story order, by id. Each returns "" when it has nothing to show.
YEAR_CARDS = {
    "cover": _year_cover,
    "days": _year_days,
    "running": _year_running,
    "hours": _year_hours,
    "mix": _year_mix,
}


def year_title_card(recap: rm.YearRecap, fmt: CardFormat = STORY,
                    photo: CardPhoto | None = None) -> str:
    """The opening slide: the year and the word "Wrapped", over a photo if given.

    The Recap tab's story opens on its cover card instead; the feed post, whose
    cards carry no header, starts here so the year is named once.

    Parameters
    ----------
    recap : YearRecap
        The year.
    fmt : CardFormat, optional
        The frame size.
    photo : CardPhoto, optional
        The photo to fill the slide.

    Returns
    -------
    str
        One ``<article>``.
    """
    body = (f"<div class='yr-low'><div class='yr-title-year'>{recap.year}</div>"
            f"<div class='yr-title-word'>Wrapped</div></div>")
    if photo is None:
        return wrapped_card(recap, "title", recap.title, "ink", body, fmt)
    return wrapped_card(recap, "title", recap.title, "ink has-photo", body, fmt,
                        backdrop=_photo_backdrop(photo, "ink"))


# Cards that can hold a photo: the days grid fills its card.
PHOTO_CARDS = frozenset({"cover", "running", "hours", "mix"})


def year_card(recap: rm.YearRecap, card_id: str, fmt: CardFormat = STORY,
              photo: CardPhoto | None = None) -> str:
    """Render one year card by id.

    Parameters
    ----------
    recap : YearRecap
        Output of :func:`dashboard.recap_metrics.build_year_recap`.
    card_id : str
        A key of :data:`YEAR_CARDS`.
    fmt : CardFormat, optional
        The frame size, the 9:16 story by default.
    photo : CardPhoto, optional
        A photo to place inside the card. Every card but ``days`` takes one.

    Returns
    -------
    str
        One ``<article>``, or an empty string when the card has nothing to show.

    Raises
    ------
    KeyError
        For an unknown ``card_id``.
    ValueError
        For a photo on the ``days`` card.
    """
    return YEAR_CARDS[card_id](recap, fmt, photo)


def year_story_cards(recap: rm.YearRecap) -> list[str]:
    """Render the year's Wrapped story, skipping cards with nothing to show.

    Parameters
    ----------
    recap : YearRecap
        Output of :func:`dashboard.recap_metrics.build_year_recap`.

    Returns
    -------
    list of str
        One ``<article>`` per card, cover first, each numbered ``n/total``.
    """
    cards = [c for c in (year_card(recap, card_id) for card_id in YEAR_CARDS) if c]
    total = len(cards)
    return [c.replace("__PAGE__", f"{i:02d}/{total:02d}", 1) for i, c in enumerate(cards, 1)]


def _story_html(recap: rm.MonthRecap | rm.YearRecap, active: bool) -> str:
    """One story: progress segments, the scaled stage and tap zones."""
    if isinstance(recap, rm.YearRecap):
        cards = year_story_cards(recap)
    else:
        cards = story_cards(recap)
    segments = "".join("<span class='seg'><i></i></span>" for _ in cards)
    return (
        f"<section class='story{' active' if active else ''}' data-recap-month='{recap.key}' "
        f"aria-label='{escape(recap.title)} recap'>"
        f"<div class='story-progress'>{segments}</div>"
        f"<div class='story-frame'><div class='story-stage'>{''.join(cards)}</div>"
        f"<button class='story-tap prev' aria-label='Previous card'></button>"
        f"<button class='story-tap next' aria-label='Next card'></button></div></section>"
    )


_NOTES = (
    "Changes compare with the previous month. A month still in progress is "
    "compared with the same number of days of the month before.",
    "Running km counts outdoor and treadmill runs. Runs with an impossible pace "
    "(a bad GPS distance) are left out.",
    "Intensity puts each whole run in one zone by its average heart rate. That "
    "is a rough proxy, not time in zone.",
    "Easy pace is the median of outdoor easy runs only; belt pace is set by the "
    "machine.",
    "The orange line on the weekly bars is the run km the plan set for the same "
    "days.",
    "On the calendar, a run day that also had gym or Hyrox carries a band at the "
    "bottom of its square.",
    "Lifts are named only where Garmin identified the movement with certainty. "
    "A PR is heavier than any earlier month; a first entry is not a PR.",
    "Weight is a 7-day trailing mean entering and leaving the month, because "
    "daily readings swing with water.",
    "The closing lines come from fixed rules over the other cards.",
    "The year's Wrapped counts 1 January to the build date. Its calendar colours "
    "each day by one session: a run first, then Hyrox, then gym or other.",
)


def _chip_label(recap: rm.MonthRecap | rm.YearRecap) -> str:
    """Picker text: ``Nov 2026`` for a month, ``2026 Wrapped`` for a year."""
    label = recap.title if isinstance(recap, rm.YearRecap) else f"{recap.month:%b %Y}"
    return label + (" · so far" if recap.in_progress else "")


def recap_section_html(
    recaps: list[rm.MonthRecap],
    selected_key: str,
    years: list[rm.YearRecap] | None = None,
) -> str:
    """Render the Recap tab.

    Parameters
    ----------
    recaps : list of MonthRecap
        Every month to offer, newest first.
    selected_key : str
        ``YYYY-MM`` of the month, or ``YYYY`` of the year, shown on load.
    years : list of YearRecap, optional
        Years to offer as Wrapped stories, newest first. Their chips come
        before the months'.

    Returns
    -------
    str
        The tab's HTML fragment, or an empty string with no months.
    """
    if not recaps:
        return ""
    entries: list[rm.MonthRecap | rm.YearRecap] = [*(years or []), *recaps]
    chips = "".join(
        f"<button class='recap-chip{' active' if r.key == selected_key else ''}"
        f"{' year' if isinstance(r, rm.YearRecap) else ''}' "
        f"data-recap='{r.key}' aria-pressed='{'true' if r.key == selected_key else 'false'}'>"
        f"{_chip_label(r)}</button>"
        for r in entries
    )
    stories = "".join(_story_html(r, r.key == selected_key) for r in entries)
    notes = "".join(f"<li>{escape(n)}</li>" for n in _NOTES)
    return (
        "<h2>Recap</h2>"
        "<p class='note recap-intro'>Tap the right side for the next card and the left for "
        "the previous one; hold to pause. <strong>Share</strong> sends the card on screen "
        "as a 1080 × 1920 image, or downloads it where your browser cannot share.</p>"
        f"<div class='recap-chips' role='group' aria-label='Month'>{chips}</div>"
        "<div class='recap-viewer'>"
        "<button class='recap-close' aria-label='Close full screen'>×</button>"
        f"{stories}"
        "<div class='recap-actions'>"
        "<button class='recap-btn' data-act='prev' aria-label='Previous card'>‹</button>"
        "<button class='recap-btn' data-act='play' aria-label='Pause'>Pause</button>"
        "<button class='recap-btn' data-act='next' aria-label='Next card'>›</button>"
        "<button class='recap-btn primary' data-act='share'>Share card</button>"
        "<button class='recap-btn' data-act='save-all'>Save all</button>"
        "<button class='recap-btn' data-act='full'>Full screen</button>"
        "</div><div class='recap-toast' role='status' aria-live='polite'></div></div>"
        f"<details class='recap-notes'><summary>How these numbers are made</summary>"
        f"<ul>{notes}</ul></details>"
    )


RECAP_CSS = """
/* ---------- recap: viewer chrome (follows the page theme) ---------- */
.recap-intro { margin: 0 0 12px; }
.recap-chips { display: flex; gap: 8px; overflow-x: auto; padding-bottom: 6px;
  margin-bottom: 14px; scrollbar-width: none; }
.recap-chips::-webkit-scrollbar { display: none; }
.recap-chip { flex: none; border: 1px solid var(--border); background: var(--surface);
  color: var(--muted); border-radius: 999px; padding: 6px 13px; font: inherit;
  font-size: 13px; cursor: pointer; }
.recap-chip.active { background: var(--accent); color: var(--accent-contrast);
  border-color: var(--accent); }
.recap-viewer { display: flex; flex-direction: column; align-items: center; gap: 12px;
  position: relative; }
.story { display: none; flex-direction: column; align-items: center; gap: 8px; }
.story.active { display: flex; }
.story-progress { display: flex; gap: 4px; width: var(--story-w, 360px); }
.story-progress .seg { flex: 1; height: 3px; border-radius: 2px;
  background: color-mix(in srgb, var(--text) 18%, transparent); overflow: hidden; }
.story-progress .seg i { display: block; height: 100%; width: 0; background: var(--text); }
.story-progress .seg.seen i { width: 100%; }
.story-frame { position: relative; width: var(--story-w, 360px);
  height: var(--story-h, 640px); overflow: hidden;
  box-shadow: 0 18px 50px -24px rgba(0,0,0,.5); touch-action: manipulation;
  user-select: none; -webkit-user-select: none; }
.story-stage { position: absolute; top: 0; left: 0; width: 360px; height: 640px;
  transform-origin: top left; transform: scale(var(--story-s, 1)); }
.story-tap { position: absolute; top: 0; bottom: 0; border: 0; background: transparent;
  padding: 0; cursor: pointer; -webkit-tap-highlight-color: transparent; }
.story-tap.prev { left: 0; width: 33%; }
.story-tap.next { right: 0; width: 67%; }
.story-tap:focus-visible { outline: 2px solid var(--ring); outline-offset: -4px; }
.recap-actions { display: flex; flex-wrap: wrap; justify-content: center; gap: 8px; }
.recap-btn { border: 1px solid var(--border); background: var(--surface); color: var(--text);
  border-radius: 10px; padding: 8px 13px; font: inherit; font-size: 14px; cursor: pointer;
  min-width: 42px; }
.recap-btn:hover { border-color: var(--border-strong); }
.recap-btn.primary { background: var(--accent); color: var(--accent-contrast);
  border-color: var(--accent); }
.recap-btn[disabled] { opacity: .55; cursor: progress; }
.recap-toast { min-height: 20px; font-size: 13px; color: var(--muted); text-align: center; }
.recap-notes { max-width: 560px; margin: 18px auto 0; color: var(--muted); font-size: 14px; }
.recap-notes summary { cursor: pointer; color: var(--text); }
.recap-notes ul { margin: 8px 0 0; padding-left: 18px; }
.recap-notes li { margin: 4px 0; }
.recap-close { display: none; }
.recap-viewer.immersive { position: fixed; inset: 0; z-index: 1000; background: #000;
  justify-content: center; padding: 10px 0; gap: 10px; }
.recap-viewer.immersive .story-progress .seg { background: rgba(255,255,255,.25); }
.recap-viewer.immersive .story-progress .seg i { background: #fff; }
.recap-viewer.immersive .recap-btn { background: rgba(255,255,255,.1); color: #fff;
  border-color: rgba(255,255,255,.18); }
.recap-viewer.immersive .recap-btn.primary { background: #fff; color: #000; }
.recap-viewer.immersive .recap-toast { color: rgba(255,255,255,.7); }
.recap-viewer.immersive .recap-close { display: block; position: absolute; top: 8px;
  right: 12px; z-index: 2; background: transparent; border: 0; color: #fff;
  font-size: 30px; line-height: 1; cursor: pointer; padding: 4px 8px; }
.recap-viewer.immersive [data-act='full'] { display: none; }
body.recap-locked { overflow: hidden; }

/* ---------- recap: the poster cards (fixed palette, exported as-is) ---------- */
.story-card { position: absolute; inset: 0; width: 360px; height: 640px; overflow: hidden;
  display: flex; flex-direction: column; padding: 18px 20px 16px; color: __INK__;
  background: __PAPER__; font-family: 'Archivo', 'Arial Narrow', sans-serif;
  font-size: 12px; line-height: 1.3; opacity: 0; pointer-events: none;
  transition: opacity .18s ease; }
.story-card.on { opacity: 1; }
.p-grain { position: absolute; inset: 0; background-image: __GRAIN__; opacity: .06;
  pointer-events: none; }
.p-top, .p-title, .p-body { position: relative; }
.p-top { display: flex; justify-content: space-between; font-size: 11px; font-weight: 600;
  border-bottom: 2px solid __INK__; padding-bottom: 6px; white-space: nowrap; }
.p-title { margin: 12px 0 0; font-family: inherit; font-stretch: 62%; font-weight: 900;
  font-size: 66px; line-height: .86; letter-spacing: -.01em; word-spacing: .12em;
  text-transform: uppercase; color: __INK__; white-space: nowrap; }
.p-body { flex: 1; display: flex; flex-direction: column; min-height: 0; }
.big { display: flex; align-items: flex-end; gap: 8px; margin-top: 6px; }
.big strong { font-stretch: 62%; font-weight: 900; font-size: 128px; line-height: .8;
  letter-spacing: -.03em; color: __SIGNAL__; }
.big span { font-weight: 800; font-size: 17px; line-height: 1.05; padding-bottom: 5px; }
.sub { margin: 8px 0 0; font-size: 12.5px; font-weight: 500; }
.p-row { display: grid; border-top: 1px solid __INK__; border-bottom: 1px solid __INK__;
  margin-top: 12px; }
.p-row.cols-3 { grid-template-columns: repeat(3, 1fr); }
.p-row div { padding: 6px 0 5px; font-size: 11px; font-weight: 500; }
.p-row div + div { border-left: 1px solid __INK__; padding-left: 9px; }
.p-row strong { display: block; font-stretch: 75%; font-weight: 800; font-size: 28px;
  line-height: 1; }
.p-body h3 { margin: 14px 0 6px; font-size: 13px; font-weight: 800; }
.p-body h3 em { font-style: normal; font-weight: 500; }
.dow, .cal { display: grid; grid-template-columns: repeat(7, 1fr); gap: 3px; }
.dow { margin-top: 12px; font-size: 9px; font-weight: 700; }
.dow span { padding-left: 3px; }
.cal { margin-top: 3px; }
.c { position: relative; aspect-ratio: 1; font-style: normal; display: block;
  box-sizing: border-box; overflow: hidden; }
.cal.rows-6 .c { aspect-ratio: 1.25; }
.c b { position: absolute; top: 2px; left: 4px; font-size: 9px; font-weight: 700; }
.c em { position: absolute; right: 4px; bottom: 0; font-style: normal; font-stretch: 62%;
  font-weight: 900; font-size: 22px; line-height: 1; }
.c s { position: absolute; left: 4px; right: 3px; bottom: 3px; text-decoration: none;
  font-size: 8px; font-weight: 800; letter-spacing: .02em; white-space: nowrap;
  overflow: hidden; }
.c.run { background: __INK__; color: __PAPER__; }
.c.run.has-band em { bottom: 11px; font-size: 19px; }
.c.hyrox { background: __SIGNAL__; color: __INK__; }
.c.gym { border: 1.5px solid __INK__; }
.c.gym .hatch { position: absolute; left: 0; right: 0; top: 14px; bottom: 10px;
  background: repeating-linear-gradient(135deg, __INK__ 0 1.6px, transparent 1.6px 5px); }
.c.gym b { top: 1px; left: 3px; }
.c.hyrox.has-band s { bottom: 13px; }
.c.other { border: 1.5px solid __INK__; }
.c.rest { color: rgba(22,19,15,.45); }
.c.future { border: 1px dashed rgba(22,19,15,.35); color: rgba(22,19,15,.45); }
.band { position: absolute; left: 0; right: 0; bottom: 0; height: 11px; display: flex;
  text-decoration: none; }
.band span { flex: 1; font-size: 7.5px; font-weight: 800; line-height: 11px;
  text-align: center; letter-spacing: .02em; }
.band .t-gym { background: __PAPER__; color: __INK__; border: 1px solid __INK__;
  box-sizing: border-box; line-height: 9px; }
.band .t-hyrox { background: __SIGNAL__; color: __INK__; }
.band .t-other { background: __PAPER__; color: __INK__; }
.legend { display: flex; flex-wrap: wrap; gap: 4px 12px; margin-top: 8px; font-size: 11px;
  font-weight: 600; }
.legend span { display: inline-flex; align-items: center; gap: 5px; }
.sw { display: inline-block; width: 10px; height: 10px; box-sizing: border-box; }
.sw-run { background: __INK__; }
.sw-gym { background: repeating-linear-gradient(135deg, __INK__ 0 1.2px, transparent 1.2px 3.5px);
  border: 1px solid __INK__; }
.sw-hyrox { background: __SIGNAL__; }
.sw-other { border: 1.5px solid __INK__; }
.bars { width: 100%; height: auto; display: block; }
.stack { display: flex; height: 16px; border: 1.5px solid __INK__; }
.stack span { display: block; height: 100%; }
.b-easy { background: __INK__; }
.b-tempo { background: __SIGNAL__; }
.b-hard { background: repeating-linear-gradient(135deg, __INK__ 0 1.6px, transparent 1.6px 4.5px); }
.legend .b-hard { border: 1px solid __INK__; }
.p-lines { margin-top: auto; }
.p-line { display: flex; justify-content: space-between; align-items: baseline;
  border-top: 1px solid __INK__; padding: 6px 0 5px; font-size: 12.5px; font-weight: 500; }
.p-line strong { font-weight: 800; font-size: 14px; }
.p-line em { font-style: normal; font-weight: 500; opacity: .6; margin-left: 4px; }
.lifts { list-style: none; margin: 0; padding: 0; }
.lifts li { display: flex; justify-content: space-between; align-items: center;
  border-top: 1px solid __INK__; padding: 7px 0; }
.lifts li:last-child { border-bottom: 1px solid __INK__; }
.lift { font-size: 14px; font-weight: 700; }
.lifts small { display: block; font-size: 11px; font-weight: 500; margin-top: 1px; }
.lifts strong { font-stretch: 70%; font-weight: 900; font-size: 30px; line-height: 1; }
.lifts strong span { font-size: 13px; font-stretch: 100%; font-weight: 700; margin: 0 2px; }
.pr { font-style: normal; font-size: 9.5px; font-weight: 900; background: __SIGNAL__;
  color: __INK__; padding: 1px 4px; margin-left: 6px; vertical-align: 2px; }
.block { border-top: 1px solid __INK__; padding-top: 2px; margin-top: 12px; }
.block h3 { margin-top: 6px; }
.pair { display: flex; align-items: baseline; gap: 8px; }
.pair strong { font-stretch: 62%; font-weight: 900; font-size: 64px; line-height: .9;
  color: __SIGNAL__; }
.pair span { font-stretch: 62%; font-weight: 800; font-size: 30px; }
.pair span:last-child { font-size: 16px; font-stretch: 100%; }
.pair i { font-style: normal; font-size: 22px; font-weight: 700; }
.hrv { position: relative; height: 12px; margin-top: 10px; border: 1.5px solid __INK__; }
.hrv-band { position: absolute; top: 0; bottom: 0;
  background: repeating-linear-gradient(135deg, __INK__ 0 1.2px, transparent 1.2px 4px); }
.hrv-mark { position: absolute; top: -6px; bottom: -6px; width: 5px; margin-left: -2.5px;
  background: __SIGNAL__; }
.hrv-mark.prev { width: 3px; margin-left: -1.5px; background: __INK__; }
.notes { list-style: none; margin: 14px 0 0; padding: 0; }
.notes li { display: grid; grid-template-columns: 30px 1fr; border-top: 1px solid __INK__;
  padding: 9px 0; font-size: 16px; font-weight: 600; line-height: 1.25; }
.notes .n { font-stretch: 62%; font-weight: 900; font-size: 26px; line-height: .9;
  color: __SIGNAL__; }
.raced { font-weight: 700; margin: 6px 0 0; }
.count { margin-top: auto; display: flex; align-items: flex-end; gap: 10px;
  border-top: 2px solid __INK__; padding-top: 8px; }
.count strong { font-stretch: 62%; font-weight: 900; font-size: 120px; line-height: .8;
  color: __SIGNAL__; letter-spacing: -.03em; }
.count span { font-size: 17px; font-weight: 800; line-height: 1.1; padding-bottom: 4px; }
/* ---------- recap: the yearly Wrapped (one idea per card, toned frames) ---------- */
.story-card.tone-ink { background: __INK__; color: __PAPER__; }
.story-card.tone-signal { background: __SIGNAL__; color: __INK__; }
.yr-top { position: relative; display: flex; justify-content: space-between; font-size: 10px;
  font-weight: 700; letter-spacing: .14em; text-transform: uppercase; white-space: nowrap; }
.yr-backdrop { position: absolute; left: 0; bottom: 0; }
.yr-kick { margin-top: 22px; font-stretch: 62%; font-weight: 900; font-size: 30px;
  line-height: .9; letter-spacing: .01em; word-spacing: .12em; text-transform: uppercase; }
.yr-hero { margin-top: 12px; font-stretch: 62%; font-weight: 900; line-height: .8;
  letter-spacing: -.03em; white-space: nowrap; }
.yr-hero small { font-size: 34px; letter-spacing: 0; margin-left: 5px; }
.yr-cap { margin: 12px 0 0; font-weight: 800; font-size: 15px; line-height: 1.2; }
.yr-unit { margin-top: 18px; font-weight: 800; font-size: 18px; line-height: 1.15; }
.yr-fill { margin-top: auto; }
.yr-centre { margin: auto 0; align-self: center; }
.yr-year { margin-top: 30px; font-stretch: 62%; font-weight: 900; font-size: 40px;
  line-height: .8; letter-spacing: -.02em; color: __SIGNAL__; }
.yr-trio { display: flex; gap: 22px; margin-top: 18px; }
.yr-trio b { display: block; font-stretch: 62%; font-weight: 900; font-size: 34px; line-height: .9; }
.yr-trio span { font-size: 11px; font-weight: 600; opacity: .7; }
.sw-streak { width: 12px; height: 3px; background: __SIGNAL__; }
.yr-split { display: flex; height: 14px; margin-top: 14px; gap: 3px; }
.yr-split .out { background: __PAPER__; }
.yr-split .mill { background: repeating-linear-gradient(135deg, __PAPER__ 0 1.6px, transparent 1.6px 4.5px);
  border: 1.5px solid __PAPER__; box-sizing: border-box; }
.yr-split-lab { display: flex; justify-content: space-between; margin-top: 6px; font-size: 11px;
  font-weight: 700; }
.yr-mix { display: flex; flex-direction: column; gap: 3px; }
.yr-block { display: flex; justify-content: space-between; align-items: center; min-height: 0;
  padding: 0 10px; box-sizing: border-box; overflow: hidden; }
.yr-block span { font-weight: 800; font-size: 13px; }
.yr-block strong { font-stretch: 62%; font-weight: 900; font-size: 24px; line-height: 1; }
.yr-block small { font-size: 12px; font-stretch: 100%; font-weight: 700; margin-left: 2px; }
.story-card.fmt-post { height: 480px; }
.yr-bg { position: absolute; inset: 0; overflow: hidden; }
.yr-bg img { display: block; width: 100%; height: 100%; object-fit: cover; }
.yr-tint, .yr-fade { position: absolute; inset: 0; }
.yr-bg.t-ink .yr-fade { background: linear-gradient(180deg, rgba(22,19,15,.72) 0%,
  rgba(22,19,15,.15) 26%, rgba(22,19,15,.1) 40%, rgba(22,19,15,.78) 68%, rgba(22,19,15,.95) 100%); }
.yr-bg.t-signal img { filter: grayscale(1) contrast(1.05) brightness(1.35); }
.yr-bg.t-signal .yr-tint { background: __SIGNAL__; mix-blend-mode: multiply; }
.yr-bg.t-signal .yr-fade { background: linear-gradient(180deg, __SIGNAL__ 0%,
  rgba(255,77,0,.85) 22%, rgba(255,77,0,0) 38%, rgba(255,77,0,0) 60%, rgba(255,77,0,.92) 74%,
  __SIGNAL__ 80%); }
.yr-bg.t-paper img { filter: grayscale(1) contrast(1.1) brightness(1.1); }
.yr-bg.t-paper .yr-tint { background: __PAPER__; mix-blend-mode: multiply; }
.yr-bg.t-paper .yr-fade { background:
  linear-gradient(90deg, __PAPER__ 0%, __PAPER__ 24%, rgba(236,230,218,0) 42%),
  linear-gradient(180deg, __PAPER__ 0%, __PAPER__ 32%, rgba(236,230,218,0) 52%); }
.has-photo .p-grain { display: none; }
.has-photo .yr-kick, .has-photo .yr-hero, .has-photo .yr-year, .has-photo .yr-unit,
.has-photo .yr-trio { position: relative; }
.tone-ink.has-photo .yr-hero, .tone-ink.has-photo .yr-kick { text-shadow: 0 1px 14px rgba(0,0,0,.45); }
.yr-low { margin-top: auto; }
.yr-title-year { position: relative; font-stretch: 62%; font-weight: 900; font-size: 150px;
  line-height: .8; letter-spacing: -.03em; color: __SIGNAL__; }
.yr-title-word { position: relative; margin-top: 6px; font-stretch: 62%; font-weight: 900;
  font-size: 84px; line-height: .85; text-transform: uppercase; }
.yr-credit { position: absolute; right: 6px; top: 46%; writing-mode: vertical-rl;
  font-size: 7.5px; font-weight: 700; letter-spacing: .08em; text-transform: uppercase;
  color: __PAPER__; opacity: .8; }
.yr-foot { margin-top: auto; display: flex; align-items: center; gap: 10px; }
.yr-corner { flex: 0 0 168px; margin: -6px 0 -10px -10px; }
.yr-foot .yr-cap { margin: 0; }
.has-photo .yr-mix { width: 58%; }
.fmt-post .yr-kick { margin-top: 16px; font-size: 26px; }
.fmt-post .yr-hero small { font-size: 28px; }
.fmt-post .yr-year { margin-top: 18px; }
.fmt-post .yr-unit, .fmt-post .yr-trio { margin-top: 12px; }
.fmt-post .yr-cap { margin-top: 10px; }
.fmt-post .yr-block strong { font-size: 20px; }
.fmt-post .yr-block span { font-size: 12px; }
""".replace("__PAPER__", PAPER).replace(
    "__INK__", INK).replace("__SIGNAL__", SIGNAL).replace("__GRAIN__", _GRAIN)


# Viewer behaviour. Kept as a plain string so the braces need no doubling;
# ``__EXPORT_RATIO__`` and ``__PAPER__`` are substituted by :func:`recap_script`.
_RECAP_SCRIPT = """
(function () {
  var viewer = document.querySelector('.recap-viewer');
  if (!viewer) { return; }
  var CARD_W = 360, CARD_H = 640, EXPORT_RATIO = __EXPORT_RATIO__, DWELL_MS = 6000;
  var reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  var state = { story: null, index: 0, elapsed: 0, playing: !reduceMotion, last: 0,
                held: false, downAt: 0 };
  var blobCache = new WeakMap();
  var toast = viewer.querySelector('.recap-toast');
  var playBtn = viewer.querySelector("[data-act='play']");

  function cards() { return state.story ? state.story.querySelectorAll('.story-card') : []; }
  function segs() { return state.story ? state.story.querySelectorAll('.story-progress .seg') : []; }
  function tabVisible() {
    var panel = document.getElementById('tab-recap');
    return panel && panel.classList.contains('active') && !document.hidden;
  }
  function say(text) { toast.textContent = text || ''; }

  function fit() {
    var immersive = viewer.classList.contains('immersive');
    var availW = immersive ? window.innerWidth - 16 : viewer.clientWidth;
    var availH = immersive ? window.innerHeight - 110 : Math.max(420, window.innerHeight - 200);
    var s = Math.min(availW / CARD_W, availH / CARD_H, immersive ? 3 : 1.25);
    s = Math.max(s, 0.5);
    viewer.style.setProperty('--story-s', s.toFixed(4));
    viewer.style.setProperty('--story-w', (CARD_W * s).toFixed(1) + 'px');
    viewer.style.setProperty('--story-h', (CARD_H * s).toFixed(1) + 'px');
  }

  function show(index) {
    var list = cards();
    if (!list.length) { return; }
    state.index = Math.max(0, Math.min(index, list.length - 1));
    state.elapsed = 0;
    list.forEach(function (c, i) { c.classList.toggle('on', i === state.index); });
    segs().forEach(function (s, i) {
      s.classList.toggle('seen', i < state.index);
      s.querySelector('i').style.width = i < state.index ? '100%' : '0';
    });
    say('');
  }

  function step(delta) {
    var list = cards();
    if (delta > 0 && state.index >= list.length - 1) { setPlaying(false); return; }
    show(state.index + delta);
  }

  function setPlaying(on) {
    state.playing = on;
    playBtn.textContent = on ? 'Pause' : 'Play';
    playBtn.setAttribute('aria-label', on ? 'Pause' : 'Play');
    if (on && state.index >= cards().length - 1 && state.elapsed >= DWELL_MS) { show(0); }
  }

  function tick() {
    var now = performance.now();
    var dt = state.last ? now - state.last : 0;
    state.last = now;
    if (state.playing && !state.held && tabVisible() && state.story) {
      state.elapsed += dt;
      var seg = segs()[state.index];
      if (seg) { seg.querySelector('i').style.width = Math.min(100, 100 * state.elapsed / DWELL_MS) + '%'; }
      if (state.elapsed >= DWELL_MS) {
        if (state.index >= cards().length - 1) { setPlaying(false); } else { show(state.index + 1); }
      }
    }
  }

  function openMonth(key) {
    viewer.querySelectorAll('.story').forEach(function (s) {
      var on = s.dataset.recapMonth === key;
      s.classList.toggle('active', on);
      if (on) { state.story = s; }
    });
    document.querySelectorAll('.recap-chip').forEach(function (c) {
      var on = c.dataset.recap === key;
      c.classList.toggle('active', on);
      c.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
    show(0);
  }

  function cardBlob(card) {
    if (blobCache.has(card)) { return Promise.resolve(blobCache.get(card)); }
    if (!window.htmlToImage) { return Promise.reject(new Error('export library not loaded')); }
    // The export paints its own background over the card's, so pass the card's
    // own colour: Wrapped cards come in ink and orange as well as paper.
    var bg = getComputedStyle(card).backgroundColor;
    if (!bg || bg === 'rgba(0, 0, 0, 0)') { bg = '__PAPER__'; }
    return document.fonts.ready.then(function () {
      return window.htmlToImage.toBlob(card, {
        width: CARD_W, height: CARD_H, pixelRatio: EXPORT_RATIO,
        backgroundColor: bg, style: { opacity: '1', transition: 'none' }
      });
    }).then(function (blob) { blobCache.set(card, blob); return blob; });
  }

  function download(blob, name) {
    var url = URL.createObjectURL(blob);
    var a = document.createElement('a');
    a.href = url; a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 4000);
  }

  function shareCurrent(btn) {
    var card = cards()[state.index];
    if (!card) { return; }
    var wasCached = blobCache.has(card);
    setPlaying(false);
    btn.disabled = true;
    say(wasCached ? '' : 'Rendering image…');
    cardBlob(card).then(function (blob) {
      var file = new File([blob], card.dataset.file, { type: 'image/png' });
      if (navigator.canShare && navigator.canShare({ files: [file] })) {
        return navigator.share({ files: [file] }).then(function () { say(''); }, function (err) {
          if (err && err.name === 'AbortError') { say(''); return; }
          // iOS drops the tap's permission while the image renders; the blob is
          // cached now, so a second tap shares instantly.
          say(wasCached ? 'Sharing failed, so the image was downloaded instead.' : 'Image ready: tap Share again.');
          if (wasCached) { download(blob, card.dataset.file); }
        });
      }
      download(blob, card.dataset.file);
      say('Saved ' + card.dataset.file);
    }).catch(function (err) {
      say('Could not render the image (' + err.message + ').');
    }).then(function () { btn.disabled = false; });
  }

  function saveAll(btn) {
    var list = Array.prototype.slice.call(cards());
    var original = state.index;
    setPlaying(false);
    btn.disabled = true;
    var chain = Promise.resolve();
    list.forEach(function (card, i) {
      chain = chain.then(function () {
        say('Rendering ' + (i + 1) + ' of ' + list.length + '…');
        return cardBlob(card).then(function (blob) { download(blob, card.dataset.file); });
      });
    });
    chain.then(function () { say('Saved ' + list.length + ' images.'); }, function (err) {
      say('Could not render the images (' + err.message + ').');
    }).then(function () { btn.disabled = false; show(original); });
  }

  function setImmersive(on) {
    viewer.classList.toggle('immersive', on);
    document.body.classList.toggle('recap-locked', on);
    fit();
  }

  viewer.querySelectorAll('.story-frame').forEach(function (frame) {
    frame.addEventListener('pointerdown', function () {
      state.held = true; state.downAt = performance.now();
    });
    ['pointerup', 'pointercancel', 'pointerleave'].forEach(function (type) {
      frame.addEventListener(type, function () { state.held = false; });
    });
  });
  viewer.querySelectorAll('.story-tap').forEach(function (tap) {
    tap.addEventListener('click', function () {
      // A long press pauses the story, Instagram-style; only a short tap navigates.
      if (performance.now() - state.downAt > 350) { return; }
      step(tap.classList.contains('next') ? 1 : -1);
    });
  });
  viewer.querySelectorAll('.recap-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      var act = btn.dataset.act;
      if (act === 'prev') { step(-1); }
      else if (act === 'next') { step(1); }
      else if (act === 'play') { setPlaying(!state.playing); }
      else if (act === 'share') { shareCurrent(btn); }
      else if (act === 'save-all') { saveAll(btn); }
      else if (act === 'full') { setImmersive(true); }
    });
  });
  viewer.querySelector('.recap-close').addEventListener('click', function () { setImmersive(false); });
  document.querySelectorAll('.recap-chip').forEach(function (chip) {
    chip.addEventListener('click', function () { openMonth(chip.dataset.recap); });
  });
  document.addEventListener('keydown', function (e) {
    if (!tabVisible()) { return; }
    if (e.key === 'ArrowRight') { step(1); }
    else if (e.key === 'ArrowLeft') { step(-1); }
    else if (e.key === 'Escape') { setImmersive(false); }
  });
  document.querySelectorAll('.tab-btn').forEach(function (btn) {
    btn.addEventListener('click', function () {
      if (btn.dataset.tab === 'recap') { fit(); show(state.index); }
    });
  });
  window.addEventListener('resize', fit);

  var initial = viewer.querySelector('.story.active');
  if (initial) { openMonth(initial.dataset.recapMonth); }
  setPlaying(state.playing);
  fit();
  // A short interval rather than animation frames: frames stall whenever the
  // page is not being painted, which would freeze the story mid-card.
  window.setInterval(tick, 50);
})();
"""


def recap_script() -> str:
    """Return the viewer's JavaScript with the export ratio substituted in.

    Returns
    -------
    str
        Script body appended to the page's inline ``<script>``.
    """
    return (_RECAP_SCRIPT.replace("__EXPORT_RATIO__", str(EXPORT_WIDTH_PX // CARD_WIDTH_PX))
            .replace("__PAPER__", PAPER))
