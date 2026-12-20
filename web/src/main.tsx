import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { createClient, type SupabaseClient } from "@supabase/supabase-js";
import { Chart } from "./Chart";
import {
  Activities,
  History,
  Hyrox,
  Recovery,
  Running,
  Stats,
  Strength,
} from "./Performance";
import { Athlete } from "./Athlete";
import { Routines } from "./Routines";
import { library } from "./exercises";
import {
  date,
  label,
  monday,
  pretty,
  shift,
  sum,
  today,
  weekly,
  type Data,
  type Draft,
  type Entry,
} from "./model";
import "./style.css";

const pages = [
  "Overview",
  "Training",
  "Running",
  "HYROX",
  "Strength",
  "Recovery",
  "History",
  "Athlete",
];
const icons = [
  "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
  "M4 5h16v16H4zM8 3v4m8-4v4M4 10h16M8 14h2m4 0h2M8 17h2",
  "M3 15h5l4-10 3 14 3-8h4",
  "M4 12a8 8 0 1 0 16 0 8 8 0 0 0-16 0m4 0a4 4 0 1 0 8 0 4 4 0 0 0-8 0m4 0 9-9",
  "M3 8v8m3-11v14m12-14v14m3-11v8M6 12h12",
  "M12 21 3 12C-2 4 8 1 12 7c4-6 14-3 9 5Z",
  "M3 5v6h6M3 11a9 9 0 1 1 3 8M12 7v6l4 2",
  "M7 8a5 5 0 1 0 10 0 5 5 0 0 0-10 0M3 22a9 7 0 0 1 18 0",
];
const current = () =>
  pages.find((p) => location.hash === "#" + p) ?? "Overview";
const navigate = (name: string) => {
  location.hash = name;
};
const dayName = (day: string) =>
  date(day).toLocaleDateString("en-GB", { weekday: "short", timeZone: "UTC" });

function App({ data, db }: { data: Data; db: SupabaseClient | null }) {
  const now = today();
  const [page, setPage] = useState(current);
  const [day, setDay] = useState(now);
  const [expanded, setExpanded] = useState<string[]>([]);
  const [end, setEnd] = useState(now);
  const [weeks, setWeeks] = useState(8);
  const [entries, setEntries] = useState<Entry[]>([]);
  const [owner, setOwner] = useState(false);
  const [drafts, setDrafts] = useState<Draft[]>([]);
  const [warning, warn] = useState("");
  const [install, setInstall] = useState<Event | null>(null);
  async function reload() {
    if (!db) return;
    try {
      const log = await db
        .from("athlete_entries")
        .select("day,kind,body")
        .order("day", { ascending: false });
      if (log.error) throw log.error;
      setEntries(log.data as Entry[]);
      const auth = await db.auth.getSession();
      const allowed =
        !!auth.data.session &&
        (await db.rpc("is_training_owner")).data === true;
      setOwner(allowed);
      if (allowed) {
        const result = await db
          .from("training_drafts")
          .select("*")
          .order("week_start", { ascending: false });
        if (result.error) throw result.error;
        setDrafts(result.data as Draft[]);
      } else setDrafts([]);
      warn("");
    } catch {
      warn("Live log unavailable. Showing the last training snapshot.");
      setDrafts([]);
      setOwner(false);
    }
  }
  useEffect(() => {
    const change = () => {
      setPage(current());
      window.scrollTo(0, 0);
    };
    const prompt = (e: Event) => {
      e.preventDefault();
      setInstall(e);
    };
    window.addEventListener("hashchange", change);
    window.addEventListener("beforeinstallprompt", prompt);
    void reload();
    return () => {
      window.removeEventListener("hashchange", change);
      window.removeEventListener("beforeinstallprompt", prompt);
    };
  }, []);
  useEffect(() => {
    const active = document.querySelector<HTMLElement>("nav a[aria-current]");
    if (active && innerWidth <= 1080)
      active.parentElement?.scrollTo({ left: active.offsetLeft - 25 });
  }, [page]);
  const session = data.sessions.find((s) => s.day === day);
  const season = new Map<string, typeof data.sessions>();
  for (const item of data.sessions) {
    const start = monday(item.day);
    if (shift(start, 6) < now) continue;
    if (!season.has(start)) season.set(start, []);
    season.get(start)?.push(item);
  }
  const starts = [...season.keys()].sort();
  const allOpen = starts.every((start) => expanded.includes(start));
  const rows = data.activities.filter((a) => a.day === day);
  const latest = data.activities.at(-1)?.day;
  const adjustment = entries.find(
    (e) => e.day === day && e.kind === "adjustment",
  );
  const logged = entries.find((e) => e.day === day && e.kind === "checkout");
  const history = weekly(data, now, 8);
  const week = history.at(-1)!;
  const races = data.races
    .filter((r) => r.end >= now)
    .sort((a, b) => a.priority.localeCompare(b.priority));
  const props = { data, entries, end, weeks };
  const nav = (
    <nav>
      {pages.map((name, i) => (
        <a
          key={name}
          href={"#" + name}
          aria-current={page === name ? "page" : undefined}
        >
          <svg
            width="20"
            height="20"
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.8"
            strokeLinecap="round"
            strokeLinejoin="round"
          >
            <path d={icons[i]} />
          </svg>
          {name}
        </a>
      ))}
    </nav>
  );
  const strip = (
    <div className="weekbar">
      <button aria-label="Previous week" onClick={() => setDay(shift(day, -7))}>
        ‹
      </button>
      {Array.from({ length: 7 }, (_, i) => {
        const d = shift(monday(day), i);
        return (
          <button
            key={d}
            aria-label={label(d, true)}
            aria-pressed={d === day}
            className={
              data.activities.some((a) => a.day === d)
                ? "recorded"
                : data.sessions.some((s) => s.day === d)
                  ? "scheduled"
                  : ""
            }
            onClick={() => setDay(d)}
          >
            <span>{dayName(d)}</span>
            <b>{+d.slice(-2)}</b>
          </button>
        );
      })}
      <button aria-label="Next week" onClick={() => setDay(shift(day, 7))}>
        ›
      </button>
    </div>
  );
  const mixed = rows.find((a) => a.kind === "multi_sport");
  const workout = (
    <>
      <div className="hero">
        <svg className="track" viewBox="0 0 360 310" aria-hidden="true">
          {Array.from({ length: 11 }, (_, i) => (
            <rect
              key={i}
              x={52 + i * 11}
              y={-195 + i * 11}
              width={305 - 22 * i}
              height={587 - 22 * i}
              rx={152 - i * 11}
              transform="rotate(36 250 130)"
              fill="none"
              stroke={i === 5 ? "#ff9574" : "#b5b5ff"}
              strokeOpacity={i === 5 ? 1 : 0.55}
              strokeWidth={i === 5 ? 6 : 1.5}
            />
          ))}
        </svg>
        <div className="relative">
          <span className="tag">
            {day === now ? "Today" : label(day)} ·{" "}
            {logged
              ? "Logged"
              : adjustment?.body.outcome
                ? pretty(adjustment.body.outcome)
                : session
                  ? pretty(
                      latest && day > latest && day <= now
                        ? "planned"
                        : mixed && session.status === "unknown"
                          ? "recorded"
                          : session.status,
                    )
                  : "No plan"}
          </span>
          <h2>{session?.title || "No scheduled session"}</h2>
          <p>
            {session?.min ? session.min + " min planned" : label(day, true)}
            {mixed ? " · " + Math.round(mixed.min) + " min multisport" : rows.length
              ? " · " +
                Math.round(sum(rows.map((r) => r.min))) +
                " min recorded"
              : ""}
          </p>
          <div className="flex gap-2 flex-wrap">
            {page === "Overview" && (
              <button onClick={() => navigate("Training")}>View session</button>
            )}
            <button onClick={() => navigate("Athlete")}>
              {logged ? "Review log" : "Log workout"}
            </button>
          </div>
        </div>
      </div>
      {mixed && (
        <p className="sync">
          {day === "2026-12-20" && "Stairs at the start of each run and uneven loop lengths. "}
          Multisport distance excluded from running totals.
        </p>
      )}
      {day === now && latest && latest < day && (
        <p className="sync">
          Garmin data through {label(latest)}. Today’s activity may still be
          syncing.
        </p>
      )}
    </>
  );
  const schedule = (
    <section id="session">
      <div className="heading">
        <h2>
          {label(monday(day))} – {label(shift(monday(day), 6))}
        </h2>
        <button onClick={() => setDay(now)}>Today</button>
      </div>
      {strip}
      {workout}
      {page === "Training" && (
        <>
          <input
            className="pick"
            aria-label="Go to date"
            type="date"
            value={day}
            onChange={(e) => setDay(e.target.value || now)}
          />
          {session && (
            <Routines key={day} session={session} db={owner ? db : null}>
              <p>{session.detail}</p>
              {session.steps.map((s, i) => (
                <div key={i} className="step">
                  <b>{s.metric}</b>
                  <div>
                    {s.load && <strong>{s.load}</strong>}
                    <small>{s.target}</small>
                  </div>
                </div>
              ))}
              <p>{session.why}</p>
            </Routines>
          )}
          <h3>Recorded activity</h3>
          <Activities rows={rows} />
          {entries
            .filter((e) => e.day === day)
            .map((e) => (
              <p key={e.kind}>
                {pretty(e.kind)} · {e.body.note || e.body.outcome || "Logged"}
              </p>
            ))}
        </>
      )}
    </section>
  );
  return (
    <div className="shell">
      <aside>
        <a className="brand" href="#Overview">
          <img src="./mark.svg" width="36" height="36" alt="" />
          Split
        </a>
        {nav}
        <div className="account">
          <strong>Tomás Aguirre</strong>
          <small>{owner ? "Athlete access" : "Public view"}</small>
          {install && (
            <button
              onClick={() => {
                (install as Event & { prompt: () => void }).prompt();
                setInstall(null);
              }}
            >
              Install app
            </button>
          )}
          <a href="./classic.html">Classic dashboard ↗</a>
        </div>
      </aside>
      <main>
        <header>
          <div>
            <small>{label(now, true)}</small>
            <h1>{page}</h1>
          </div>
          {["Running", "Recovery", "History", "Strength"].includes(page) ? (
            <div className="filters">
              <input
                aria-label="Through date"
                type="date"
                value={end}
                max={now}
                onChange={(e) => setEnd(e.target.value || now)}
              />
              <select
                aria-label="Period"
                value={weeks}
                onChange={(e) => setWeeks(+e.target.value)}
              >
                {[4, 8, 12, 26, 52].map((w) => (
                  <option key={w} value={w}>
                    {w} weeks
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <button
              className="primary"
              onClick={() => {
                setDay(now);
                navigate("Athlete");
              }}
            >
              + Log today
            </button>
          )}
        </header>
        {warning && (
          <p role="alert">
            {warning} <button onClick={reload}>Retry</button>
          </p>
        )}
        {page === "Overview" && (
          <div className="overview">
            <div>
              {schedule}
              <section>
                <div className="heading">
                  <h2>Running this week</h2>
                  <a href="#Running">Explore ↗</a>
                </div>
                <Stats
                  items={[
                    ["Distance", week.km + " km"],
                    ["Longest run", week.longest + " min"],
                    ["All training", (week.minutes / 60).toFixed(1) + " h"],
                  ]}
                />
                <Chart
                  bars
                  unit="km"
                  points={history.map((w) => ({ day: w.day, value: w.km }))}
                />
                <small>
                  Eight weeks of standalone running · Last week shown is in
                  progress
                </small>
              </section>
            </div>
            <div>
              <section>
                <h2>Race calendar</h2>
                {races.map((r) => (
                  <a
                    key={r.day}
                    className="race"
                    href={r.division ? "#HYROX" : "#Running"}
                  >
                    <span>
                      {r.end !== r.day
                        ? date(r.day).getUTCDate() + "–" + label(r.end)
                        : label(r.day)}
                    </span>
                    <h3>{r.event}</h3>
                    <small>{r.division || "Half marathon"}</small>
                    <strong>
                      {Math.max(
                        0,
                        Math.round((+date(r.day) - +date(now)) / 86400000),
                      )}{" "}
                      <em>days</em>
                    </strong>
                    <p>{r.goal}</p>
                  </a>
                ))}
                {!races.length && <p>No upcoming races on file.</p>}
              </section>
              <section>
                <div className="heading">
                  <h2>Recovery</h2>
                  <a href="#Recovery">Details ↗</a>
                </div>
                {data.recovery.slice(-1).map((r) => (
                  <div key={r.date}>
                    <small>{label(r.date)} · Latest reading</small>
                    <div className="line">
                      Weekly HRV<b>{r.hrv_weekly_avg ?? "—"} ms</b>
                    </div>
                    <div className="line">
                      Resting HR<b>{r.resting_hr ?? "—"} bpm</b>
                    </div>
                    <div className="line">
                      Sleep score<b>{r.sleep_score ?? "—"}</b>
                    </div>
                  </div>
                ))}
              </section>
              <section>
                <h2>Recent activity</h2>
                {data.activities
                  .slice(-4)
                  .reverse()
                  .map((a, i) => (
                    <div className="line" key={i}>
                      <div>
                        {pretty(a.kind)}
                        <small>{label(a.day)}</small>
                      </div>
                      <b>
                        {a.km
                          ? a.km.toFixed(1) + " km"
                          : Math.round(a.min) + " min"}
                      </b>
                    </div>
                  ))}
              </section>
            </div>
          </div>
        )}
        {page === "Training" && (
          <>
            {starts.length > 0 && (
              <section className="season">
                <div className="heading">
                  <h2>Full plan</h2>
                  <button onClick={() => setExpanded(allOpen ? [] : starts)}>
                    {allOpen ? "Collapse all" : "Expand all"}
                  </button>
                </div>
                <p>{starts.length} weeks · Select a session for instructions</p>
                {starts.map((start) => {
                  const days = season.get(start)!;
                  const open = expanded.includes(start);
                  const race = data.races.find((r) => days.some((d) => d.day === r.day));
                  const key = days.find((d) => d.title.includes("Open")) ??
                    days.reduce((a, b) => a.min >= b.min ? a : b);
                  return (
                    <div key={start}>
                      <button
                        className="season-week"
                        aria-expanded={open}
                        onClick={() => setExpanded(open
                          ? expanded.filter((d) => d !== start)
                          : [...expanded, start])}
                      >
                        <span>{label(start)} – {label(shift(start, 6))}</span>
                        <span>{race?.event ?? key.title}</span>
                        <span aria-hidden>{open ? "−" : "+"}</span>
                      </button>
                      {open && days.map((item) => (
                        <button
                          key={item.day}
                          className="season-day"
                          aria-pressed={item.day === day}
                          onClick={() => {
                            setDay(item.day);
                            document.getElementById("session")?.scrollIntoView();
                          }}
                        >
                          <span>{label(item.day)}</span>
                          <span className="season-title">
                            {item.title}
                            {!!item.routines?.length && (
                              <small>{item.routines.map((id) => library[id]?.title).join(" · ")}</small>
                            )}
                          </span>
                          <span>{item.min ? item.min + " min" : "–"}</span>
                        </button>
                      ))}
                    </div>
                  );
                })}
              </section>
            )}
            {schedule}
          </>
        )}
        {page === "Running" && <Running {...props} />}
        {page === "HYROX" && <Hyrox {...props} />}
        {page === "Strength" && <Strength {...props} />}
        {page === "Recovery" && <Recovery {...props} />}
        {page === "History" && <History {...props} />}
        {page === "Athlete" && (
          <Athlete
            {...{ data, db, entries, reload, owner, drafts, day, setDay }}
          />
        )}
        <footer>
          Snapshot {data.asOf} · Garmin through {latest ?? "unknown"} · Santiago
          time
        </footer>
      </main>
    </div>
  );
}

async function boot() {
  const response = await fetch("./training.json", { cache: "no-cache" });
  if (!response.ok) throw Error("Snapshot unavailable");
  const data: Data = await response.json();
  const db = data.connection
    ? createClient(data.connection.url, data.connection.key, {
        auth: { detectSessionInUrl: false },
      })
    : null;
  createRoot(document.getElementById("root")!).render(
    <App data={data} db={db} />,
  );
  if (import.meta.env.PROD && "serviceWorker" in navigator)
    void navigator.serviceWorker.register("./sw.js");
}
boot().catch(() => {
  document.getElementById("root")!.textContent =
    "Could not load the training snapshot. Reconnect and reload this page.";
});
