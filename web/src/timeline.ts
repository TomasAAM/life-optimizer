import type { Session, WorkoutBlock, WorkoutStep } from "./model";

type Part = { phase: "warmup" | "main" | "cooldown"; steps: WorkoutStep[] };
type Workout = WorkoutBlock & { parts: Part[]; guides: string[] };

function legacyStarts(session: Session, guides: string[]) {
  const starts = new Map<number, WorkoutBlock>();
  const { steps, detail } = session;
  const run = steps.findIndex(s => s.kind === "run");
  // Split only when the prescription confirms separate bouts. A change of
  // modality alone would break an alternating race or station rehearsal.
  if (run < 1 || !guides.includes("gym") || !guides.includes("easy") ||
      !steps.slice(0, run).every(s => s.kind === "strength" || s.kind === "station") ||
      !steps.slice(run).every(s => s.kind === "run") ||
      !/\blater\b/i.test(detail)) return starts;
  const optional = /optional|only if fully recovered/i.test(detail);
  starts.set(0, {
    title: steps[0].kind === "strength" ? "Strength technique" : "Open skills",
    timing: /\bmorning\b/i.test(detail) ? "Morning" : "First",
    optional, preparation: "gym",
    purpose: session.why,
  });
  starts.set(run, {
    title: /outdoors/i.test(detail) ? "Outdoor easy run" : "Easy run", timing: "Later", preparation: "easy",
    optional: /only if fully recovered/i.test(detail),
    duration_min: Number(steps[run].metric.match(/^(\d+) min/)?.[1]) || null,
  });
  return starts;
}

export function timeline(session: Session, guides: string[]): Workout[] {
  const marked = session.steps[0]?.start_block;
  const legacy = marked ? null : legacyStarts(session, guides);
  const workouts: Workout[] = [];
  session.steps.forEach((step, index) => {
    const start = step.start_block ?? legacy?.get(index);
    if (start || !workouts.length) {
      workouts.push({
        ...(start ?? { title: session.title }),
        guides: start ? (start.preparation ? [start.preparation] : []) : guides,
        parts: [],
      });
    }
    const parts = workouts.at(-1)!.parts;
    const phase = step.phase ?? "main";
    if (parts.at(-1)?.phase !== phase) parts.push({ phase, steps: [] });
    parts.at(-1)!.steps.push(step);
  });
  for (const workout of workouts) {
    if (workout.guides.length && workout.parts[0]?.phase !== "warmup")
      workout.parts.unshift({ phase: "warmup", steps: [] });
  }
  return workouts;
}
