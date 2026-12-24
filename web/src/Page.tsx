import { Fragment, useState } from "react";
import type { Place } from "./DocumentReader";
import type { Answer, Quote } from "./types";
import { cut, DIFFERENCE, flag, lead, longDate, message, origin, OUTDATED, onDay, type Proof, proofs, removed, standing, where } from "./words";

export function Page({ question, answer, open }: { question: string; answer: Answer; open: (p: Place) => void }) {
  const [lit, setLit] = useState<number | null>(null);
  const all = proofs(answer);
  const numberOf = (quote: Quote) => all.find((p) => p.source === answer.sources[quote.source])!.number;
  const go = (proof: Proof, quote = proof.quotes[0]!) =>
    open({
      document: proof.source.document,
      version: proof.source.version,
      place: proof.source.place,
      start: quote.start,
      end: quote.end,
      words: cut(proof.source.text, quote.start, quote.end)[1],
    });

  const marks = (quotes: Quote[]) =>
    [...new Map(quotes.map((q) => [numberOf(q), q])).entries()].map(([n, quote]) => (
      <button
        type="button"
        className="n"
        key={n}
        aria-label={`Source ${n}: ${all[n - 1]!.source.title}`}
        onMouseEnter={() => setLit(n)}
        onMouseLeave={() => setLit(null)}
        onFocus={() => setLit(n)}
        onBlur={() => setLit(null)}
        onClick={() => go(all[n - 1]!, quote)}
      >
        {n}
      </button>
    ));

  const slip = (proof: Proof) => (
    <li key={proof.number} className={`slip ${lit === proof.number ? "lit" : ""}`} data-status={proof.source.status}>
      <button type="button" onClick={() => go(proof)}>
        <b>
          {proof.number}. {proof.source.title}
        </b>
        <span className="version">{proof.source.version}</span>
        <span className="version">{proof.source.heading}</span>
        {proof.quotes.map((quote) => {
          const [, words, after] = cut(proof.source.text, quote.start, quote.end);
          return (
            <q key={`${quote.start}-${quote.end}`}>
              <span className="lead">{lead(proof.source.text, quote)}</span>
              {words}
              {after.trim() && " …"}
            </q>
          );
        })}
        <small>
          {standing(proof.source)}
          {proof.source.page ? ` Page ${proof.source.page}.` : ""}
          {proof.source.synthetic ? " Invented document." : ""}
        </small>
      </button>
    </li>
  );

  const usual = all.filter((p) => !OUTDATED.has(p.source.status));
  const old = all.filter((p) => OUTDATED.has(p.source.status));
  const text = message(answer);
  const day = onDay(answer);
  const words = (quote: Quote) => cut(answer.sources[quote.source]!.text, quote.start, quote.end)[1];

  return (
    <article aria-label="Answer">
      <h1>{question}</h1>
      <div className={old.length && usual.length ? "proof three" : "proof"}>
        {usual.length > 0 && <ol className="slips">{usual.map(slip)}</ol>}
        <div className="page">
          {text && <p className={answer.lines.length ? "note after" : "note"}>{text}</p>}
          {answer.lines.map((line, i) => (
            <Fragment key={`${line.kind} ${line.text}`}>
              {origin(line) && line.kind !== answer.lines[i - 1]?.kind && <p className="note origin">{origin(line)}</p>}
              <p className={line.kind === "document" ? "doc" : line.kind === "written" && !i ? "big" : undefined}>
                {line.kind === "document" ? (
                  line.quotes.map((quote) => (
                    <q key={quote.start}>
                      <span className="lead">{lead(answer.sources[quote.source]!.text, quote)}</span>
                      {words(quote)}
                    </q>
                  ))
                ) : (
                  <span className="st">{line.text}</span>
                )}
                {marks(line.quotes)}
                {line.asked.length > 0 && <small className="note"> {line.asked.join(" and ")} comes from your question.</small>}
                {flag(line, answer) && <em className="flag">{flag(line, answer)}</em>}
              </p>
              {line.limits.map((limit) => (
                <p key={limit.text} className="note limit">
                  {where(limit)} <q>{limit.text}</q>
                  {marks(line.quotes.filter((q) => q.source === limit.source).slice(0, 1))}
                </p>
              ))}
            </Fragment>
          ))}
          {answer.closest.map((quote) => {
            const source = answer.sources[quote.source]!;
            const outdated = OUTDATED.has(source.status);
            return (
              <p key={quote.source} className={outdated ? "doc old" : "doc"}>
                {quote.lead && `${quote.lead} … `}
                <span className="st">{words(quote)}</span>
                {marks([quote])}
                {outdated && <em className="flag">From a version that does not apply {day}</em>}
              </p>
            );
          })}
          {answer.disagreements.length > 0 && (
            <section className="differ" aria-labelledby="differ">
              <h2 id="differ">Known differences between the documents</h2>
              {answer.disagreements.map((d) => (
                <div key={`${d.one.source} ${d.one.start} ${d.other.source} ${d.other.start}`}>
                  <h3>{DIFFERENCE[d.state]}</h3>
                  <p className="note">{d.reason}</p>
                  {[d.one, d.other].map((quote) => (
                    <p key={`${quote.source} ${quote.start}`} className="doc">
                      {quote.lead && `${quote.lead} … `}
                      <span className="st">{words(quote)}</span>
                      {marks([quote])}
                    </p>
                  ))}
                </div>
              ))}
            </section>
          )}
          {answer.notes.map((note) => (
            <p key={note} className="note">
              {note}
            </p>
          ))}
          {removed(answer).map((sentence) => (
            <p key={sentence} className="note red">
              {sentence}
            </p>
          ))}
        </div>
        {old.length > 0 && (
          <ol className="slips old" aria-label={`Versions that do not apply ${day}`}>
            {old.map(slip)}
          </ol>
        )}
      </div>
      <ul className="steps" aria-label="How this was made">
        <li>
          Evidence from {answer.sources.length} {answer.sources.length === 1 ? "passage" : "passages"}
        </li>
        {all.length > 0 && <li>Every quote checked word for word</li>}
        {answer.second_check === "done" && <li>Sentences checked a second time</li>}
        <li>Dates checked for {longDate(answer.on)}</li>
        <li>{(answer.milliseconds / 1000).toFixed(1)} seconds</li>
      </ul>
      {answer.trail.length > 0 && (
        <details className="trail">
          <summary>
            Looked further in {answer.trail.length} {answer.trail.length === 1 ? "step" : "steps"}
          </summary>
          <ol>
            {answer.trail.map((step, i) => (
              <li key={i}>
                {step.did} {step.asked}. Found: {step.found}.
              </li>
            ))}
          </ol>
        </details>
      )}
    </article>
  );
}
