import { useEffect, useState } from "react";
import { getSources, type Reader } from "./api";
import type { SourceSummary } from "./types";
import { longDate } from "./words";

const STRENGTH = ["", "Strongest", "Strong", "Medium", "Weak", "Weakest"];

export function Sources({ reader, name }: { reader: Reader; name: string }) {
  const [rows, setRows] = useState<SourceSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    const loading = new AbortController();
    setRows(null);
    setError(null);
    getSources(reader, loading.signal)
      .then((found) => !loading.signal.aborted && setRows(found))
      .catch((e: Error) => !loading.signal.aborted && setError(e.message));
    return () => loading.abort();
  }, [reader]);
  if (error)
    return (
      <p className="error" role="alert">
        {error}
      </p>
    );
  return (
    <section className="sources">
      <h1>What {name} can open</h1>
      <p>Only documents that this person may read are counted. Others are never mentioned.</p>
      {rows?.length === 0 && <p>This person cannot open any documents here.</p>}
      {rows && rows.length > 0 && (
        <table>
          <thead>
            <tr>
              <th>Source</th>
              <th>Documents</th>
              <th>How strong it is</th>
              <th>Last loaded</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name}>
                <td>{r.name}</td>
                <td className="num">{r.documents}</td>
                <td>{STRENGTH[r.authority]}</td>
                <td>{r.checked_at ? longDate(r.checked_at) : "Not yet"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
