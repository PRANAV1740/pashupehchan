/**
 * Triage red-flag checklist — deterministic, offline, no AI.
 *
 * The rules come from triage/rules_v1.json, a byte-identical copy of the
 * server's backend/app/triage/rules_v1.json (a backend test enforces this). The
 * app computes the level locally ONLY to show urgent help immediately (even
 * offline); the server's rule engine is authoritative for the case. The app
 * never names a disease or a medicine.
 *
 * NOTE: these rules MUST be reviewed and signed off by a veterinarian before
 * field use (rules.vet_review is "pending").
 */
import type { TKey } from "./i18n";
import type { Level } from "./types";
import rules from "./triage/rules_v1.json";

export type { Level };

export interface Symptom {
  key: string;
  emoji: string;
  severity: Exclude<Level, "green">;
  labelKey: TKey;
}

const EMOJI: Record<string, string> = {
  cantStand: "🛑",
  bloat: "🎈",
  breathing: "😮‍💨",
  bleeding: "🩸",
  calving: "⚠️",
  notEating: "🚫",
  eatingLess: "🍽️",
  lame: "🦵",
  looseDung: "💩",
  lessMilk: "🥛",
  dull: "😔",
};

export const RULES = rules;

export const SYMPTOMS: Symptom[] = rules.symptoms.map((s) => ({
  key: s.key,
  emoji: EMOJI[s.key] ?? "•",
  severity: s.severity as Exclude<Level, "green">,
  labelKey: `symptom.${s.key}` as TKey,
}));

const SEVERITY_OF: Record<string, Exclude<Level, "green">> = Object.fromEntries(SYMPTOMS.map((s) => [s.key, s.severity]));

/** Worst selected sign wins; nothing selected => green (just watch). Local preview only. */
export function computeLevel(selected: string[]): Level {
  if (selected.some((k) => SEVERITY_OF[k] === "red")) return "red";
  if (selected.some((k) => SEVERITY_OF[k] === "amber")) return "amber";
  return "green";
}

// National 24x7 mobile veterinary helpline.
export const HELPLINE = rules.helpline;
