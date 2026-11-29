/**
 * Structured extraction from a spoken (or typed) transcript.
 *
 * Returns the event type, vaccine, date and what still needs the farmer's
 * clarification. It never decides on the farmer's behalf:
 *  - a NEGATED mention ("no fever", "बुखार नहीं है") is never turned into an event;
 *  - several different event types, an ambiguous day word (Hindi/Punjabi "कल" =
 *    yesterday OR tomorrow), or an uncertain tone ("शायद") produce a clarification;
 *  - the result is shown on a check screen and saved only after explicit confirmation.
 */
import type { Lang } from "../i18n";
import { lexiconsFor, type Lexicon, type LogType, type VaccineKey } from "./lexicon";

export type DateKind = "today" | "yesterday" | "dayBefore" | "daysAgo" | "ambiguous" | "none";
export type Clarification = "type" | "vaccine" | "date" | "negated" | "uncertain";

export interface Extraction {
  type: LogType | null;
  typeCandidates: LogType[];
  vaccine: VaccineKey | null;
  date: { kind: DateKind; daysAgo: number | null };
  negated: LogType[];
  uncertain: boolean;
  clarifications: Clarification[];
}

// Clause boundaries: negation never reaches across these.
const BOUNDARY = /[,.;!?।|]|\s(?:and|but|or|और|लेकिन|पर|मगर|आणि|पण|અને|પણ|ਅਤੇ|ਪਰ|এবং|কিন্তু|மற்றும்|ஆனால்|మరియు|కానీ|ಮತ್ತು|ಆದರೆ)\s/;
const WINDOW = 22;

function clauseAround(text: string, start: number, end: number): { before: string; after: string } {
  let before = text.slice(Math.max(0, start - WINDOW), start);
  const parts = before.split(BOUNDARY);
  before = parts[parts.length - 1] ?? "";
  let after = text.slice(end, end + WINDOW);
  after = after.split(BOUNDARY)[0] ?? "";
  return { before, after };
}

function findAll(text: string, word: string): number[] {
  const out: number[] = [];
  const w = word.toLowerCase();
  if (!w.trim()) return out;
  let i = text.indexOf(w);
  while (i !== -1) {
    out.push(i);
    i = text.indexOf(w, i + 1);
  }
  return out;
}

function hasAny(text: string, words: string[]): boolean {
  return words.some((w) => w && text.includes(w.toLowerCase()));
}

/** Is the keyword at [start,end) negated within its own clause? */
function isNegated(text: string, start: number, end: number, word: string, lex: Lexicon[]): boolean {
  // Keywords that already contain a negation ("not eating", "खा नहीं") describe a symptom, not a denial.
  if (lex.some((l) => [...l.negAfter, ...l.negBefore].some((n) => n.trim() && word.includes(n.trim())))) return false;
  const { before, after } = clauseAround(text, start, end);
  return lex.some(
    (l) =>
      l.negAfter.some((n) => n.trim() && after.includes(n)) ||
      l.negBefore.some((n) => n.trim() && (before.includes(n) || before.endsWith(n.trim())))
  );
}

export function extract(transcript: string, lang: Lang): Extraction {
  const text = ` ${transcript.toLowerCase().replace(/\s+/g, " ").trim()} `;
  const lex = lexiconsFor(lang);

  const found = new Set<LogType>();
  const negated = new Set<LogType>();
  for (const l of lex) {
    for (const [type, words] of Object.entries(l.types) as [Exclude<LogType, "note">, string[]][]) {
      for (const w of words) {
        for (const at of findAll(text, w)) {
          if (isNegated(text, at, at + w.length, w.toLowerCase(), lex)) negated.add(type);
          else found.add(type);
        }
      }
    }
  }

  // Vaccine names imply a vaccination; more than one named vaccine is ambiguous.
  const vaccines = new Set<VaccineKey>();
  for (const l of lex) {
    for (const [key, words] of Object.entries(l.vaccines) as [VaccineKey, string[]][]) {
      for (const w of words) {
        for (const at of findAll(text, w)) {
          if (!isNegated(text, at, at + w.length, w.toLowerCase(), lex)) vaccines.add(key);
        }
      }
    }
  }
  if (vaccines.size > 0) {
    found.add("vaccination");
    negated.delete("vaccination");
  }
  for (const t of found) negated.delete(t);

  const typeCandidates = [...found];
  const type = typeCandidates.length === 1 ? typeCandidates[0] : null;
  const vaccine = vaccines.size === 1 ? [...vaccines][0] : null;

  // Dates.
  let date: Extraction["date"] = { kind: "none", daysAgo: null };
  const digits = /(\d{1,2})\s*/g;
  const daysAgoWords = lex.flatMap((l) => l.daysAgo);
  for (const m of text.matchAll(digits)) {
    const rest = text.slice((m.index ?? 0) + m[0].length);
    if (daysAgoWords.some((w) => rest.startsWith(w.toLowerCase()))) {
      date = { kind: "daysAgo", daysAgo: Number(m[1]) };
      break;
    }
  }
  if (date.kind === "none") {
    const past = hasAny(text, lex.flatMap((l) => l.pastMarkers));
    if (hasAny(text, lex.flatMap((l) => l.dayBefore))) date = { kind: past || lang !== "hi" ? "dayBefore" : "ambiguous", daysAgo: 2 };
    else if (hasAny(text, lex.flatMap((l) => l.yesterday))) date = { kind: "yesterday", daysAgo: 1 };
    else if (hasAny(text, lex.flatMap((l) => l.ambiguousDay))) date = past ? { kind: "yesterday", daysAgo: 1 } : { kind: "ambiguous", daysAgo: null };
    else if (hasAny(text, lex.flatMap((l) => l.today))) date = { kind: "today", daysAgo: 0 };
  }

  const uncertain = hasAny(text, lex.flatMap((l) => l.uncertain));

  const clarifications: Clarification[] = [];
  if (typeCandidates.length > 1) clarifications.push("type");
  if (typeCandidates.length === 0 && negated.size > 0) clarifications.push("negated");
  if (type === "vaccination" && vaccine === null) clarifications.push("vaccine");
  if (date.kind === "ambiguous") clarifications.push("date");
  if (uncertain) clarifications.push("uncertain");

  return { type, typeCandidates, vaccine, date, negated: [...negated], uncertain, clarifications };
}
