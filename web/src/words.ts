import type { Answer, Quote, Source, VersionText } from "./types";

/** Python counts whole characters and JavaScript counts halves of some, so the text is split into whole ones first. */
export function cut(text: string, start: number, end: number): [string, string, string] {
  const all = Array.from(text);
  return [all.slice(0, start).join(""), all.slice(start, end).join(""), all.slice(end).join("")];
}

const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
export const longDate = (iso: string) => day.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));

type Dated = Pick<Source & VersionText, "status" | "valid_from" | "valid_to" | "published_on">;

/** What the dates and the publisher say about a version. It never says more than the document does. */
export function standing(v: Dated): string {
  switch (v.status) {
    case "current":
      return v.valid_from ? `In force since ${longDate(v.valid_from)}` : "Listed as current by its publisher";
    case "replaced":
      return v.valid_to ? `Ended on ${longDate(v.valid_to)}` : "Listed as out of date by its publisher";
    case "not yet in force":
      return v.valid_from ? `Starts on ${longDate(v.valid_from)}` : "Not yet in force";
    case "draft":
      return "Draft, not approved";
    default:
      return v.published_on
        ? `Published on ${longDate(v.published_on)}. It does not say if it still applies`
        : "It gives no date";
  }
}

const WHY: Record<NonNullable<Answer["why"]>, string> = {
  "switched off": "Answer writing is switched off. These are the closest sentences in the documents.",
  limit: "The budget for written answers is used up for now. These are the closest sentences in the documents.",
  unavailable: "The writing model cannot be reached. These are the closest sentences in the documents.",
  unusable: "The written answer could not be used. These are the closest sentences in the documents.",
  "nothing passed the check":
    "An answer was written, but no sentence passed the check, so it is not shown. These are the closest sentences in the documents.",
};

export function message(answer: Answer): string | null {
  if (answer.state === "answered in part")
    return Object.keys(answer.removed).length
      ? "This answer is not complete, because some of it did not pass the check."
      : "The passages that were read answer only part of the question.";
  if (answer.state === "not in the documents")
    return "The passages that were read do not answer this question. These are the closest sentences in them.";
  return answer.why && WHY[answer.why];
}

const REMOVED: Record<string, string> = {
  "no quote": "there was no quote",
  "quote not found": "the quote is not in the document",
  "number not in the quote": "a number is not in the quote",
  "verdict not in the quote": "no document gives that verdict",
  "a 'not' that is not in the quote": "it says \"not\" and the quote does not",
  "a 'not' in the quote is missing": "the quote says \"not\" and the sentence does not",
  "more than one sentence": "it was more than one sentence with one quote",
};

export function removed(answer: Answer): string[] {
  return Object.entries(answer.removed).map(
    ([reason, n]) => `${n} ${n === 1 ? "sentence was" : "sentences were"} removed: ${REMOVED[reason] ?? reason}.`,
  );
}

export interface Proof {
  number: number;
  source: Source;
  quotes: Quote[];
}

/** Every source that is quoted, numbered in the order in which the reader meets it. */
export function proofs(answer: Answer): Proof[] {
  const order = new Map<number, Quote[]>();
  for (const quote of [...answer.lines.flatMap((l) => l.quotes), ...answer.closest]) {
    order.set(quote.source, [...(order.get(quote.source) ?? []), quote]);
  }
  return [...order].map(([index, quotes], i) => ({ number: i + 1, source: answer.sources[index]!, quotes }));
}
