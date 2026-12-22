// Made by scripts/make_types.py. Do not edit by hand.

export interface Answer {
  state: "answered" | "answered in part" | "not in the documents" | "passages only";
  why: "switched off" | "limit" | "unavailable" | "unusable" | "nothing passed the check" | null;
  lines: Line[];
  closest: Quote[];
  sources: Source[];
  removed: Record<string, number>;
  checked_on: string;
  saved: boolean;
  milliseconds: number;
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

export interface Line {
  text: string;
  quotes: Quote[];
  standing: "current" | "replaced" | "not yet in force" | "draft" | "unknown";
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
