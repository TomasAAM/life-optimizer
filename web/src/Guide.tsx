import { label, monday, pretty, shift, sum, type Brief, type Data, type Session } from "./model";

export function focus(brief?: Brief) {
  if (!brief) return "";
  if (brief.intent) return pretty(brief.intent);
  // Legacy season headers describe the wider block. Only translate explicit recovery wording.
  if (brief.phase === "base" && brief.why?.startsWith("Absorb the simulation and restore easy movement"))
    return "Recovery";
  return brief.phase ? pretty(brief.phase) : "";
}

function status(s: Session, now: string, latest?: string) {
  if (s.day > now) return "Planned";
  if (s.rest) return "Rest day";
  if (!latest || s.day > latest) return "Awaiting data";
  if (s.status === "upcoming") return "Pending";
  return pretty(s.status);
}

export function WeekGuide({ data, day, now }: { data: Data; day: string; now: string }) {
  const start = monday(day);
  const brief = data.briefs?.[start];
  if (!brief) return null;
  const title = focus(brief);
  const weeks = Object.keys(data.briefs ?? {}).sort();
  const samePhase = (d: string) => focus(data.briefs?.[d]) === title;
  let first = start;
  let last = start;
  while (title && weeks.includes(shift(first, -7)) && samePhase(shift(first, -7))) first = shift(first, -7);
  while (title && weeks.includes(shift(last, 7)) && samePhase(shift(last, 7))) last = shift(last, 7);
  const phaseWeeks = weeks.filter(d => d >= first && d <= last);
  const light = ["Recovery", "Taper"].includes(title);
  const days = data.sessions.filter(s => monday(s.day) === start);
  const planned = sum(days.map(s => s.km ?? 0));
  const actual = sum(data.activities.filter(a => monday(a.day) === start && a.day <= now).map(a => a.km));
  const latest = data.activities.at(-1)?.day;
  const keys = days.filter(s => s.priority ? s.priority === "key" : s.key);
  const due = days.filter(s => !s.rest && s.day <= now && latest && s.day <= latest &&
    !["upcoming", "unknown", "rest"].includes(s.status) && s.priority !== "optional");
  const completed = due.filter(s => ["done", "modified", "moved"].includes(s.status));
  const excess = due.filter(s => s.status === "over");
  const keyDue = due.filter(s => keys.includes(s));
  const window = [-2, -1, 0, 1].map(i => shift(start, 7 * i));
  const volume = window.map(d => {
    const rows = data.sessions.filter(s => monday(s.day) === d);
    return rows.length === 7 ? sum(rows.map(s => s.km ?? 0)) : null;
  });
  const peak = Math.max(1, ...volume.map(v => v ?? 0));
  return (
    <div className={light ? "brief light" : "brief"}>
      <strong>{title || "Weekly focus"}{title && !title.endsWith("week") && " week"}</strong>
      {brief.phase && pretty(brief.phase) !== title && <small> · {pretty(brief.phase)} phase</small>}
      {phaseWeeks.length > 1 && <small> · {phaseWeeks.indexOf(start) + 1} of {phaseWeeks.length} scheduled</small>}
      <p>{brief.objective || brief.why}</p>
      {brief.success ? <b>{brief.success}</b> : light && (
        <b>Keep the planned reduction. No catch-up sessions.</b>
      )}
      {due.length > 0 && <div className="execution">
        {light ? "Within plan" : "Completed or adjusted"} · {completed.length}/{due.length} assessed
        {excess.length > 0 && " · " + excess.length + " above plan"}
      </div>}
      <details>
        <summary>Why this week? · Plan and execution</summary>
        {brief.objective && <p>{brief.why}</p>}
        <p>{brief.principle}</p>
        <b>Planned running · km</b>
        {volume[1] != null && volume[1] > 0 && days.length === 7 && (
          <small> · {Math.round(100 * (planned / volume[1] - 1))}% vs previous plan</small>
        )}
        <div className="volume">
          {window.map((d, i) => (
            <div key={d} className={d === start ? "selected" : ""}>
              {volume[i]?.toFixed(1) ?? "—"}
              <i style={{ height: 2 + 34 * (volume[i] ?? 0) / peak }} />
              {label(d)}
            </div>
          ))}
        </div>
        {start <= now && <p>{actual.toFixed(1)} km recorded · {planned.toFixed(1)} km planned for the full week</p>}
        <small>Standalone runs only in recorded distance. For timed runs, follow duration and effort. Planned kilometres are estimates.</small>
        {keyDue.length > 0 && <p>Key sessions completed or adjusted · {completed.filter(s => keyDue.includes(s)).length}/{keyDue.length} assessed</p>}
        {keys.length > 0 && <p>Key sessions · {keys.map(s => label(s.day) + " " + s.title).join(" · ")}</p>}
        {days.map(s => <div key={s.day} className="ledger">
          <span>{label(s.day)} · {s.title}</span>
          <b>{status(s, now, latest)}</b>
          {s.comparison && s.day <= now && latest && s.day <= latest && <small>{s.comparison}</small>}
        </div>)}
        {light && days.some(s => s.status === "over") &&
          <p>Extra volume recorded. Review the longer sessions against the intended reduction.</p>}
      </details>
    </div>
  );
}

export function SessionGuide({ session: s }: { session: Session }) {
  const priority = s.priority || (s.rest ? "recovery" : s.key ? "key" : s.intensity === "easy" ? "supporting" : "");

  return <div className="cues">
    {priority && <strong>{pretty(priority)} priority</strong>}
    {s.purpose && s.purpose !== s.title && <p>{s.purpose}</p>}
    {s.why && <p>{s.why}</p>}
    {s.success && <p><b>Success</b> · {s.success}</p>}
    {!s.effort && !s.rest && s.detail?.includes("conversational effort") &&
      <small>Use the talk test. You should still be able to hold a conversation at the end.</small>}
  </div>;
}
