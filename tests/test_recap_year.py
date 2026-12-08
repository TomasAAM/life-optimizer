"""Tests for the yearly Wrapped: the model and its cards.

Like the monthly recap, the year restates numbers other tabs show, so the
failures worth pinning are quiet ones: a streak cut at a month boundary, a
start hour shifted to UTC, a future session counted, a warm-up jog reported as
the race, or a guessed lift left out of the tonnes moved.
"""

from __future__ import annotations

import re
from datetime import date

import pandas as pd
import pytest

from dashboard import activity_metrics as am
from dashboard import recap_metrics as rm
from dashboard import recap_tab as rt
from dashboard import strength_metrics as sm
from plan.config import Race

from tests.test_activity_metrics import _activity
from tests.test_recap_metrics import _frame

_TODAY = date(2026, 12, 8)
_NO_SETS = pd.DataFrame(columns=["day", "settled", "reps", "weight_kg"])


def _at(row: dict, clock: str) -> dict:
    """Move an activity to a wall-clock start time on the same day."""
    return {**row, "start_time_local": f"{row['start_time_local'][:10]}T{clock}"}


def _year(activities: pd.DataFrame, sets: pd.DataFrame | None = None,
          races: tuple[Race, ...] = (), today: date = _TODAY) -> rm.YearRecap:
    return rm.build_year_recap(
        2026, today, activities, am.prepare_runs(activities),
        sets if sets is not None else _NO_SETS, races,
    )


def _sets(activities: pd.DataFrame, rows: list[dict]) -> pd.DataFrame:
    defaults = {"set_type": "ACTIVE", "duration_s": 40.0, "reps": 3,
                "category": "DEADLIFT", "exercise_name": "BARBELL_DEADLIFT",
                "probability_pct": 100.0}
    raw = pd.DataFrame([{**defaults, "set_index": i, **row} for i, row in enumerate(rows)])
    return sm.prepare_sets(raw, activities)


class TestCalendarRules:
    def test_years_are_listed_newest_first_and_future_ones_ignored(self) -> None:
        activities = _frame([_activity("2025-12-30"), _activity("2026-01-02"),
                             _activity("2027-01-03")])
        assert rm.available_years(activities, _TODAY) == [2026, 2025]

    @pytest.mark.parametrize(("today", "expected"), [
        (date(2026, 12, 1), 2026),
        (date(2027, 1, 31), 2026),
        (date(2027, 2, 1), None),
        (date(2026, 11, 30), None),
    ])
    def test_wrapped_season_is_december_and_january(self, today, expected) -> None:
        assert rm.wrapped_season_year(today) == expected

    def test_a_year_in_progress_counts_only_through_today(self) -> None:
        activities = _frame([_activity("2026-03-01"), _activity("2026-12-20")])
        recap = _year(activities)
        assert recap.in_progress
        assert recap.sessions == 1
        assert recap.days_elapsed == (_TODAY - date(2026, 1, 1)).days + 1

    def test_a_finished_year_is_not_in_progress(self) -> None:
        recap = _year(_frame([_activity("2026-03-01")]), today=date(2027, 1, 10))
        assert not recap.in_progress
        assert recap.days_elapsed == 365


class TestStreak:
    def test_a_streak_runs_across_a_month_boundary(self) -> None:
        days = ["2026-01-30", "2026-01-31", "2026-02-01", "2026-02-02", "2026-02-10"]
        recap = _year(_frame([_activity(d) for d in days]))
        assert recap.longest_streak == 4
        assert recap.streak_end == date(2026, 2, 2)

    def test_two_sessions_on_one_day_are_one_active_day(self) -> None:
        recap = _year(_frame([_activity("2026-05-05"),
                              _activity("2026-05-05", activity_type="strength_training", km=0)]))
        assert recap.active_days == 1
        assert recap.sessions == 2


class TestWhen:
    def test_start_hours_are_wall_clock_not_utc(self) -> None:
        # Santiago is UTC-3: a 07:12 start read as UTC would land at 10:12.
        recap = _year(_frame([_at(_activity("2026-03-02"), "07:12:00")]))
        assert recap.start_hours[7] == 1
        assert sum(recap.start_hours) == 1

    def test_the_earliest_start_is_by_time_of_day_not_date(self) -> None:
        rows = [_at(_activity("2026-02-01"), "06:30:00"),
                _at(_activity("2026-10-08"), "05:49:00")]
        assert _year(_frame(rows)).earliest_start == pd.Timestamp("2026-10-08 05:49:00")

    def test_early_share_counts_starts_before_eight(self) -> None:
        rows = [_at(_activity("2026-03-02"), "07:59:00"),
                _at(_activity("2026-03-03"), "08:00:00")]
        assert _year(_frame(rows)).early_share == pytest.approx(0.5)

    def test_weekdays_are_monday_first(self) -> None:
        recap = _year(_frame([_activity("2026-03-02")]))  # a Monday
        assert recap.weekday_counts[0] == 1


class TestRunningAndHours:
    def test_hyrox_class_and_simulation_share_one_group(self) -> None:
        recap = _year(_frame([
            _activity("2026-03-02", activity_type="indoor_cardio", km=0, minutes=60),
            _activity("2026-03-03", activity_type="multi_sport", km=0, minutes=60),
            _activity("2026-03-04", km=10.0, minutes=50),
        ]))
        assert recap.group_hours[0] == ("Hyrox and classes", 2.0)

    def test_an_implausible_run_is_excluded_and_counted(self) -> None:
        recap = _year(_frame([_activity("2026-04-28", km=13.7, minutes=19.5),
                              _activity("2026-04-29", km=10.0)]))
        assert recap.run_km == pytest.approx(10.0)
        assert recap.excluded_runs == 1

    def test_the_best_week_is_monday_anchored(self) -> None:
        # Sun 8 Mar closes one week; Mon 9 Mar opens the next.
        recap = _year(_frame([_activity("2026-03-08", km=20.0), _activity("2026-03-09", km=15.0),
                              _activity("2026-03-10", km=15.0)]))
        assert recap.best_week_start == date(2026, 3, 9)
        assert recap.best_week_km == pytest.approx(30.0)

    def test_month_km_has_twelve_entries(self) -> None:
        recap = _year(_frame([_activity("2026-10-05", km=12.0)]))
        assert len(recap.month_km) == 12
        assert recap.month_km[9] == pytest.approx(12.0)


class TestRaces:
    def test_a_road_race_is_the_hardest_run_of_the_day(self) -> None:
        activities = _frame([
            _activity("2026-11-08", km=1.7, avg_hr=131.0, name="Warm-up"),
            _activity("2026-11-08", km=5.02, minutes=19.25, avg_hr=182.0, name="Race"),
            _activity("2026-11-08", km=1.0, avg_hr=168.0, name="Cool-down"),
        ])
        day = _year(activities, races=(Race("5k", date(2026, 11, 8), priority="B"),)).races[0]
        assert day.km == pytest.approx(5.02)
        assert day.seconds == pytest.approx(19.25 * 60)

    def test_a_hyrox_race_is_the_longest_session_of_the_day(self) -> None:
        activities = _frame([
            _activity("2026-11-14", km=2.0, avg_hr=150.0),
            _activity("2026-11-14", activity_type="multi_sport", km=8.0, minutes=67,
                      avg_hr=None),
        ])
        day = _year(activities, races=(Race("hyrox", date(2026, 11, 14)),)).races[0]
        assert day.seconds == pytest.approx(67 * 60)
        assert day.km is None

    def test_future_races_are_counted_down_not_listed(self) -> None:
        races = (Race("hyrox", date(2027, 3, 6), event="HYROX Santiago"),
                 Race("21k", date(2026, 4, 26), priority="B"))
        recap = _year(_frame([_activity("2026-04-26", km=21.1)]), races=races)
        assert [d.race.name for d in recap.races] == ["21k"]
        assert recap.next_race.event == "HYROX Santiago"
        assert recap.days_to_next == (date(2027, 3, 6) - _TODAY).days

    def test_a_race_with_no_activity_has_no_time(self) -> None:
        day = _year(_frame([_activity("2026-03-01")]),
                    races=(Race("10k", date(2026, 8, 30)),)).races[0]
        assert day.seconds is None


class TestTonnage:
    def test_a_guessed_set_still_counts_toward_the_tonnes(self) -> None:
        activities = _frame([_activity(d, activity_type="strength_training", km=0.0)
                             for d in ("2026-07-05", "2026-08-05", "2026-09-05")])
        sets = _sets(activities, [
            {"activity_id": 1, "weight_kg": 100.0},
            {"activity_id": 2, "weight_kg": 105.0},
            {"activity_id": 3, "weight_kg": 200.0, "probability_pct": 45.0},
        ])
        assert _year(activities, sets).tonnage_kg == pytest.approx(3 * (100 + 105 + 200))


class TestCards:
    @staticmethod
    def _recap() -> rm.YearRecap:
        activities = _frame([
            _activity("2026-02-08", km=23.0),
            _at(_activity("2026-10-08", km=10.0), "05:49:00"),
            _activity("2026-10-09", activity_type="strength_training", km=0.0),
            _activity("2026-11-14", activity_type="multi_sport", km=8.0, minutes=67),
        ])
        races = (Race("hyrox", date(2026, 11, 14), event="Hybrid Monkey VI",
                      result="1st, 1:06:53"),
                 Race("hyrox", date(2027, 3, 6), event="HYROX Santiago"))
        return _year(activities, races=races)

    def test_the_story_is_five_cards_with_alternating_tones(self) -> None:
        cards = rt.year_story_cards(self._recap())
        ids = [re.search(r"data-card='([^']+)'", c).group(1) for c in cards]
        assert ids == ["cover", "days", "running", "hours", "mix"]
        tones = [re.search(r"tone-([a-z]+)", c).group(1) for c in cards]
        assert tones == ["ink", "paper", "ink", "signal", "paper"]

    def test_a_year_without_runs_skips_the_running_card(self) -> None:
        recap = _year(_frame([_activity("2026-03-01", activity_type="strength_training",
                                        km=0.0)]))
        ids = [re.search(r"data-card='([^']+)'", c).group(1) for c in rt.year_story_cards(recap)]
        assert "running" not in ids

    def test_the_post_format_has_no_header_and_is_named_apart(self) -> None:
        recap = self._recap()
        for card_id in rt.YEAR_CARDS:
            card = rt.year_card(recap, card_id, rt.POST)
            assert "fmt-post" in card
            assert "yr-top" not in card and "__PAGE__" not in card
            assert "so far" not in card
            assert f"data-file='wrapped-2026-post-{card_id}.png'" in card

    def test_the_title_card_names_the_year_over_its_photo(self) -> None:
        recap = self._recap()
        plain = rt.year_title_card(recap, rt.POST)
        assert ">2026<" in plain and ">Wrapped<" in plain and "<img" not in plain
        photo = rt.year_title_card(recap, rt.POST, rt.CardPhoto(src="data:image/jpeg;base64,AA"))
        assert photo.count("<img") == 1

    @pytest.mark.parametrize("card_id", sorted(rt.PHOTO_CARDS))
    def test_a_photo_lands_inside_its_card(self, card_id) -> None:
        photo = rt.CardPhoto(src="data:image/jpeg;base64,AAAA", focus="70% 20%", credit="Studio")
        card = rt.year_card(self._recap(), card_id, rt.POST, photo)
        assert card.count("<img") == 1
        assert "src='data:image/jpeg;base64,AAAA'" in card
        assert "object-position:70% 20%" in card
        assert "Photo: Studio" in card
        assert "<img" not in rt.year_card(self._recap(), card_id, rt.POST)

    def test_the_days_card_refuses_a_photo(self) -> None:
        with pytest.raises(ValueError):
            rt.year_card(self._recap(), "days", rt.POST, rt.CardPhoto(src="x.jpg"))

    def test_the_mix_lists_the_same_groups_in_both_formats(self) -> None:
        recap = self._recap()
        def names(card: str) -> list[str]:
            return re.findall(r"<span>([^<]+)</span><strong>", card)
        assert names(rt.year_card(recap, "mix")) == names(rt.year_card(recap, "mix", rt.POST))

    def test_every_card_is_numbered_and_namespaced_by_year(self) -> None:
        cards = rt.year_story_cards(self._recap())
        assert all("__PAGE__" not in c for c in cards)
        assert f"01/{len(cards):02d}" in cards[0]
        files = [re.search(r"data-file='([^']+)'", c).group(1) for c in cards]
        assert len(files) == len(set(files))
        assert all(f.startswith("wrapped-2026-") for f in files)

    def test_svg_text_is_styled_by_attributes_for_the_export(self) -> None:
        for card in rt.year_story_cards(self._recap()):
            assert not re.search(r"<text[^>]*class=", card)

    def test_the_year_chip_comes_first_and_opens_when_selected(self) -> None:
        year = self._recap()
        html = rt.recap_section_html([], "2026", [year])
        assert html == ""  # a year alone never renders without its months
        months = [rm.build_month_recap(
            date(2026, 11, 1), _TODAY, pd.DataFrame(), am.prepare_runs(pd.DataFrame()),
            pd.DataFrame(), pd.DataFrame(), _NO_SETS,
            pd.DataFrame(columns=["measured_at_local", "weight_kg", "trend_kg"]),
            pd.DataFrame(columns=["hrv_night", "baseline_low", "baseline_high"],
                         index=pd.DatetimeIndex([])),
            (),
        )]
        html = rt.recap_section_html(months, "2026", [year])
        chips = re.findall(r"data-recap='([^']+)'", html)
        assert chips[0] == "2026"
        assert "2026 Wrapped · so far" in html
        assert html.count("<section class='story active'") == 1
        assert "<section class='story active' data-recap-month='2026'" in html
