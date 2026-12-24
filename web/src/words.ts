import type { Answer, Limit, Line, Quote, Source, VersionText } from "./types";

/** Python counts whole characters and JavaScript counts halves of some, so the text is split into whole ones first. */
export function cut(text: string, start: number, end: number): [string, string, string] {
  const all = Array.from(text);
  return [all.slice(0, start).join(""), all.slice(start, end).join(""), all.slice(end).join("")];
}

/** What the server gives as context for a quote, with a gap when something between the two is left out. */
export function lead(text: string, quote: Quote): string {
  const flat = (t: string) => t.split(/\s+/).join(" ").trim();
  const before = flat(cut(text, quote.start, quote.end)[0]);
  if (!quote.lead) return before && "… ";
  return before.endsWith(flat(quote.lead)) ? `${quote.lead} ` : `${quote.lead} … `;
}

const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
export const longDate = (iso: string) => day.format(new Date(`${iso.slice(0, 10)}T00:00:00Z`));

type Dated = Pick<
  Source & VersionText,
  "status" | "reason" | "valid_from" | "valid_to" | "published_on" | "file_changed_on" | "publisher_note"
>;

/** The reason from the server, then the note that came with the document or its only date. */
export function standing(v: Dated): string {
  const more = [];
  if (!v.valid_from && !v.valid_to && v.publisher_note) more.push(v.publisher_note.replace(/\.?$/, "."));
  if (v.status === "unknown" && v.published_on) more.push(`It was published on ${longDate(v.published_on)}.`);
  else if (v.status === "unknown" && v.file_changed_on) more.push(`It was last changed on ${longDate(v.file_changed_on)}.`);
  return [v.reason, ...more].join(" ");
}

/** The day that the answer is about, as it stands at the end of a sentence. */
export const onDay = (answer: Answer) => (answer.on === answer.checked_on ? "today" : `on ${longDate(answer.on)}`);

export const OUTDATED = new Set(["replaced", "draft", "not yet in force"]);

/** What the reader has to know about a sentence whose source may not apply. The model that writes never says it. */
export function flag(line: Line, answer: Answer): string | null {
  if (line.standing === "unknown") return "The document does not say if this still applies";
  if (!OUTDATED.has(line.standing)) return null;
  const all = line.quotes.every((q) => OUTDATED.has(answer.sources[q.source]!.status));
  return `${all ? "From" : "Partly from"} a version that does not apply ${onDay(answer)}`;
}

/** What the reader has to know about a line that is not a checked sentence of the model. */
export function origin(line: Line): string | null {
  if (line.kind === "document") return "A written sentence did not pass the check. This is what its source says, word for word:";
  if (line.kind === "sum") return "Worked out by code from the figures in these sources:";
  return null;
}

/** Where a line stands that limits a sentence. */
export const where = (limit: Limit) =>
  limit.heading === null
    ? "The same passage also says:"
    : `The same document also says${limit.heading && `, under “${limit.heading}”`}:`;

export const DIFFERENCE: Record<Answer["disagreements"][number]["state"], string> = {
  conflicting: "The documents do not agree",
  outdated: "One of these is out of date",
  "not in force yet": "One of these does not apply yet",
  "different scope": "These are about different cases",
  unclear: "These differ, and it is not clear which one applies",
};

const CLOSEST = "These are the closest sentences in the documents. They may not answer the question.";
const WHY: Record<NonNullable<Answer["why"]>, string> = {
  "switched off": `Answer writing is switched off. ${CLOSEST}`,
  limit: `The budget for written answers is used up for now. ${CLOSEST}`,
  unavailable: `The writing model cannot be reached. ${CLOSEST}`,
  unusable: `The written answer could not be used. ${CLOSEST}`,
  "not checked": `An answer was written, but it could not be checked, so it is not shown. ${CLOSEST}`,
  "nothing passed the check":
    `An answer was written, but no sentence passed the check, so it is not shown. ${CLOSEST}`,
};

const count = (n: number, what: string) => `${n} ${what}${n === 1 ? "" : "s"}`;

export function message(answer: Answer): string | null {
  if (!answer.sources.length) return "This person cannot open any documents here, so there was nothing to search.";
  const instead = answer.lines.some((l) => l.kind === "document");
  if (answer.state === "answered in part") {
    const open = answer.left_open && ` Still open: “${answer.left_open}”.`;
    if (!Object.keys(answer.removed).length)
      return `The passages that were read answer only part of the question.${open || " What is missing was not named, so compare the answer with your question."}`;
    return `This answer is not complete, because some of it did not pass the check. The main point may be missing.${instead ? " Where the source of a removed sentence was found, its own words are shown." : ""}${open}`;
  }
  const text =
    answer.state === "not in the documents"
      ? "The passages that were read do not answer this question. These are the closest sentences in them."
      : instead
        ? "An answer was written, but no sentence passed the check, so it is not shown. These are the sentences of the documents that it was based on. They may not answer the question."
        : answer.why && WHY[answer.why];
  const documents = new Set(answer.sources.map((s) => s.document)).size;
  return text && `${text} This page rests on ${count(answer.sources.length, "passage")} from ${count(documents, "document")}.`;
}

const SUM = "a sum that code could not check";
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
  "a second check found something that was added": "a second check found something that the quote does not say",
  "a second check found a missing condition": "a second check found that it leaves out a condition",
  "a second check found another subject": "a second check found that the quote is about something else",
  "a second check found a wrong conclusion": "a second check found that it does not follow from the quote",
  "a second check did not confirm it": "a second check did not confirm it",
};

export function removed(answer: Answer): string[] {
  return Object.entries(answer.removed).map(([reason, n]) =>
    reason === SUM
      ? `${n} ${n === 1 ? "sum was" : "sums were"} left out: code could not check ${n === 1 ? "it" : "them"}.`
      : `${n} ${n === 1 ? "sentence was" : "sentences were"} removed: ${REMOVED[reason] ?? reason}.`,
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
  for (const quote of answer.disagreements.flatMap((d) => [d.one, d.other])) {
    const known = order.get(quote.source) ?? [];
    // The answer often quotes one side of a disagreement already
    if (!known.some((k) => k.start === quote.start && k.end === quote.end)) order.set(quote.source, [...known, quote]);
  }
  return [...order].map(([index, quotes], i) => ({ number: i + 1, source: answer.sources[index]!, quotes }));
}
