// Made by scripts/make_types.py. Do not edit by hand.

export interface Answer {
  state: "answered" | "answered in part" | "not in the documents" | "passages only";
  why: "switched off" | "limit" | "unavailable" | "unusable" | "not checked" | "nothing passed the check" | null;
  on: string;
  lines: Line[];
  left_open: string;
  closest: Quote[];
  sources: Source[];
  disagreements: Disagreement[];
  notes: string[];
  investigation: "finished" | "steps" | "money" | "time" | "stopped" | null;
  trail: Done[];
  removed: Record<string, number>;
  second_check: "off" | "done";
  checked_on: string;
  milliseconds: number;
}

export interface Disagreement {
  state: "conflicting" | "outdated" | "not in force yet" | "different scope" | "unclear";
  reason: string;
  one: Quote;
  other: Quote;
}

export interface DocumentText {
  key: string;
  title: string;
  source_name: string;
  owner: string | null;
  url: string | null;
  licence: string | null;
  synthetic: boolean;
  versions: VersionText[];
}

export interface Done {
  did: string;
  asked: string;
  found: string;
}

export interface Limit {
  source: number;
  /** Null when the line stands in the quoted passage itself. */
  heading: string | null;
  text: string;
}

export interface Line {
  text: string;
  quotes: Quote[];
  standing: "current" | "replaced" | "not yet in force" | "draft" | "unknown";
  limits: Limit[];
}

export interface PassageText {
  place: number;
  heading: string;
  page: number | null;
  text: string;
}

export interface People {
  notice: string;
  people: Person[];
}

export interface Person {
  key: string;
  name: string;
  role: string;
  workspaces: WorkspaceName[];
}

export interface Quote {
  source: number;
  start: number;
  end: number;
  lead: string;
}

export interface Source {
  document: string;
  title: string;
  version: string;
  heading: string;
  page: number | null;
  place: number;
  text: string;
  source_name: string;
  authority: number;
  owner: string | null;
  url: string | null;
  licence: string | null;
  synthetic: boolean;
  published_on: string | null;
  file_changed_on: string | null;
  valid_from: string | null;
  valid_to: string | null;
  status: "current" | "replaced" | "not yet in force" | "draft" | "unknown";
  reason: string;
  publisher_note: string | null;
}

export interface SourceSummary {
  name: string;
  kind: string;
  authority: number;
  documents: number;
  checked_at: string | null;
}

export interface VersionText {
  label: string;
  status: "current" | "replaced" | "not yet in force" | "draft" | "unknown";
  reason: string;
  published_on: string | null;
  file_changed_on: string | null;
  valid_from: string | null;
  valid_to: string | null;
  publisher_note: string | null;
  passages: PassageText[];
}

export interface WorkspaceName {
  key: string;
  name: string;
}
