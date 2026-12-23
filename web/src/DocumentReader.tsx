import { useEffect, useRef, useState } from "react";
import { getDocument, type Reader } from "./api";
import type { DocumentText } from "./types";
import { cut, standing } from "./words";

export interface Place {
  document: string;
  version: string;
  place: number;
  /** Where the checked quote is. The words themselves could also stand somewhere else in the passage. */
  start: number;
  end: number;
  words: string;
}

/** The document itself, opened at the quote. */
export function DocumentReader({ reader, place, close }: { reader: Reader; place: Place; close: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const spot = useRef<HTMLElement>(null);
  const [doc, setDoc] = useState<DocumentText | null>(null);
  const [label, setLabel] = useState(place.version);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    dialog.current?.showModal();
    const loading = new AbortController();
    getDocument(reader, place.document, loading.signal)
      .then(setDoc)
      .catch((e: Error) => !loading.signal.aborted && setError(e.message));
    return () => loading.abort();
  }, [reader, place]);

  useEffect(() => {
    // Newer browsers return a promise here. React would call it as a function on closing, so it must not be returned.
    void spot.current?.scrollIntoView({ block: "center" });
  }, [doc, label]);

  const version = doc?.versions.find((v) => v.label === label);
  return (
    <dialog ref={dialog} onClose={close} onClick={(e) => e.target === dialog.current && dialog.current?.close()}>
      <div className="reader">
        <div className="bar">
          <h2>{doc?.title ?? "Opening the document"}</h2>
          <button type="button" onClick={() => dialog.current?.close()}>
            Close
          </button>
        </div>
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {doc && version && (
          <>
            <div className="facts">
              {doc.versions.length > 1 ? (
                <label>
                  Version{" "}
                  <select value={label} onChange={(e) => setLabel(e.target.value)}>
                    {doc.versions.map((v) => (
                      <option key={v.label} value={v.label}>
                        {v.label}: {v.status}
                      </option>
                    ))}
                  </select>
                </label>
              ) : (
                <span>{version.label}</span>
              )}
              <span>{standing(version)}</span>
              <span>{doc.source_name}</span>
              {doc.owner && <span>Owner: {doc.owner}</span>}
              {version.publisher_note && !standing(version).includes(version.publisher_note.replace(/\.$/, "")) && (
                <span>{version.publisher_note}</span>
              )}
              {doc.synthetic && <span>Invented for this demonstration</span>}
              {doc.url?.startsWith("https://") && (
                <a href={doc.url} target="_blank" rel="noreferrer">
                  Open the original page
                </a>
              )}
              {doc.licence && <span>{doc.licence}</span>}
            </div>
            {/* Can be reached by keyboard, so it can also be scrolled by keyboard */}
            <div className="text" role="region" aria-label="Text of the document" tabIndex={0}>
              {version.passages.map((p, i) => {
                const here = label === place.version && p.place === place.place;
                const [before, words, after] = here ? cut(p.text, place.start, place.end) : ["", "", ""];
                return (
                  <section key={p.place} className={here ? "here" : undefined}>
                    {p.heading && p.heading !== version.passages[i - 1]?.heading && <h3>{p.heading}</h3>}
                    <p>
                      {/* A document that changed since the answer was made gets no mark at all */}
                      {here && words === place.words ? (
                        <>
                          {before}
                          <mark ref={spot} className="st">
                            {words}
                          </mark>
                          {after}
                        </>
                      ) : (
                        p.text
                      )}
                    </p>
                  </section>
                );
              })}
            </div>
          </>
        )}
      </div>
    </dialog>
  );
}
