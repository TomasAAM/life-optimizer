export type Item = {
  id: string;
  kind: string;
  name: string;
  rx: string;
  lift_id?: string;
  station_id?: string;
};
export type Brief = {
  phase: string;
  intent?: string | null;
  objective?: string | null;
  success?: string | null;
  why: string;
  principle: string;
};
export type WorkoutBlock = {
  title: string;
  timing?: string | null;
  optional?: boolean;
  purpose?: string;
  effort?: string;
  duration_min?: number | null;
  preparation?: string | null;
};
export type WorkoutStep = {
  metric: string;
  target: string | null;
  load: string | null;
  phase?: "warmup" | "main" | "cooldown" | null;
  kind?: string;
  start_block?: WorkoutBlock;
  technique?: string | null;
};
export type Session = {
  purpose?: string;
  priority?: string;
  intensity?: string;
  effort?: string;
  success?: string;
  rest?: boolean;
  key?: boolean;
  km?: number;
  comparison?: string;
  routines?: string[];
  day: string;
  title: string;
  status: string;
  min: number;
  detail: string;
  why: string;
  steps: WorkoutStep[];
  items: Item[];
};
export type Activity = {
  day: string;
  kind: string;
  km: number;
  min: number;
  hr: number | null;
  gain: number | null;
  pace: number | null;
  load: number | null;
};
export type Data = {
  asOf: string;
  briefs?: Record<string, Brief>;
  activities: Activity[];
  sessions: Session[];
  sets: { day: string; name: string; kg: number | null; reps: number }[];
  recovery: {
    date: string;
    hrv_avg_night: number | null;
    hrv_weekly_avg: number | null;
    hrv_status: string | null;
    hrv_baseline_low: number;
    hrv_baseline_high: number;
    resting_hr: number | null;
    score: number | null;
    sleep_score: number | null;
    context: string | null;
    ts: string | null;
  }[];
  weight: { measured_at_local: string; weight_kg: number }[];
  races: {
    day: string;
    end: string;
    event: string;
    goal: string;
    priority: string;
    division: string;
    result: string | null;
  }[];
  stations: { id: string; standard: string; seconds: number }[];
  entries: Entry[];
};
export type Kind =
  "checkout" | "availability" | "benchmark" | "adjustment" | "objective";
export type ResponseItem = Partial<Item> & Record<string, string | undefined>;
export type Body = {
  date: string;
  body?: { state?: string; rest?: string; where?: string[] };
  note?: string;
  rpe?: string;
  items?: Record<string, ResponseItem>;
  outcome?: string;
  time?: string;
  format?: string;
  splits?: Record<string, string>;
  zone?: string;
  run?: string;
};
export type Entry = { kind: Kind; day: string; body: Body };
export const today = () =>
  new Intl.DateTimeFormat("sv-SE", { timeZone: "America/Santiago" }).format(
    new Date(),
  );
export const date = (d: string) => new Date(d.slice(0, 10) + "T12:00:00Z");
export const shift = (d: string, n: number) =>
  new Date(+date(d) + 86400000 * n).toISOString().slice(0, 10);
export const monday = (d: string) => shift(d, -((date(d).getUTCDay() + 6) % 7));
export const label = (d: string, full = false) =>
  date(d).toLocaleDateString("en-GB", {
    timeZone: "UTC",
    day: "numeric",
    month: "short",
    ...(full ? { year: "numeric", weekday: "long" } : {}),
  });
export const sum = (values: number[]) =>
  values.reduce((total, n) => total + n, 0);
export const clock = (s: number) =>
  !Number.isFinite(s) || s < 0
    ? "—"
    : Math.floor(Math.round(s) / 60) +
      ":" +
      String(Math.round(s) % 60).padStart(2, "0");
export const pretty = (s: string) =>
  s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());
export const windowOf = (rows: Activity[], end: string, days: number) =>
  rows.filter((a) => a.day > shift(end, -days) && a.day <= end);
export function weekly(data: Data, end: string, count: number) {
  return Array.from({ length: count }, (_, i) => {
    const start = shift(monday(end), 7 * (i - count + 1));
    const rows = data.activities.filter(
      (a) => a.day >= start && a.day < shift(start, 7) && a.day <= end,
    );
    return {
      day: start,
      km: +sum(rows.map((a) => a.km)).toFixed(1),
      minutes: Math.round(sum(rows.map((a) => a.min))),
      longest: Math.round(
        Math.max(0, ...rows.filter((a) => a.km).map((a) => a.min)),
      ),
    };
  });
}
