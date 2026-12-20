import { useState } from "react";
import type { SupabaseClient } from "@supabase/supabase-js";
import {
  blank,
  pretty,
  today,
  type Data,
  type Body,
  type Draft,
  type Entry,
  type Kind,
  type Item,
} from "./model";

type Props = {
  data: Data;
  db: SupabaseClient | null;
  entries: Entry[];
  reload: () => Promise<void>;
  owner: boolean;
  drafts: Draft[];
  day: string;
  setDay: (s: string) => void;
};
const choices: Record<Kind, string> = {
  checkout: "Workout check-out",
  availability: "Availability",
  benchmark: "Race or simulation",
  adjustment: "Plan adjustment",
  objective: "Race objective",
};
function Select({
  title,
  values,
  value,
  change,
}: {
  title: string;
  values: string[];
  value?: string;
  change: (value: string) => void;
}) {
  return (
    <label>
      {title}
      <select
        aria-label={title}
        required
        value={value ?? ""}
        onChange={(e) => change(e.target.value)}
      >
        <option value="">Select</option>
        {values.map((v) => (
          <option value={v} key={v}>
            {pretty(v)}
          </option>
        ))}
      </select>
    </label>
  );
}
function Editor({
  data,
  db,
  reload,
  day,
  kind,
  saved,
}: {
  data: Data;
  db: SupabaseClient;
  reload: Props["reload"];
  day: string;
  kind: Kind;
  saved?: Body;
}) {
  const [body, set] = useState(saved ?? blank(day));
  const [message, say] = useState("");
  const [busy, wait] = useState(false);
  const session = data.sessions.find((s) => s.day === day);
  function field(item: Item, key: string, value: string) {
    set({
      ...body,
      items: {
        ...body.items,
        [item.id]: { ...item, ...body.items?.[item.id], [key]: value },
      },
    });
  }
  async function save() {
    wait(true);
    try {
      const { error } = await db
        .from("athlete_entries")
        .upsert({ kind, day, body }, { onConflict: "kind,day" });
      if (error) throw error;
      say("Saved to the public training log.");
      await reload();
    } catch {
      say("Could not save. Check your connection and account access.");
    } finally {
      wait(false);
    }
  }
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
      onChange={() => say("")}
    >
      {kind === "checkout" && (
        <>
          <h3>{session?.title || "Unscheduled workout"}</h3>
          <label>
            Day effort (1–10)
            <input
              type="number"
              required
              min="1"
              max="10"
              value={body.rpe ?? ""}
              onChange={(e) => set({ ...body, rpe: e.target.value })}
            />
          </label>
          <Select
            title="Body check"
            values={["none", "tight", "pain"]}
            value={body.body?.state}
            change={(v) => set({ ...body, body: { state: v } })}
          />
          {body.body?.state && body.body.state !== "none" && (
            <>
              <Select
                title="Primary area"
                values={["knee", "back", "glute", "calf", "shoulder", "other"]}
                value={body.body.where?.[0]}
                change={(v) =>
                  set({ ...body, body: { ...body.body, where: [v] } })
                }
              />
              <label>
                Pain at rest (0–10)
                <input
                  required
                  type="number"
                  min="0"
                  max="10"
                  value={body.body.rest ?? ""}
                  onChange={(e) =>
                    set({
                      ...body,
                      body: { ...body.body, rest: e.target.value },
                    })
                  }
                />
              </label>
            </>
          )}
          {session?.items.map((item) => {
            const f = body.items?.[item.id] ?? {};
            const select = (key: string, title: string, values: string[]) => (
              <Select
                title={title}
                values={values}
                value={f[key]}
                change={(v) => field(item, key, v)}
              />
            );
            return (
              <fieldset key={item.id}>
                <legend>{item.name}</legend>
                <p>{item.rx}</p>
                {select("status", "Execution", [
                  "planned",
                  "changed",
                  "skipped",
                ])}
                {f.status === "changed" && (
                  <label>
                    Actual work
                    <input
                      required
                      value={f.actual || ""}
                      onChange={(e) => field(item, "actual", e.target.value)}
                    />
                  </label>
                )}
                {f.status && f.status !== "skipped" && item.kind === "lift" && (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {select("rir", "Reps left", [
                      "0",
                      "1",
                      "2",
                      "3",
                      "4",
                      "5+",
                    ])}
                    {select("tech", "Technique", ["solid", "ok", "broke"])}
                    {select("pain", "Pain", ["none", "mild", "stopped"])}
                    {select("next_day", "Next morning", [
                      "pending",
                      "ok",
                      "worse",
                      "pain",
                    ])}
                  </div>
                )}
                {f.status &&
                  f.status !== "skipped" &&
                  item.kind === "station" && (
                    <div className="grid gap-3 sm:grid-cols-2">
                      {Object.entries({
                        seconds: "Station seconds",
                        transition: "Transition seconds",
                        breaks: "Breaks",
                        no_reps: "No-reps",
                        next_km: "Next measured km (s)",
                      }).map(([k, v]) => (
                        <label key={k}>
                          {v}
                          <input
                            type="number"
                            min="0"
                            value={f[k] ?? ""}
                            onChange={(e) => field(item, k, e.target.value)}
                          />
                        </label>
                      ))}
                    </div>
                  )}
              </fieldset>
            );
          })}
        </>
      )}
      {kind === "benchmark" && (
        <>
          <Select
            title="Format"
            values={[
              "Solo Open",
              "Mixed doubles",
              "Partial circuit",
              "PFT",
              "Half marathon",
              "10 km",
              "5 km",
            ]}
            value={body.format}
            change={(v) => set({ ...body, format: v })}
          />
          <label>
            Finish time
            <input
              required
              placeholder="1:09:20"
              pattern="([0-9]+:)?[0-5]?[0-9]:[0-5][0-9]"
              value={body.time ?? ""}
              onChange={(e) => set({ ...body, time: e.target.value })}
            />
          </label>
          {["Solo Open", "Mixed doubles", "Partial circuit"].includes(
            body.format || "",
          ) && (
            <div className="grid gap-3 sm:grid-cols-2">
              {data.stations.map((s) => (
                <label key={s.id}>
                  {pretty(s.id)} (s)
                  <input
                    type="number"
                    min="1"
                    max="3600"
                    value={body.splits?.[s.id] ?? ""}
                    onChange={(e) =>
                      set({
                        ...body,
                        splits: { ...body.splits, [s.id]: e.target.value },
                      })
                    }
                  />
                </label>
              ))}
              <label>
                Roxzone (s)
                <input
                  type="number"
                  min="0"
                  value={body.zone ?? ""}
                  onChange={(e) => set({ ...body, zone: e.target.value })}
                />
              </label>
              <label>
                Verified run total (s)
                <input
                  type="number"
                  min="1"
                  value={body.run ?? ""}
                  onChange={(e) => set({ ...body, run: e.target.value })}
                />
              </label>
            </div>
          )}
        </>
      )}
      {kind === "adjustment" && (
        <Select
          title="Decision"
          values={["modified", "moved", "requested"]}
          value={body.outcome}
          change={(v) => set({ ...body, outcome: v })}
        />
      )}
      <label>
        {kind === "availability"
          ? "Available hours, travel and equipment"
          : kind === "objective"
            ? "Event, goal and priority"
            : kind === "adjustment"
              ? "Change, new date and reason"
              : "Notes and conditions"}
        <textarea
          maxLength={1200}
          required={!["checkout", "benchmark"].includes(kind)}
          value={body.note ?? ""}
          onChange={(e) => set({ ...body, note: e.target.value })}
        />
      </label>
      <p>
        Anyone can read this entry. Saving replaces the same type of entry for
        this day. Adjustments inform the next review and do not reschedule
        Garmin.
      </p>
      <button className="primary" disabled={busy}>
        {saved ? "Update public entry" : "Save public entry"}
      </button>
      <p role="status">{message}</p>
    </form>
  );
}
export function Athlete({
  data,
  db,
  entries,
  reload,
  owner,
  drafts,
  day,
  setDay,
}: Props) {
  const [kind, setKind] = useState<Kind>("checkout");
  const [status, say] = useState("");
  const [busy, wait] = useState(false);
  async function approve(d: Draft) {
    if (
      !db ||
      !confirm(
        "Publish the reviewed week of " +
          d.week_start +
          " to Supabase? Garmin scheduling is separate.",
      )
    )
      return;
    wait(true);
    try {
      const { error } = await db.rpc("approve_training_draft", {
        reviewed_digest: d.digest,
      });
      if (error) throw error;
      say("Week approved. The Pages snapshot will refresh on the next build.");
      await reload();
    } catch {
      say(
        "Could not publish. Verify the draft is current and review it again.",
      );
    } finally {
      wait(false);
    }
  }
  if (!db)
    return (
      <section>
        <h2>Read-only snapshot</h2>
        <p>Owner sign-in needs a configured publishable key.</p>
      </section>
    );
  if (!owner)
    return (
      <section className="max-w-lg">
        <h2>Owner sign-in</h2>
        <p>Only the designated athlete can post feedback or approve a week.</p>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            const f = new FormData(e.currentTarget);
            wait(true);
            try {
              const { error } = await db.auth.signInWithPassword({
                email: String(f.get("email")),
                password: String(f.get("password")),
              });
              if (error) throw error;
              await reload();
              say(
                "If this form remains visible, the account does not have owner access.",
              );
            } catch {
              say("Sign-in failed. Check your account and connection.");
            } finally {
              wait(false);
            }
          }}
        >
          <label>
            Email
            <input name="email" type="email" autoComplete="username" required />
          </label>
          <label>
            Password
            <input
              name="password"
              type="password"
              autoComplete="current-password"
              required
            />
          </label>
          <button className="primary" disabled={busy}>
            Sign in
          </button>
          <p role="status">{status}</p>
        </form>
      </section>
    );
  return (
    <>
      <section>
        <div className="heading">
          <h2>Athlete log</h2>
          <button
            onClick={async () => {
              await db.auth.signOut();
              await reload();
            }}
          >
            Sign out
          </button>
        </div>
        <div className="grid sm:grid-cols-2 gap-4">
          <label>
            Entry
            <select
              value={kind}
              onChange={(e) => setKind(e.target.value as Kind)}
            >
              {Object.entries(choices).map(([k, name]) => (
                <option key={k} value={k}>
                  {name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Date
            <input
              type="date"
              required
              value={day}
              onChange={(e) => setDay(e.target.value || today())}
            />
          </label>
        </div>
        <Editor
          key={day + kind}
          {...{ data, db, reload, day, kind }}
          saved={entries.find((e) => e.day === day && e.kind === kind)?.body}
        />
      </section>
      <section>
        <h2>Review weeks</h2>
        <p role="status">{status}</p>
        {!drafts.length && (
          <p>
            No staged weeks. Approved weeks remain visible in the calendar after
            the next site build.
          </p>
        )}
        {drafts.map((d) => (
          <details key={d.digest}>
            <summary>
              {d.week_start} · {d.published_at ? "Approved" : "Pending review"}
            </summary>
            <p>{d.proposal.header.rationale}</p>
            {d.proposal.sessions.map((s) => (
              <div key={s.session_date}>
                <h3>
                  {s.session_date} · {s.title}
                </h3>
                <p>{s.prescription.detail}</p>
                {s.prescription.steps.map((t, i) => (
                  <p key={i}>
                    {t.metric} {t.load} {t.target}
                  </p>
                ))}
              </div>
            ))}
            {!d.published_at && (
              <button
                disabled={busy || d.week_start < today()}
                className="primary"
                onClick={() => approve(d)}
              >
                Approve this week
              </button>
            )}
          </details>
        ))}
      </section>
    </>
  );
}
