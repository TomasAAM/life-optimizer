import { useState } from "react";
import { Chart } from "./Chart";
import {
  clock,
  label,
  pretty,
  shift,
  sum,
  weekly,
  windowOf,
  type Data,
  type Entry,
  type Activity,
} from "./model";

type View = { data: Data; end: string; weeks: number; entries: Entry[] };
export function Stats({ items }: { items: [string, string | number][] }) {
  return (
    <div className="stats">
      {items.map(([key, value]) => (
        <div key={key}>
          <small>{key}</small>
          <strong>{value}</strong>
        </div>
      ))}
    </div>
  );
}
export function Activities({ rows }: { rows: Activity[] }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {[
              "Date",
              "Activity",
              "Distance",
              "Minutes",
              "Mean HR",
              "Pace",
              "Climb",
            ].map((k) => (
              <th key={k}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows
            .slice()
            .reverse()
            .map((a, i) => (
              <tr key={i}>
                <td>{label(a.day)}</td>
                <td>{pretty(a.kind)}</td>
                <td>{a.km ? a.km.toFixed(2) + " km" : "—"}</td>
                <td>{a.min}</td>
                <td>{a.hr == null ? "—" : Math.round(a.hr)}</td>
                <td>{a.pace ? clock(a.pace) : "—"}</td>
                <td>{a.gain == null ? "—" : Math.round(a.gain)}</td>
              </tr>
            ))}
        </tbody>
      </table>
      {!rows.length && <p>No records for this period.</p>}
    </div>
  );
}
export function Running({ data, end, weeks }: View) {
  const [surface, setSurface] = useState("all");
  const [metric, setMetric] = useState<"km" | "minutes" | "longest">("km");
  const runs = data.activities.filter(
    (a) => a.km > 0 && (surface === "all" || a.kind === surface),
  );
  const current = windowOf(runs, end, weeks * 7),
    prior = windowOf(runs, shift(end, -weeks * 7), weeks * 7);
  const km = (r: Activity[]) => sum(r.map((a) => a.km));
  const easy = current.filter(
    (a) => a.hr && a.hr >= 135 && a.hr <= 145 && a.km >= 5 && a.pace,
  );
  const quality = data.sessions.filter(s =>
    s.day <= end && s.day > shift(end, -weeks * 7) &&
    /threshold|controlled|half.marathon effort/i.test(s.title) &&
    (surface === "all" || current.some(a => a.day === s.day))
  ).reverse();
  const surfaces = ["running", "treadmill_running"].filter(k => surface === "all" || surface === k);
  return (
    <>
      <section>
        <div className="heading">
          <h2>Running volume</h2>
          <select
            aria-label="Running surface"
            value={surface}
            onChange={(e) => setSurface(e.target.value)}
          >
            <option value="all">All runs</option>
            <option value="running">Outdoor</option>
            <option value="treadmill_running">Treadmill</option>
          </select>
        </div>
        <Stats
          items={[
            [weeks + " weeks", km(current).toFixed(1) + " km"],
            ["Previous " + weeks + " weeks", km(prior).toFixed(1) + " km"],
            ["Runs at 135–145 bpm", easy.length],
            [
              "Longest run",
              Math.max(...current.map((a) => a.km), 0).toFixed(1) + " km",
            ],
          ]}
        />
        <div className="tabs">
          {(["km", "minutes", "longest"] as const).map((k, i) => (
            <button
              key={k}
              aria-pressed={metric === k}
              onClick={() => setMetric(k)}
            >
              {["Distance", "Time", "Longest run"][i]}
            </button>
          ))}
        </div>
        <Chart
          bars
          unit={metric === "km" ? "km" : "min"}
          points={weekly({ ...data, activities: runs }, end, weeks).map(
            (w) => ({ day: w.day, value: w[metric] }),
          )}
        />
        <p>
          Chart by calendar week. Totals use rolling windows. Pace analysis includes{" "}
          {easy.length} runs of at least 5 km. Weather and elevation are
          unadjusted. Multisport distances are excluded.
        </p>
      </section>
      <section>
        <h2>Pace at 135–145 bpm</h2>
        {surfaces.map(kind => {
          const sample = easy.filter(a => a.kind === kind);
          return <div key={kind}>
            <h3>{kind === "running" ? "Outdoor" : "Treadmill"} · {sample.length} runs</h3>
            {sample.length ? <>
              <p>Mean {clock(sum(sample.map(a => a.pace!)) / sample.length)}/km · lower is faster</p>
              <Chart unit="s/km" points={sample.map(a => ({ day: a.day, value: a.pace }))} />
            </> : <p>No comparable runs in this period.</p>}
          </div>;
        })}
        <small>Session averages can hide intervals. Compare terrain and conditions before interpreting changes.</small>
      </section>
      <section>
        <h2>Quality sessions</h2>
        <p>Compare threshold and controlled prescriptions with the runs recorded that day.
          Recorded pace and HR cover the whole run, including recoveries.</p>
        {!quality.length && <p>No matching prescriptions in this period.</p>}
        {quality.map(s => <details key={s.day}>
          <summary>{label(s.day)} · {s.title}</summary>
          <p>{s.detail}</p>
          <Activities rows={current.filter(a => a.day === s.day)} />
        </details>)}
      </section>
      <section>
        <h2>Run log</h2>
        <Activities rows={current} />
      </section>
    </>
  );
}
export function Recovery({ data, end, weeks }: View) {
  const rows = data.recovery.filter(
    (r) => r.date <= end && r.date > shift(end, -weeks * 7),
  );
  const latest = rows.at(-1);
  const baseline = latest ? data.recovery.filter(r =>
    r.date < latest.date && r.date >= shift(latest.date, -28) && r.resting_hr != null
  ) : [];
  const [metric, set] = useState<
    "hrv_avg_night" | "resting_hr" | "sleep_score" | "score"
  >("hrv_avg_night");
  const units = {
    hrv_avg_night: "ms",
    resting_hr: "bpm",
    sleep_score: "sleep score",
    score: "readiness",
  };
  const loadDays = weekly(data, end, weeks);
  const weights = data.weight.filter(
    (w) =>
      w.measured_at_local.slice(0, 10) <= end &&
      w.measured_at_local.slice(0, 10) > shift(end, -weeks * 7),
  );
  return (
    <>
      <section>
        <h2>Recovery {latest && "· " + label(latest.date)}</h2>
        <Stats
          items={[
            ["Night HRV", latest?.hrv_avg_night ?? "—"],
            ["Resting HR", latest?.resting_hr ?? "—"],
            ["Sleep score", latest?.sleep_score ?? "—"],
            ["Readiness", latest?.score ?? "—"],
          ]}
        />
        {latest?.resting_hr != null && baseline.length > 0 && (
          <p>Resting HR ({label(latest.date)}) · {latest.resting_hr} bpm vs{" "}
            {(sum(baseline.map(r => r.resting_hr!)) / baseline.length).toFixed(1)} bpm
            over the preceding 28 days ({baseline.length} readings).</p>
        )}
        <div className="tabs">
          {(Object.keys(units) as (keyof typeof units)[]).map((k, i) => (
            <button key={k} aria-pressed={k === metric} onClick={() => set(k)}>
              {["HRV", "Resting HR", "Sleep", "Readiness"][i]}
            </button>
          ))}
        </div>
        <Chart
          points={rows.map((r) => ({ day: r.date, value: r[metric] }))}
          unit={units[metric]}
        />
        {latest && (
          <p>
            Weekly HRV {latest.hrv_weekly_avg ?? "—"} ms. Personal baseline{" "}
            {latest.hrv_baseline_low ?? "—"}–{latest.hrv_baseline_high ?? "—"}{" "}
            ms. Latest readiness context{" "}
            {latest.context ? pretty(latest.context) : "unknown"}. Check how you
            feel before training.
          </p>
        )}
      </section>
      <section>
        <h2>Recorded training load</h2>
        <Chart bars unit="load" points={loadDays.map(({ day }) => {
          const measured = data.activities.filter(a =>
            a.day >= day && a.day < shift(day, 7) && a.day <= end && a.load != null
          );
          return { day, value: measured.length ? Math.round(sum(measured.map(a => a.load!))) : null };
        })} />
        <small>Sum of reported activity loads by calendar week. Missing readings are excluded.
          The last week runs through {label(end)}.</small>
      </section>
      <section>
        <h2>Bodyweight · {weights.at(-1)?.weight_kg ?? "—"} kg</h2>
        <p>Seven-day mean · {(() => {
          const readings = weights.filter(w => w.measured_at_local.slice(0, 10) > shift(end, -7) && w.weight_kg != null);
          return readings.length ? (sum(readings.map(w => w.weight_kg)) / readings.length).toFixed(1) +
            " kg (" + readings.length + " readings)" : "No readings";
        })()}</p>
        <Chart
          unit="kg"
          points={weights.map((w) => ({
            day: w.measured_at_local,
            value: w.weight_kg,
          }))}
        />
      </section>
    </>
  );
}
export function Strength({ data, end, weeks, entries }: View) {
  const sets = data.sets.filter(
    (s) => s.day <= end && s.day > shift(end, -weeks * 7),
  );
  const names = Array.from(new Set(sets.map((s) => s.name))).sort();
  const [chosen, set] = useState("Back Squat");
  const name = names.includes(chosen) ? chosen : names[0];
  const work = sets.filter((s) => s.name === name);
  const dates = Array.from(new Set(work.map((s) => s.day)));
  return (
    <>
      <section>
        <div className="heading">
          <h2>Recorded sets</h2>
          {names.length > 0 && (
            <select
              aria-label="Exercise"
              value={name}
              onChange={(e) => set(e.target.value)}
            >
              {names.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          )}
        </div>
        <Stats items={[
          ["Visits", dates.length], ["Sets", work.length],
          ["Reps", sum(work.map(s => s.reps))],
        ]} />
        <Chart
          unit="kg"
          points={dates.map((day) => ({
            day,
            value:
              Math.max(
                0,
                ...work.filter((s) => s.day === day).map((s) => s.kg ?? 0),
              ) || null,
          }))}
        />
        <p>
          Heaviest logged load per visit. Only fully identified Garmin sets are
          included. Equipment and technique still need review.
        </p>
        {dates
          .slice()
          .reverse()
          .map((d) => (
            <div className="line" key={d}>
              <b>{label(d)}</b>
              <span>
                {work
                  .filter((s) => s.day === d)
                  .map((s) => (s.kg ? s.kg + " kg × " : "") + s.reps)
                  .join(" / ")}
              </span>
            </div>
          ))}
      </section>
      <section>
        <h2>Technique and progression</h2>
        <p>
          Hold increases without a recent check-out. Poor form or pain calls for
          a lower demand or a different movement.
        </p>
        {entries
          .filter(
            (e) =>
              e.kind === "checkout" &&
              e.day <= end &&
              e.day > shift(end, -weeks * 7),
          )
          .flatMap((e) =>
            Object.values(e.body.items ?? {})
              .filter((i) => i.kind === "lift")
              .map((i) => (
                <div className="line" key={e.day + i.id}>
                  <span>
                    {label(e.day)} · {i.name}
                  </span>
                  <b>
                    {i.rir ?? "—"} RIR · {i.tech || "unrated"} ·{" "}
                    {i.pain || "pain unknown"}
                  </b>
                </div>
              )),
          )}
      </section>
    </>
  );
}

export function Hyrox({ data, entries }: View) {
  const [times, set] = useState(data.stations.map((s) => s.seconds));
  const [pace, setPace] = useState(280),
    [zone, setZone] = useState(240);
  const total = sum(times) + zone + pace * 8;
  const limit = Math.floor((4199 - sum(times) - zone) / 8);
  const tests = entries.filter((e) => e.kind === "benchmark");
  const measured = tests.find(
    (e) =>
      e.body.format === "Solo Open" &&
      data.stations.every((s) => Number(e.body.splits?.[s.id]) > 0),
  );
  const verified = tests.filter(
    (e) =>
      e.body.format === "Solo Open" &&
      Number(e.body.run) > 0 &&
      Number(e.body.zone) > 0 &&
      data.stations.every((s) => Number(e.body.splits?.[s.id]) > 0),
  );
  const forecasts = verified.map(
    (e) =>
      Number(e.body.run) +
      Number(e.body.zone) +
      sum(data.stations.map((s) => Number(e.body.splits![s.id]))),
  );
  const gaps = measured
    ? data.stations
        .map((s) => ({
          name: pretty(s.id),
          gap: Number(measured.body.splits![s.id]) - s.seconds,
        }))
        .filter((g) => g.gap > 0)
        .sort((a, b) => b.gap - a.gap)
    : [];
  return (
    <>
      <section>
        <h2>Santiago · Men’s Open</h2>
        <Stats
          items={[
            ["Scenario finish", clock(total)],
            ["Station time", clock(sum(times))],
            ["Sub-70 pace", limit > 0 ? clock(limit) + "/km" : "Over budget"],
            [
              "Margin",
              (total >= 4200 ? "−" : "+") + clock(Math.abs(4200 - total)),
            ],
          ]}
        />
        <p>
          Model eight measured kilometres. Inputs are seconds. Defaults are
          examples. Double and mixed-format results stay separate.
        </p>
        <div className="grid gap-4 sm:grid-cols-2 my-5">
          <label>
            Run pace · {clock(pace)}/km
            <input
              type="range"
              min="200"
              max="400"
              value={pace}
              onChange={(e) => setPace(+e.target.value)}
            />
          </label>
          <label>
            Roxzone · {clock(zone)}
            <input
              type="range"
              min="60"
              max="600"
              value={zone}
              onChange={(e) => setZone(+e.target.value)}
            />
          </label>
        </div>
        {data.stations.map((s, i) => (
          <div key={s.id} className="line">
            <div>
              <b>
                {i + 1}. {pretty(s.id)}
              </b>
              <small>{s.standard}</small>
            </div>
            <div className="flex items-center gap-3">
              <span>{clock(times[i])}</span>
              <input
                className="seconds"
                type="number"
                min="0"
                max="3600"
                aria-label={s.id}
                value={times[i]}
                onChange={(e) =>
                  set(
                    times.map((v, j) =>
                      i === j
                        ? Math.min(3600, Math.max(0, +e.target.value))
                        : v,
                    ),
                  )
                }
              />
            </div>
          </div>
        ))}
        <div className="flex gap-2 flex-wrap mt-5">
          <button
            onClick={() => {
              set(data.stations.map((s) => s.seconds));
              setPace(280);
              setZone(240);
            }}
          >
            Reset scenario
          </button>
          {measured && (
            <button
              onClick={() =>
                set(
                  data.stations.map((s) => Number(measured.body.splits![s.id])),
                )
              }
            >
              Use latest solo stations
            </button>
          )}
        </div>
      </section>
      <section>
        <h2>Solo Open estimate</h2>
        <p>{verified.length} complete tests · {tests.filter(t => t.body.format === "Solo Open").length} Solo Open records</p>
        <p>At this scenario pace, 5 seconds faster per kilometre saves 40 seconds.
          Cutting 5 seconds from each station saves the same amount.</p>
        {measured && <details>
          <summary>Station budget vs {label(measured.day)}</summary>
          {data.stations.map(s => {
            const seconds = Number(measured.body.splits![s.id]);
            return <div className="line" key={s.id}>
              <span>{pretty(s.id)} · {clock(s.seconds)} budget</span>
              <b>{clock(seconds)} ({seconds > s.seconds ? "+" : "−"}{clock(Math.abs(seconds - s.seconds))})</b>
            </div>;
          })}
        </details>}
        {forecasts.length ? (
          <>
            <Stats
              items={[
                ["Mean split total", clock(sum(forecasts) / forecasts.length)],
                [
                  "Recorded range",
                  clock(Math.min(...forecasts)) +
                    " – " +
                    clock(Math.max(...forecasts)),
                ],
                ["Complete tests", forecasts.length],
              ]}
            />
            <p>
              Based on reported running, transitions and all eight stations. The
              range describes past tests. Penalties and course differences can
              change race time.
            </p>
          </>
        ) : (
          <p>
            Log a Solo Open benchmark with eight station splits, verified
            running time and Roxzone time to estimate your finish. The example
            above stays separate.
          </p>
        )}
        {gaps.length > 0 && (
          <>
            <h3>Latest solo stations over budget</h3>
            {gaps.map((g) => (
              <div className="line" key={g.name}>
                {g.name}
                <b>+{clock(g.gap)}</b>
              </div>
            ))}
          </>
        )}
      </section>
      <section>
        <h2>Simulation history</h2>
        {tests.length === 0 && (
          <p>
            No verified benchmarks yet.
          </p>
        )}
        {tests.map((e) => (
          <details key={e.day}>
            <summary>
              {label(e.day)} · {e.body.format} · {e.body.time}
            </summary>
            <p>{e.body.note}</p>
            {data.stations.map((s) => (
              <div className="line" key={s.id}>
                {pretty(s.id)}
                <b>
                  {e.body.splits?.[s.id] ? clock(+e.body.splits[s.id]) : "—"}
                </b>
              </div>
            ))}
          </details>
        ))}
      </section>
    </>
  );
}

export function History({ data, end, weeks, entries }: View) {
  const rows = windowOf(data.activities, end, weeks * 7);
  const previous = windowOf(data.activities, shift(end, -weeks * 7), weeks * 7);
  return (
    <>
      <section>
        <h2>Block comparison</h2>
        {[rows, previous].map((block, i) => (
          <div key={i}>
            <h3>
              {label(shift(end, 1 - 7 * weeks * (i + 1)))} –{" "}
              {label(shift(end, -7 * weeks * i))}
            </h3>
            <Stats
              items={[
                ["Sessions", block.length],
                [
                  "Training time",
                  (sum(block.map((r) => r.min)) / 60).toFixed(1) + " h",
                ],
                ["Running", sum(block.map((r) => r.km)).toFixed(1) + " km"],
              ]}
            />
          </div>
        ))}
      </section>
      <section>
        <h2>Race history</h2>
        {data.races
          .filter((r) => r.end < end)
          .sort((a, b) => b.day.localeCompare(a.day))
          .map((r) => (
            <div className="line" key={r.day}>
              <span>
                {r.day} · {r.event}
              </span>
              <b>{r.result || "Time unverified"}</b>
            </div>
          ))}
      </section>
      <section>
        <h2>Athlete log</h2>
        {entries.length === 0 && <p>No published entries available.</p>}
        {entries.map((e) => (
          <details key={e.kind + e.day}>
            <summary>
              {e.day} · {pretty(e.kind)}
            </summary>
            <p>
              {e.body.note} {e.body.outcome} {e.body.time}
            </p>
            {Object.values(e.body.items ?? {}).map((i) => (
              <p key={i.id}>
                {i.name} · {i.status} {i.actual} {i.tech} {i.pain}{" "}
                {i.seconds && i.seconds + " s"}
              </p>
            ))}
          </details>
        ))}
      </section>
      <section>
        <h2>All activities</h2>
        <Activities rows={rows} />
      </section>
    </>
  );
}
