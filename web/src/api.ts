import type { Answer, DocumentText, People, SourceSummary } from "./types";

/** Who is reading, and in which workspace. The server decides what that person may see. */
export interface Reader {
  person: string;
  workspace: string;
}

async function call<T>(path: string, options?: RequestInit): Promise<T> {
  let reply: Response;
  try {
    reply = await fetch(`/api/${path}`, options);
  } catch (error) {
    if (options?.signal?.aborted) throw error;
    throw new Error("The server cannot be reached. Check your connection and try again.");
  }
  if (reply.ok) return reply.json() as Promise<T>;
  if (reply.status === 429 || reply.status === 503) {
    // Only the reason that Stet itself gives is shown. The host uses the same numbers when every place is taken.
    const { detail } = (await reply.json().catch(() => ({}))) as { detail?: string };
    throw new Error(detail ?? "The server is busy. Please try again in a moment.");
  }
  if (reply.status === 404) throw new Error("There is nothing here that this person can open.");
  if (reply.status === 422) throw new Error("Write a question of 3 to 300 characters, on one line.");
  throw new Error("Something went wrong on the server. Please try again.");
}

const as = (reader: Reader) => new URLSearchParams({ ...reader }).toString();

export const getPeople = () => call<People>("people");
export const getSources = (reader: Reader, signal: AbortSignal) =>
  call<SourceSummary[]>(`sources?${as(reader)}`, { signal });
export const getDocument = (reader: Reader, key: string, signal: AbortSignal) =>
  call<DocumentText>(`documents/${key.split("/").map(encodeURIComponent).join("/")}?${as(reader)}`, { signal });
export const ask = (reader: Reader, question: string, signal: AbortSignal) =>
  call<Answer>("ask", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ ...reader, question }),
    signal,
  });
