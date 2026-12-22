import assert from "node:assert/strict";
import test from "node:test";
import { timeline } from "../src/timeline.ts";

test("explicit boundaries work without timing prose, even for two runs", () => {
  const session = { steps: [
    { kind: "run", start_block: { title: "First", preparation: "easy", optional: true } },
    { kind: "run", start_block: { title: "Second", preparation: "quality" }, phase: "warmup" },
    { kind: "run", phase: "main" },
    { kind: "rest", phase: "main" },
    { kind: "run", phase: "cooldown" },
  ] };
  const [first, second] = timeline(session, []);
  assert.equal(first.optional, true);
  assert.deepEqual(first.guides, ["easy"]);
  assert.deepEqual(second.guides, ["quality"]);
  assert.deepEqual(second.parts.map(p => p.phase), ["warmup", "main", "cooldown"]);
  assert.deepEqual(second.parts.flatMap(p => p.steps), session.steps.slice(1));
});

test("changes of exercise alone do not split a circuit", () => {
  const steps = ["station", "run", "station", "run"].map(kind => ({ kind }));
  const workouts = timeline({ steps, detail: "Rest later." }, ["gym", "easy"]);
  assert.equal(workouts.length, 1);
  assert.deepEqual(workouts[0].parts.flatMap(p => p.steps), steps);
});
