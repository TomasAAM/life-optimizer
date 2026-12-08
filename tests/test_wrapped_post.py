"""Tests for the Wrapped Instagram carousel.

What would go wrong quietly: a typo in the local slide list rendering nothing,
a photo dropped from the card it was meant for, slides exporting out of order,
or the post drifting from the 3:4 frame Instagram keeps uncropped.
"""

from __future__ import annotations

import base64
import re

import pytest

from dashboard import recap_tab as rt
from dashboard import wrapped_post as wp

from tests.test_activity_metrics import _activity
from tests.test_recap_metrics import _frame
from tests.test_recap_year import _year

_JPEG = b"\xff\xd8\xff\xe0fake"


def _recap():
    return _year(_frame([_activity("2026-02-08", km=23.0),
                         _activity("2026-04-26", km=21.1)]))


def _files(slides: list[str]) -> list[str]:
    return [re.search(r"data-file='([^']+)'", s).group(1) for s in slides]


class TestSpec:
    def test_cards_parse_in_order_with_their_photos(self) -> None:
        spec = wp.parse_spec({"year": 2026, "slides": [
            {"card": "cover", "photo": "a.jpg", "focus": "80% 40%", "credit": "Studio"},
            {"card": "days"},
        ]})
        assert spec.slides == (wp.Slide("cover", "a.jpg", "80% 40%", "Studio"), wp.Slide("days"))

    @pytest.mark.parametrize("raw", [
        {"slides": [{"card": "cover"}]},
        {"year": 2026, "slides": []},
        {"year": 2026, "slides": [{"card": "podium"}]},
        {"year": 2026, "slides": [{"photo": "a.jpg"}]},
        {"year": 2026, "slides": [{"card": "days", "photo": "a.jpg"}]},
    ])
    def test_a_bad_slide_list_is_refused(self, raw) -> None:
        with pytest.raises(ValueError):
            wp.parse_spec(raw)


class TestSlides:
    def test_slides_are_numbered_in_order_and_carry_their_photo(self, tmp_path) -> None:
        (tmp_path / "rope.jpg").write_bytes(_JPEG)
        spec = wp.parse_spec({"year": 2026, "slides": [
            {"card": "title", "photo": "rope.jpg"},
            {"card": "cover", "photo": "rope.jpg", "focus": "50% 25%", "credit": "Studio"},
            {"card": "days"},
            {"card": "running"},
        ]})
        slides = wp.post_slides(_recap(), spec, tmp_path)
        assert _files(slides) == ["wrapped-2026-post-01-title.png",
                                  "wrapped-2026-post-02-cover.png",
                                  "wrapped-2026-post-03-days.png",
                                  "wrapped-2026-post-04-running.png"]
        assert ">Wrapped<" in slides[0]
        assert f"data:image/jpeg;base64,{base64.b64encode(_JPEG).decode()}" in slides[1]
        assert "object-position:50% 25%" in slides[1]
        assert "Photo: Studio" in slides[1]
        assert "<img" not in slides[2] and "<img" not in slides[3]
        assert not any("yr-top" in s for s in slides)
        assert all("fmt-post" in s for s in slides)

    def test_an_unsupported_photo_type_is_refused(self, tmp_path) -> None:
        (tmp_path / "clip.gif").write_bytes(b"GIF89a")
        spec = wp.parse_spec({"year": 2026, "slides": [{"card": "cover", "photo": "clip.gif"}]})
        with pytest.raises(ValueError):
            wp.post_slides(_recap(), spec, tmp_path)


class TestPage:
    def test_the_page_exports_three_by_four_at_triple_density(self) -> None:
        html = wp.post_page_html(_recap(), [rt.year_card(_recap(), "cover", rt.POST)])
        assert html.startswith("<!DOCTYPE html>")
        assert "width: 360, height: 480, pixelRatio: 3" in html
        assert "1080 × 1440" in html
        assert rt.HTML_TO_IMAGE_SRC in html
