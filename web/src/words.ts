import type { Answer, Quote, Source, VersionText } from "./types";

/** Python counts whole characters and JavaScript counts halves of some, so the text is split into whole ones first. */
export function cut(text: string, start: number, end: number): [string, string, string] {
  const all = Array.from(text);
  return [all.slice(0, start).join(""), all.slice(start, end).join(""), all.slice(end).join("")];
}

const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
export const longDate = (iso: string) => day.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));

type Dated = Pick<
  Source & VersionText,
  "status" | "valid_from" | "valid_to" | "published_on" | "file_changed_on" | "publisher_note"
>;

/** What the dates say about a version, or else the note that came with it. It never says more than these do. */
export function standing(v: Dated): string {
  switch (v.status) {
    case "current":
      return v.valid_from ? `In force since ${longDate(v.valid_from)}` : (v.publisher_note ?? "Marked as current");
    case "replaced":
      return v.valid_to ? `Ended on ${longDate(v.valid_to)}` : (v.publisher_note ?? "Marked as out of date");
    case "not yet in force":
      return v.valid_from ? `Starts on ${longDate(v.valid_from)}` : "Not yet in force";
    case "draft":
      return "Draft, not approved";
    default:
      if (v.published_on) return `Published on ${longDate(v.published_on)}. It does not say if it still applies`;
      if (v.file_changed_on) return `Last changed on ${longDate(v.file_changed_on)}. It does not say if it still applies`;
      return "It gives no date";
  }
}

const CLOSEST = "These are the closest sentences in the documents. They may not answer the question.";
const WHY: Record<NonNullable<Answer["why"]>, string> = {
  "switched off": `Answer writing is switched off. ${CLOSEST}`,
  limit: `The budget for written answers is used up for now. ${CLOSEST}`,
  unavailable: `The writing model cannot be reached. ${CLOSEST}`,
  unusable: `The written answer could not be used. ${CLOSEST}`,
  "nothing passed the check":
    `An answer was written, but no sentence passed the check, so it is not shown. ${CLOSEST}`,
};

export function message(answer: Answer): string | null {
  if (!answer.sources.length) return "This person cannot open any documents here, so there was nothing to search.";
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
  "a limit or a duty is turned round": "it turns a limit or a duty in the quote round",
  "numbers are exchanged": "it gives a number in the quote to something else",
  "two things are exchanged": "it exchanges two things in the quote",
  "wider than the quote": "it says more than the quote does",
  "a plan is told as done": "it tells a plan in the quote as something that has happened",
  "a possibility is told as certain": "it is certain about something that the quote only calls possible",
  "a conclusion that is not in the quote": "it draws a conclusion that the quote does not give",
  "a word in the quote is exchanged": "it puts something else in the place of a word in the quote",
  "a condition in the quote is missing": "it leaves out a condition in the quote",
  "not about the quote": "the quote is about something else",
  "name not in the quote": "a name is not in the quote or the title",
  "letters or links that are not allowed": "it had letters or a link that do not belong there",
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
