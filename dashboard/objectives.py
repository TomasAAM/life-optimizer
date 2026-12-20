"""Public race targets and verified running exposure."""

from datetime import date
from html import escape

import pandas as pd

from plan.config import DEFAULT_CONFIG, HYROX_STANDARDS
from plan.review import running_history

_BUDGET = {
    "ski_erg": 240, "sled_push": 135, "sled_pull": 180,
    "burpee_broad_jump": 225, "rowing": 250, "farmers_carry": 110,
    "sandbag_lunges": 230, "wall_balls": 310,
}


def objectives_html(activities: pd.DataFrame, today: date) -> str:
    """Render race priorities without reading private check-outs.

    Parameters
    ----------
    activities, today
        Public activity summaries and current local date.

    Returns
    -------
    str
        Standalone HTML with a browser-local scenario calculator.
    """
    events = [r for r in DEFAULT_CONFIG.races if (r.end_date or r.date) >= today]
    cards = []
    for event in sorted(events, key=lambda r: (r.priority, r.date)):
        window = event.date.strftime("%d %b %Y")
        if event.end_date:
            window += f" – {event.end_date:%d %b}"
        days = max(0, (event.date - today).days)
        cards.append(
            f'<div><small>{event.priority} · {window} · {days} days</small>'
            f'<h3>{escape(event.event)} {escape(event.division)}</h3>'
            f'<p>{escape(event.goal)}</p></div>'
        )
    rows = "".join(
        f"<tr><td>{week.start}</td><td>{week.km:.1f}</td><td>{week.minutes}</td>"
        f"<td>{week.longest}</td><td>{week.simulations}</td></tr>"
        for week in running_history(activities, today)
    )
    latest = "unknown" if activities.empty else escape(str(activities.start_time_local.max())[:10])
    sync_note = (
        "No activity recorded today. Check sync before judging completion."
        if latest != today.isoformat() else "Check the last sync before changing training."
    )
    inputs = "".join(
        f'<label>{name.replace("_", " ").title()} · {escape(HYROX_STANDARDS[name])}'
        f'<input type="number" min="0" required value="{seconds}"></label>'
        for name, seconds in _BUDGET.items()
    )
    return f"""
    <section id="objectives">
      <style>
        #objectives {{margin:16px 0;padding:18px;border:1px solid #8885;border-radius:14px}}
        #objectives .race-grid {{display:grid;gap:12px;
          grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr))}}
        #objectives h3 {{margin:6px 0}}
        #objectives table {{width:100%;font-size:13px;text-align:right}}
        #objectives td:first-child,#objectives th:first-child {{text-align:left}}
        #objectives summary {{cursor:pointer;padding:10px 0;font-weight:600}}
        #objectives label {{display:flex;align-items:center;justify-content:space-between}}
        #objectives input {{width:65px;padding:6px}}
        #objectives output {{display:block;font-size:18px;margin:12px 0}}
      </style>
      <div class="race-grid">{''.join(cards)}</div>
      <small>Latest activity {latest} · Standalone runs only · Current week may be partial</small>
      <p>{sync_note}</p>
      <details><summary>Running history and uncertain distances</summary>
      <table><thead><tr><th>Week</th><th>km</th><th>min</th>
      <th>Longest min</th><th>Multisport days</th></tr></thead><tbody>{rows}</tbody></table>
      <p>Multisport distances excluded. Compare measured legs on similar surfaces and gradients.</p>
      </details>
      <details><summary>Men’s Open · sub-70 calculator</summary>
      <p>Enter seconds. Starting values are examples. Values stay in this page.</p>
      <div class="race-grid">{inputs}
        <label>Roxzone<input type="number" min="0" required value="240"></label>
        <label>Run seconds per km<input type="number" min="1" required value="280"></label>
      </div>
      <output aria-live="polite"></output></details>
      <script>
      (() => {{
        const root = document.getElementById('objectives');
        const inputs = Array.from(root.querySelectorAll('input'));
        const output = root.querySelector('output');
        const time = s => Math.floor(s/60) + ':' + String(s%60).padStart(2,'0');
        function calculate() {{
          if (inputs.some(i => !i.validity.valid)) {{
            output.textContent = 'Enter whole seconds in every field.';
            return;
          }}
          const values = inputs.map(i => Number(i.value));
          const pace = values.pop();
          const zone = values.pop();
          const stations = values.reduce((a,b) => a+b, 0);
          const total = stations + zone + 8*pace;
          const limit = Math.floor((4199-stations-zone)/8);
          output.textContent = 'Stations ' + time(stations) + ' · Finish ' + time(total)
            + (limit > 0 ? ' · Sub-70 needs ' + time(limit) + '/km or faster' : ' · Over budget');
        }}
        root.addEventListener('input', calculate);
        calculate();
      }})();
      </script>
    </section>"""
