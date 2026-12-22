import { type ReactNode } from "react";
import { library, movements } from "./exercises";
import { type Session } from "./model";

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

export function Routines({ session, children }: {
  session: Session; children: ReactNode;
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
