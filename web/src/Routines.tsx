import { timeline } from "./timeline";
import { library, movements } from "./exercises";
import { type Session, type WorkoutStep } from "./model";

function Demo({ id, text }: { id: string; text: string }) {
  return (
    <a href={"https://www.youtube.com/watch?v=" + id} target="_blank" rel="noopener noreferrer">
      {text} ↗
    </a>
  );
}

const prepNames: Record<string, string> = {
  gym: "Gym preparation", easy: "Easy run drills", long: "Long run drills",
};

function Guide({ id, label }: { id: string; label?: string }) {
  const routine = library[id];
  return (
    <details className="routine">
      <summary>{label ?? routine.title} <small>· {routine.time}</small></summary>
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

function Exercise({ step }: { step: WorkoutStep }) {
  const reference = step.target?.includes("Full race standard is for reference");
  const film = step.target?.includes("Film from side.");
  return (
    <li className="dose">
      <div>
        <b>{step.metric}</b>
        {step.load && !reference && <strong>{step.load}</strong>}
      </div>
      {step.target && <small>{step.target.replace("Film from side. ", "")}</small>}
      {(film || (reference && step.load) || step.technique) && (
        <details>
          <summary>{reference ? "Full race standard" : "Technique cues"}</summary>
          {film && <p>Film from side.</p>}
          {reference && <p>{step.load}</p>}
          {step.technique && <p>{step.technique}</p>}
        </details>
      )}
    </li>
  );
}

const phaseNames = { warmup: "Warm-up", main: "Main workout", cooldown: "Cooldown" };

export function Routines({ session }: { session: Session }) {
  const ids = (session.routines ?? []).filter((id) => library[id]);
  const after = ids.filter((id) => library[id].after);
  const workouts = timeline(session, ids.filter(id => !library[id].after));
  return (
    <>
      <p>{session.detail}</p>
      <div className="timeline">
        {workouts.map((workout, index) => (
          <article key={index} className="bout">
            <header>
              <span>{workout.timing || "Workout " + (index + 1)}</span>
              {workout.optional && <b>Optional</b>}
            </header>
            <h3>{workout.title}{workout.duration_min ? " · " + workout.duration_min + " min" : ""}</h3>
            {workout.purpose && <p>{workout.purpose}</p>}
            {workout.effort && <p>{workout.effort}</p>}
            {workout.parts.map(({ phase, steps }, i) => (
              <div className="stage" key={i}>
                <h4><span>{i + 1}</span>{phaseNames[phase]}</h4>
                {i === 0 && workout.guides.map(id => library[id] && (
                  <div key={id}>
                    {id === "quality" && <small>Choose this guide or the listed warm-up. Do one only.</small>}
                    {id === "diagnostic" && <small>Use this guide during the scheduled warm-up.</small>}
                    <Guide id={id} label={prepNames[id]} />
                  </div>
                ))}
                {!!steps.length && <ol>{steps.map((step, j) => <Exercise key={j} step={step} />)}</ol>}
              </div>
            ))}
          </article>
        ))}
        {after.map(id => (
          <article key={id} className="bout accessory">
            <header>
              <span>{id === "mobility" ? "Evening" : id === "travel" ? "During travel" :
                workouts.length ? "After training" : "When convenient"}</span>
              <b>Optional</b>
            </header>
            <Guide id={id} label={library[id].title.replace(/^[ABC] · /, "")} />
          </article>
        ))}
      </div>
      {(ids.length > 0 || workouts.some(w => w.guides.length)) && (
        <small>Keep movements comfortable. Stop if pain increases or your stride changes.
          Skipping a routine does not affect workout adherence.</small>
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
