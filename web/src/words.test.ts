import { describe, expect, it } from "vitest";
import type { Answer, Source } from "./types";
import { cut, flag, lead, message, onDay, origin, proofs, removed, standing, where } from "./words";

const none = { valid_from: null, valid_to: null, published_on: null, file_changed_on: null, publisher_note: null };
const answer = (part: Partial<Answer>): Answer => ({
  state: "answered",
  why: null,
  lines: [],
  left_open: "",
  on: "2026-12-22",
  closest: [],
  disagreements: [],
  notes: [],
  investigation: null,
  trail: [],
  second_check: "off",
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

describe("what stands in front of a quote", () => {
  const text = "You must not:\n- run. They fall.\nRules\n- They must sign.";
  const at = (words: string, before: string) => lead(text, { source: 0, start: text.indexOf(words), end: text.length, lead: before });
  it("runs on when nothing is left out, whatever the line breaks", () => {
    expect(at("Rules", "- run. They fall.")).toBe("- run. They fall. ");
  });
  it("shows a gap when something is left out", () => {
    expect(at("- They must", "You must not:")).toBe("You must not: … ");
    expect(at("They fall", "")).toBe("… ");
    expect(at("You must", "")).toBe("");
  });
});

describe("a line that limits a sentence", () => {
  it("does not call another passage the same one when it has no heading", () => {
    expect(where({ source: 0, heading: "", text: "" })).toBe("The same document also says:");
  });

  it("says where it stands", () => {
    expect(where({ source: 0, heading: null, text: "Only for staff." })).toBe("The same passage also says:");
    expect(where({ source: 0, heading: "Rules > Scope", text: "Only for staff." })).toBe(
      "The same document also says, under “Rules > Scope”:",
    );
  });
});

describe("standing", () => {
  const reason = "The server says why.";
  it("repeats the reason of the server when there are dates", () => {
    expect(standing({ ...none, reason, status: "current", valid_from: "2026-02-02", publisher_note: "A note" })).toBe(reason);
  });
  it("adds the note that says who marked it", () => {
    const wiki = { ...none, reason, status: "replaced" as const, file_changed_on: "2024-05-01", publisher_note: "Replaced by a later edit" };
    expect(standing(wiki)).toBe("The server says why. Replaced by a later edit.");
  });
  it("adds the only date when it is not known whether it applies", () => {
    expect(standing({ ...none, reason, status: "unknown", file_changed_on: "2024-05-01" })).toBe(
      "The server says why. It was last changed on 1 May 2024.",
    );
    expect(standing({ ...none, reason, status: "unknown" })).toBe(reason);
  });
});

describe("the day of the answer", () => {
  it("is named when it is not today", () => {
    expect(onDay(answer({}))).toBe("today");
    expect(onDay(answer({ on: "2025-03-01" }))).toBe("on 1 March 2025");
  });
});

describe("what the page says about a sentence whose source may not apply", () => {
  const states = ["current", "unknown", "replaced", "draft", "not yet in force"] as const;
  const sources = states.map((status) => ({ status })) as Source[];
  const line = (...n: number[]) => ({ text: "", kind: "written" as const, quotes: n.map(q), standing: states[Math.max(...n)]!, limits: [], asked: [] });
  it("covers every standing but current", () => {
    expect(flag(line(0), answer({ sources }))).toBeNull();
    expect(flag(line(1), answer({ sources }))).toBe("The document does not say if this still applies");
    for (const n of [2, 3, 4]) expect(flag(line(n), answer({ sources }))).toBe("From a version that does not apply today");
  });
  it("says when only a part of the proof is old, and names the day", () => {
    expect(flag(line(0, 2), answer({ sources, on: "2025-03-01" }))).toBe("Partly from a version that does not apply on 1 March 2025");
  });
});

describe("proofs", () => {
  it("numbers the sources in reading order and shows each sentence once", () => {
    const lines = [
      { kind: "written" as const, text: "1", quotes: [q(2), q(0)], standing: "current" as const, limits: [], asked: [] },
      { kind: "written" as const, text: "2", quotes: [q(2)], standing: "current" as const, limits: [], asked: [] },
    ];
    expect(proofs(answer({ lines })).map((p) => [p.number, p.source.title, p.quotes.length])).toEqual([
      [1, "C", 1],
      [2, "A", 1],
    ]);
  });
  it("gives both sides of a disagreement a number, and no sentence twice", () => {
    const lines = [{ kind: "written" as const, text: "1", quotes: [q(1)], standing: "current" as const, limits: [], asked: [] }];
    const disagreements = [{ state: "conflicting" as const, reason: "", one: q(1), other: q(2) }];
    expect(proofs(answer({ lines, disagreements })).map((p) => [p.number, p.source.title, p.quotes.length])).toEqual([
      [1, "B", 1],
      [2, "C", 1],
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
  it("always says that something is missing, and never that the words of a document are an answer", () => {
    const written = { kind: "written" as const, text: "1", quotes: [q(0)], standing: "current" as const, limits: [], asked: [] };
    const source = { ...written, kind: "document" as const };
    const part = (more: Partial<Answer>) => message(answer({ state: "answered in part", ...more }));
    expect(part({ lines: [written] })).toContain("What is missing was not named");
    expect(part({ lines: [written], removed: { "no quote": 1 } })).toContain("The main point may be missing.");
    expect(part({ lines: [source, written], removed: { "no quote": 1 } })).toMatch(/main point may be missing.*its own words are shown/);
    const why = "nothing passed the check" as const;
    const nothing = message(answer({ state: "passages only", why, lines: [source] }));
    expect(nothing).toContain("no sentence passed the check");
    expect(nothing).not.toContain("closest");
    expect(origin(written)).toBeNull();
    expect(origin(source)).toContain("word for word");
    expect(origin({ ...written, kind: "sum" })).toContain("Worked out by code");
  });
  it("says what was read and what stays open", () => {
    const sources = [{ document: "a" }, { document: "a" }, { document: "b" }] as Source[];
    expect(message(answer({ state: "not in the documents", sources }))).toContain("This page rests on 3 passages from 2 documents.");
    expect(message(answer({ state: "passages only", why: "limit", sources: sources.slice(0, 1) }))).toContain(
      "This page rests on 1 passage from 1 document.",
    );
    expect(message(answer({ state: "answered in part", left_open: "who signs them", sources }))).toContain(
      "Still open: “who signs them”.",
    );
  });
  it("explains each removed sentence", () => {
    expect(removed(answer({ removed: { "quote not found": 1, "no quote": 2 } }))).toEqual([
      "1 sentence was removed: the quote is not in the document.",
      "2 sentences were removed: there was no quote.",
    ]);
    expect(removed(answer({ removed: { "a sum that code could not check": 1 } }))).toEqual([
      "1 sum was left out: code could not check it.",
    ]);
  });
});
