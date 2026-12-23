import { useState } from "react";
import type { Place } from "./DocumentReader";
import type { Answer, Quote } from "./types";
import { cut, longDate, message, type Proof, proofs, removed, standing } from "./words";

const OUTDATED = new Set(["replaced", "draft", "not yet in force"]);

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
        {proof.quotes.map((quote) => {
          const [before, words, after] = cut(proof.source.text, quote.start, quote.end);
          return (
            <q key={`${quote.start}-${quote.end}`}>
              {quote.lead ? `${quote.lead} … ` : before.trim() && "… "}
              {words}
              {after.trim() && " …"}
            </q>
          );
        })}
        <small>
          {standing(proof.source)}
          {proof.source.page ? `. Page ${proof.source.page}` : ""}
          {proof.source.synthetic ? ". Invented document" : ""}
        </small>
      </button>
    </li>
  );

  const usual = all.filter((p) => !OUTDATED.has(p.source.status));
  const old = all.filter((p) => OUTDATED.has(p.source.status));
  const text = message(answer);

  return (
    <article aria-label="Answer">
      <h1>{question}</h1>
      <div className={old.length && usual.length ? "proof three" : "proof"}>
        {usual.length > 0 && <ol className="slips">{usual.map(slip)}</ol>}
        <div className="page">
          {text && <p className={answer.lines.length ? "note after" : "note"}>{text}</p>}
          {answer.lines.map((line, i) => (
            <p key={line.text} className={i ? undefined : "big"}>
              <span className="st">{line.text}</span>
              {marks(line.quotes)}
              {OUTDATED.has(line.standing) && (
                <em className="flag">
                  {line.quotes.every((q) => OUTDATED.has(answer.sources[q.source]!.status)) ? "From" : "Partly from"} a
                  version that does not apply today
                </em>
              )}
              {line.standing === "unknown" && <em className="flag">The document does not say if this still applies</em>}
            </p>
          ))}
          {answer.closest.map((quote) => {
            const source = answer.sources[quote.source]!;
            const outdated = OUTDATED.has(source.status);
            return (
              <p key={quote.source} className={outdated ? "doc old" : "doc"}>
                {quote.lead && `${quote.lead} … `}
                <span className="st">{cut(source.text, quote.start, quote.end)[1]}</span>
                {marks([quote])}
                {outdated && <em className="flag">From a version that does not apply today</em>}
              </p>
            );
          })}
          {removed(answer).map((sentence) => (
            <p key={sentence} className="note red">
              {sentence}
            </p>
          ))}
        </div>
        {old.length > 0 && (
          <ol className="slips old" aria-label="Versions that do not apply today">
            {old.map(slip)}
          </ol>
        )}
      </div>
      <ul className="steps" aria-label="How this was made">
        <li>
          Read {answer.sources.length} {answer.sources.length === 1 ? "passage" : "passages"}
        </li>
        {all.length > 0 && <li>Every quote checked word for word</li>}
        <li>Dates checked for {longDate(answer.checked_on)}</li>
        <li>{(answer.milliseconds / 1000).toFixed(1)} seconds</li>
      </ul>
    </article>
  );
}
