import { describe, expect, it } from "vitest";
import type { Answer, Source } from "./types";
import { cut, message, proofs, removed, standing } from "./words";

const none = { valid_from: null, valid_to: null, published_on: null, file_changed_on: null, publisher_note: null };
const answer = (part: Partial<Answer>): Answer => ({
  state: "answered",
  why: null,
  lines: [],
  closest: [],
  sources: [{ title: "A" }, { title: "B" }, { title: "C" }] as Source[],
  removed: {},
  checked_on: "2026-12-22",
  milliseconds: 1,
  ...part,
});
const q = (source: number) => ({ source, start: 0, end: 1, lead: "" });

describe("cut", () => {
  it("counts an emoji as one character, as the server does", () => {
    expect(cut("🙂🙂 pay in 60 days now", 3, 17)).toEqual(["🙂🙂 ", "pay in 60 days", " now"]);
  });
});

describe("standing", () => {
  it("uses the dates of the document first", () => {
    expect(standing({ ...none, status: "current", valid_from: "2026-02-02" })).toBe("In force since 2 February 2026");
    expect(standing({ ...none, status: "replaced", valid_to: "2023-12-31" })).toBe("Ended on 31 December 2023");
  });
  it("does not guess when the document gives nothing", () => {
    expect(standing({ ...none, status: "unknown" })).toBe("It gives no date");
    expect(standing({ ...none, status: "replaced" })).toBe("Marked as out of date");
  });
});

describe("where the standing comes from", () => {
  it("repeats the note that says who marked it, and claims nothing more", () => {
    const wiki = { ...none, status: "replaced" as const, file_changed_on: "2024-05-01", publisher_note: "Replaced by a later edit" };
    expect(standing(wiki)).toBe("Replaced by a later edit");
  });
  it("shows the date of the last change when it is the only date", () => {
    expect(standing({ ...none, status: "unknown", file_changed_on: "2024-05-01" })).toBe(
      "Last changed on 1 May 2024. It does not say if it still applies",
    );
  });
});

describe("proofs", () => {
  it("numbers the sources in reading order and lists each one once", () => {
    const lines = [
      { text: "1", quotes: [q(2), q(0)], standing: "current" as const },
      { text: "2", quotes: [q(2)], standing: "current" as const },
    ];
    expect(proofs(answer({ lines })).map((p) => [p.number, p.source.title, p.quotes.length])).toEqual([
      [1, "C", 2],
      [2, "A", 1],
    ]);
  });
});

describe("messages", () => {
  it("says why no answer was written", () => {
    expect(message(answer({ state: "passages only", why: "limit" }))).toContain("budget");
    expect(message(answer({}))).toBeNull();
  });
  it("does not promise that the closest sentences are an answer", () => {
    expect(message(answer({ state: "passages only", why: "switched off" }))).toContain("may not answer the question");
  });
  it("says so when this person can open nothing", () => {
    expect(message(answer({ state: "passages only", why: "switched off", sources: [] }))).toBe(
      "This person cannot open any documents here, so there was nothing to search.",
    );
  });
  it("speaks only about the passages that were read", () => {
    expect(message(answer({ state: "not in the documents" }))).toContain("passages that were read do not answer");
    expect(message(answer({ state: "answered in part" }))).toContain("passages that were read answer only part");
    expect(message(answer({ state: "answered in part", removed: { "no quote": 1 } }))).toContain("did not pass the check");
  });
  it("explains each removed sentence", () => {
    expect(removed(answer({ removed: { "quote not found": 1, "no quote": 2 } }))).toEqual([
      "1 sentence was removed: the quote is not in the document.",
      "2 sentences were removed: there was no quote.",
    ]);
  });
});
