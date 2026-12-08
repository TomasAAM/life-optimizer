"""The yearly Wrapped as a 3:4 Instagram carousel, with the athlete's photos in it.

The Recap tab's Wrapped is a 9:16 story. A feed carousel wants one ratio for
every slide, and 3:4 (1080 x 1440) is the tallest the feed shows uncropped, so
this module re-renders the same year cards at 360 x 480 CSS px, and places a
photo inside any card the slide list gives one: across the top of the cover
and running cards, at the centre of the hour dial, and beside the mix column.

The photos are personal and the dashboard is public, so nothing here touches
the deployed page. The slide list and the photos live in a git-ignored folder
(``data/wrapped_photos/`` by default) and the page is written next to them. It
is opened locally, and its "Download all" button exports each slide through
the same html-to-image path as the dashboard's Share button.

The slide list is a JSON file::

    {
      "year": 2026,
      "slides": [
        {"card": "title", "photo": "portrait.jpg", "focus": "50% 30%"},
        {"card": "cover", "photo": "rope.jpg", "focus": "50% 25%"},
        {"card": "days"},
        {"card": "running", "photo": "race.jpg", "focus": "100% 40%", "credit": "Studio"}
      ]
    }

``card`` is :data:`TITLE` (the opening slide: the year and "Wrapped") or a key
of :data:`dashboard.recap_tab.YEAR_CARDS`. ``photo`` is optional and is refused
on a card outside :data:`dashboard.recap_tab.PHOTO_CARDS` and the title.
``focus`` is a CSS ``object-position``: the part of the photo kept in frame.

Run with ``python -m dashboard.wrapped_post``.
"""

from __future__ import annotations

import argparse
import base64
import json
import logging
from dataclasses import dataclass
from datetime import date
from html import escape
from pathlib import Path

from dotenv import load_dotenv

from dashboard import recap_metrics as rm
from dashboard import recap_tab as rt

_PROJECT_ROOT = Path(__file__).parent.parent
_DEFAULT_SPEC = _PROJECT_ROOT / "data" / "wrapped_photos" / "post.json"
_DEFAULT_OUT = _PROJECT_ROOT / "data" / "wrapped_post" / "index.html"

_MIME = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}

logger = logging.getLogger(__name__)

# The opening slide, which only the post has: the story opens on its cover card.
TITLE = "title"


@dataclass(frozen=True)
class Slide:
    """One carousel slide: a year card, with or without a photo inside it.

    Parameters
    ----------
    card : str
        :data:`TITLE` or a key of :data:`dashboard.recap_tab.YEAR_CARDS`.
    photo : str
        File name relative to the slide list's folder; empty for none.
    focus : str
        CSS ``object-position`` of the crop, e.g. ``"80% 40%"``.
    credit : str
        Photographer, printed small; empty for none.
    """

    card: str
    photo: str = ""
    focus: str = "50% 50%"
    credit: str = ""


@dataclass(frozen=True)
class PostSpec:
    """The carousel: which year, and its slides in order.

    Parameters
    ----------
    year : int
        The year to recap.
    slides : tuple of Slide
        The slides, in posting order.
    """

    year: int
    slides: tuple[Slide, ...]


def parse_spec(raw: dict) -> PostSpec:
    """Validate a slide list read from JSON.

    Parameters
    ----------
    raw : dict
        The decoded JSON (see the module docstring for its shape).

    Returns
    -------
    PostSpec
        The carousel to build.

    Raises
    ------
    ValueError
        For a missing year, an empty slide list, an unknown card, or a photo
        on a card that has no room for one.

    Examples
    --------
    >>> parse_spec({"year": 2026, "slides": [{"card": "days"},
    ...             {"card": "cover", "photo": "a.jpg"}]}).slides[1].photo
    'a.jpg'
    """
    if not isinstance(raw.get("year"), int):
        raise ValueError("the slide list needs an integer 'year'")
    slides = []
    for i, item in enumerate(raw.get("slides") or [], 1):
        card = item.get("card")
        if card != TITLE and card not in rt.YEAR_CARDS:
            raise ValueError(f"slide {i}: unknown card {card!r}; "
                             f"use one of {', '.join([TITLE, *rt.YEAR_CARDS])}")
        photo = str(item.get("photo", ""))
        if photo and card != TITLE and card not in rt.PHOTO_CARDS:
            raise ValueError(f"slide {i}: the {card} card has no room for a photo")
        slides.append(Slide(card=card, photo=photo, focus=str(item.get("focus", "50% 50%")),
                            credit=str(item.get("credit", ""))))
    if not slides:
        raise ValueError("the slide list has no slides")
    return PostSpec(year=raw["year"], slides=tuple(slides))


def _data_uri(path: Path) -> str:
    """The photo inlined, so the page and its export need no file access."""
    mime = _MIME.get(path.suffix.lower())
    if mime is None:
        raise ValueError(f"{path.name}: use a JPEG, PNG or WebP photo")
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def post_slides(recap: rm.YearRecap, spec: PostSpec, photo_dir: Path) -> list[str]:
    """Render the carousel in order, skipping cards with nothing to show.

    Parameters
    ----------
    recap : YearRecap
        The year named by ``spec``.
    spec : PostSpec
        The slide list.
    photo_dir : pathlib.Path
        Folder the photos' file names are relative to.

    Returns
    -------
    list of str
        One ``<article>`` per slide; each file name starts with its position.
    """
    rendered = []
    for slide in spec.slides:
        photo = None
        if slide.photo:
            photo = rt.CardPhoto(src=_data_uri(photo_dir / slide.photo), focus=slide.focus,
                                 credit=slide.credit)
        if slide.card == TITLE:
            rendered.append(rt.year_title_card(recap, rt.POST, photo))
        else:
            rendered.append(rt.year_card(recap, slide.card, rt.POST, photo))
    rendered = [s for s in rendered if s]
    prefix = f"data-file='wrapped-{recap.key}-post-"
    return [s.replace(prefix, f"{prefix}{i:02d}-", 1) for i, s in enumerate(rendered, 1)]


_PAGE_CSS = """
*, *::before, *::after { box-sizing: border-box; }
body { margin: 0; padding: 24px; background: #2a2622; color: #eee;
  font-family: system-ui, sans-serif; }
.bar { display: flex; gap: 12px; align-items: center; margin-bottom: 18px; }
.bar button { font: inherit; padding: 8px 14px; border-radius: 8px; border: 0;
  background: #FF4D00; color: #16130F; font-weight: 700; cursor: pointer; }
.post-grid { display: flex; flex-wrap: wrap; gap: 16px; }
.post-grid .story-card { position: relative; inset: auto; opacity: 1; pointer-events: auto;
  flex: none; }
"""

_PAGE_SCRIPT = """
document.querySelector('#save').addEventListener('click', async function () {
  var status = document.querySelector('#status');
  var cards = document.querySelectorAll('.post-grid .story-card');
  await document.fonts.ready;
  for (var i = 0; i < cards.length; i++) {
    var card = cards[i];
    status.textContent = 'Rendering ' + (i + 1) + ' of ' + cards.length + '…';
    var blob = await window.htmlToImage.toBlob(card, {
      width: __W__, height: __H__, pixelRatio: __RATIO__,
      backgroundColor: getComputedStyle(card).backgroundColor
    });
    var a = document.createElement('a');
    a.href = URL.createObjectURL(blob); a.download = card.dataset.file;
    document.body.appendChild(a); a.click(); a.remove();
  }
  status.textContent = 'Saved ' + cards.length + ' images.';
});
"""


def post_page_html(recap: rm.YearRecap, slides: list[str]) -> str:
    """The local page holding the carousel and its export button.

    Parameters
    ----------
    recap : YearRecap
        The year, for the page title.
    slides : list of str
        Output of :func:`post_slides`.

    Returns
    -------
    str
        A complete HTML document.
    """
    ratio = rt.EXPORT_WIDTH_PX // rt.CARD_WIDTH_PX
    script = (_PAGE_SCRIPT.replace("__W__", str(rt.CARD_WIDTH_PX))
              .replace("__H__", str(rt.POST.height_px)).replace("__RATIO__", str(ratio)))
    return (
        "<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'>"
        f"<title>{escape(recap.title)}: Instagram post</title>"
        "<link rel='preconnect' href='https://fonts.googleapis.com'>"
        "<link rel='preconnect' href='https://fonts.gstatic.com' crossorigin>"
        f"<link rel='stylesheet' href='{rt.RECAP_FONTS_HREF}' crossorigin>"
        f"<script src='{rt.HTML_TO_IMAGE_SRC}' defer></script>"
        f"<style>{rt.RECAP_CSS}{_PAGE_CSS}</style></head><body>"
        f"<div class='bar'><button id='save'>Download all</button>"
        f"<span id='status'>{len(slides)} slides, "
        f"{rt.EXPORT_WIDTH_PX} × {rt.POST.height_px * ratio} each</span></div>"
        f"<div class='post-grid'>{''.join(slides)}</div>"
        f"<script>{script}</script></body></html>"
    )


def load_spec(path: Path) -> PostSpec:
    """Read and validate the slide list at ``path``.

    Parameters
    ----------
    path : pathlib.Path
        The JSON slide list.

    Returns
    -------
    PostSpec
        The carousel to build.
    """
    return parse_spec(json.loads(path.read_text(encoding="utf-8")))


def main(argv: list[str] | None = None) -> None:
    """Build the carousel page from Supabase data and the local slide list."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", type=Path, default=_DEFAULT_SPEC,
                        help="the slide list (default: data/wrapped_photos/post.json)")
    parser.add_argument("--out", type=Path, default=_DEFAULT_OUT,
                        help="where to write the page (default: data/wrapped_post/index.html)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    # Imported here so the rendering above can be tested without the data stack.
    from dashboard import activity_metrics, query, strength_metrics
    from plan.config import DEFAULT_CONFIG

    load_dotenv(_PROJECT_ROOT / ".env", override=True)
    spec = load_spec(args.spec)
    supabase = query.get_supabase_client()
    activities = query.fetch_activities(supabase)
    runs = activity_metrics.prepare_runs(activities)
    sets = strength_metrics.prepare_sets(query.fetch_exercise_sets(supabase), activities)
    recap = rm.build_year_recap(spec.year, date.today(), activities, runs, sets,
                                DEFAULT_CONFIG.races)
    slides = post_slides(recap, spec, args.spec.parent)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(post_page_html(recap, slides), encoding="utf-8")
    logger.info("Wrote %d slides to %s", len(slides), args.out)


if __name__ == "__main__":
    main()
