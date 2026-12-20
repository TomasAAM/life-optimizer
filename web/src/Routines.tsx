import { useEffect, useState, type ReactNode } from "react";
import type { SupabaseClient } from "@supabase/supabase-js";
import { library, movements } from "./exercises";
import { label, today, type Session } from "./model";

function Demo({ id, text }: { id: string; text: string }) {
  return (
    <a href={"https://www.youtube.com/watch?v=" + id} target="_blank" rel="noopener noreferrer">
      {text} ↗
    </a>
  );
}

function Guide({ id }: { id: string }) {
  const routine = library[id];
  return (
    <details className="routine">
      <summary>{routine.title} <small>· {routine.time}</small></summary>
      <p>{routine.why}</p>
      {routine.videos && (
        <div className="flex flex-wrap gap-3">
          <span>Follow one instead of the drills</span>
          {routine.videos.map(([text, video]) => <Demo key={video} id={video} text={text} />)}
        </div>
      )}
      <ol>
        {movements(id).map(([name, dose, cue, video]) => (
          <li key={name}>
            <b>{name}</b> · {dose}
            <small>{cue}</small>
            {video && <Demo id={video} text={"Watch " + name.toLowerCase()} />}
          </li>
        ))}
      </ol>
    </details>
  );
}

type Log = { completed: string[]; pain: string; next_day: string; note: string };

function Feedback({ db, day, ids }: { db: SupabaseClient; day: string; ids: string[] }) {
  const [log, setLog] = useState<Log>({ completed: [], pain: "", next_day: "", note: "" });
  const [state, setState] = useState("loading");
  useEffect(() => {
    let active = true;
    async function read() {
      const { data, error } = await db.from("routine_log")
        .select("completed,pain,next_day,note").eq("day", day).maybeSingle();
      if (!active) return;
      if (data) setLog(data);
      setState(error ? "unavailable" : "ready");
    }
    read().catch(() => { if (active) setState("unavailable"); });
    return () => { active = false; };
  }, [db, day]);

  function change(values: Partial<Log>) {
    setLog({ ...log, ...values });
    setState("edited");
  }

  async function save() {
    setState("saving");
    try {
      const { error } = await db.from("routine_log").upsert(
        { ...log, day }, { onConflict: "day" },
      );
      if (error) throw error;
      setState("saved");
    } catch {
      setState("failed");
    }
  }

  if (state === "loading") return <p>Loading private check-in…</p>;
  if (state === "unavailable") return <p>Private check-in unavailable. Reconnect and reload.</p>;
  return (
    <fieldset className="routine-log" disabled={state === "saving"}>
      <legend>Private routine check-in · {label(day)}</legend>
      {ids.map((id) => (
        <label className="routine-check" key={id}>
          <input type="checkbox" checked={log.completed.includes(id)}
            onChange={(event) => change({ completed: event.target.checked
              ? [...log.completed, id] : log.completed.filter((key) => key !== id) })} />
          {library[id].title}
        </label>
      ))}
      <label>Pain during routines
        <select value={log.pain} onChange={(e) => change({ pain: e.target.value })}>
          <option value="">Unreported</option>
          <option value="none">None</option>
          <option value="mild">Discomfort</option>
          <option value="stopped">Stopped due to pain</option>
        </select>
      </label>
      <label>Next-day symptoms
        <select value={log.next_day} disabled={day >= today()}
          onChange={(e) => change({ next_day: e.target.value })}>
          <option value="">Unreported</option>
          <option value="better">Better</option>
          <option value="same">Unchanged</option>
          <option value="worse">Worse</option>
        </select>
      </label>
      <label>Private note for your next review
        <textarea maxLength={500} value={log.note} onChange={(e) => change({ note: e.target.value })} />
      </label>
      {((log.pain && log.pain !== "none") || log.next_day === "worse") &&
        <p>Skip aggravating movements and review symptoms before increasing load.</p>}
      <button className="primary" type="button" onClick={save}>Save private check-in</button>
      <span role="status">{state === "saved" ? "Saved privately." :
        state === "failed" ? "Save failed. Check your connection and retry." :
        state === "edited" ? "Unsaved changes" : state === "saving" ? "Saving…" : ""}</span>
    </fieldset>
  );
}

export function Routines({ session, db, children }: {
  session: Session; db: SupabaseClient | null; children: ReactNode;
}) {
  const ids = (session.routines ?? []).filter((id) => library[id]);
  const before = ids.filter((id) => !library[id].after);
  const after = ids.filter((id) => library[id].after);
  return (
    <>
      {!!before.length && <h3>Before training</h3>}
      {before.map((id) => <Guide key={id} id={id} />)}
      {!!ids.length && <h3>Scheduled session</h3>}
      {children}
      {!!after.length && <h3>Optional · Later in the day</h3>}
      {after.map((id) => <Guide key={id} id={id} />)}
      {!!ids.length && (
        <>
          <small>Keep movements comfortable. Stop if pain increases or your stride changes.
            Skipping a routine does not affect workout adherence.</small>
          {db ? <Feedback db={db} day={session.day} ids={ids} /> :
            <p><a href="#Athlete">Owner sign-in</a> to track routines and private feedback.</p>}
        </>
      )}
      <details className="library">
        <summary>Exercise library · All routines</summary>
        <p>Choose only the routine that fits your session.</p>
        <p>
          <b>Why separate them?</b> A warm-up rehearses the next task. Strength
          work builds capacity over weeks. Mobility lets you explore comfortable
          ranges. None guarantees injury prevention.
        </p>
        <p>
          <a href="https://pubmed.ncbi.nlm.nih.gov/38724071/" target="_blank" rel="noopener noreferrer">
            Read the hip and core trial ↗
          </a>{" "}
          The participants were novice runners. The results may differ for experienced hybrid athletes.
        </p>
        {Object.keys(library).map((id) => <Guide id={id} key={id} />)}
      </details>
    </>
  );
}
