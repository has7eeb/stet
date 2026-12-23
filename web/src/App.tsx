import { type FormEvent, useEffect, useRef, useState } from "react";
import { ask, getPeople, type Reader } from "./api";
import { Page } from "./Page";
import { DocumentReader, type Place } from "./DocumentReader";
import { Sources } from "./Sources";
import type { Answer, People } from "./types";

export function App() {
  const [people, setPeople] = useState<People | null>(null);
  const [reader, setReader] = useState<Reader | null>(null);
  const [examples, setExamples] = useState<Record<string, string[]>>({});
  const [view, setView] = useState<"ask" | "sources">("ask");
  const [question, setQuestion] = useState("");
  const [asked, setAsked] = useState("");
  const [answer, setAnswer] = useState<Answer | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [place, setPlace] = useState<Place | null>(null);
  const running = useRef<AbortController | null>(null);
  const result = useRef<HTMLDivElement>(null);

  useEffect(() => {
    getPeople()
      .then((found) => {
        setPeople(found);
        const first = found.people.find((p) => p.workspaces.length);
        if (first) setReader({ person: first.key, workspace: first.workspaces[0]!.key });
      })
      .catch((e: Error) => setError(e.message));
    // Examples are optional, so the page works without them
    fetch("/examples.json")
      .then((r) => (r.ok ? r.json() : {}))
      .then(setExamples)
      .catch(() => {});
  }, []);

  const person = people?.people.find((p) => p.key === reader?.person);

  function readAs(next: Reader) {
    // Nothing that one person has seen may stay on the page for the next person
    running.current?.abort();
    setReader(next);
    setAnswer(null);
    setPlace(null);
    setError(null);
    setBusy(false);
  }

  async function send(text: string) {
    if (!reader || !text.trim()) return;
    running.current?.abort();
    const mine = new AbortController();
    running.current = mine;
    setQuestion(text);
    setAsked(text.trim());
    setAnswer(null);
    setError(null);
    setBusy(true);
    try {
      const reply = await ask(reader, text.trim(), mine.signal);
      if (mine.signal.aborted) return;
      setAnswer(reply);
      requestAnimationFrame(() => result.current?.focus());
    } catch (e) {
      if (!mine.signal.aborted) setError((e as Error).message);
    } finally {
      if (!mine.signal.aborted) setBusy(false);
    }
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void send(question);
  };

  return (
    <>
      <header className="top">
        <b className="mark">Stet</b>
        <nav aria-label="Main">
          <button type="button" aria-current={view === "ask" ? "page" : undefined} onClick={() => setView("ask")}>
            Ask
          </button>
          <button type="button" aria-current={view === "sources" ? "page" : undefined} onClick={() => setView("sources")}>
            Sources
          </button>
        </nav>
        {people && reader && person && (
          <div className="who">
            <label>
              <span>Reading as</span>
              <select
                value={reader.person}
                onChange={(e) => {
                  const next = people.people.find((p) => p.key === e.target.value)!;
                  const same = next.workspaces.some((w) => w.key === reader.workspace);
                  readAs({ person: next.key, workspace: same ? reader.workspace : next.workspaces[0]!.key });
                }}
              >
                {people.people
                  .filter((p) => p.workspaces.length)
                  .map((p) => (
                    <option key={p.key} value={p.key}>
                      {p.name}, {p.role}
                    </option>
                  ))}
              </select>
            </label>
            {person.workspaces.length > 1 && (
              <label>
                <span>in</span>
                <select
                  aria-label="Workspace"
                  value={reader.workspace}
                  onChange={(e) => readAs({ ...reader, workspace: e.target.value })}
                >
                  {person.workspaces.map((w) => (
                    <option key={w.key} value={w.key}>
                      {w.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
          </div>
        )}
      </header>
      {people && (
        <aside className="notice" aria-label="About this demonstration">
          {people.notice}
        </aside>
      )}

      <main>
        {view === "sources" && reader && person ? (
          <Sources key={`${reader.person} ${reader.workspace}`} reader={reader} name={person.name} />
        ) : (
          <>
            <form className={answer || busy ? "ask small" : "ask"} onSubmit={submit}>
              {answer || busy ? (
                <label htmlFor="question">Ask another question</label>
              ) : (
                <h1>
                  <label htmlFor="question">What do you need to know?</label>
                </h1>
              )}
              <div>
                <input
                  id="question"
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  maxLength={300}
                  minLength={3}
                  required
                  autoComplete="off"
                  enterKeyHint="search"
                />
                <button type="submit" disabled={!reader || busy}>
                  Ask
                </button>
              </div>
            </form>
            {!answer && !busy && reader && examples[reader.workspace] && (
              <section className="examples" aria-labelledby="examples">
                <h2 id="examples">Try one of these</h2>
                <ul>
                  {examples[reader.workspace]!.map((text) => (
                    <li key={text}>
                      <button type="button" onClick={() => void send(text)}>
                        {text}
                      </button>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            <p className="status" role="status">
              {busy && `Reading the documents that ${person?.name ?? "this person"} can open`}
            </p>
            {error && (
              <p className="error" role="alert">
                {error}
              </p>
            )}
            {answer && (
              <div ref={result} tabIndex={-1} className="result">
                <Page question={asked} answer={answer} open={setPlace} />
              </div>
            )}
          </>
        )}
      </main>
      {place && reader && <DocumentReader reader={reader} place={place} close={() => setPlace(null)} />}
    </>
  );
}
