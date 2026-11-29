/**
 * What has ACTUALLY been tested per language (keep in sync with
 * docs/voice-capability-matrix.md). Statuses only move forward with evidence:
 *   untested -> unit-tested (automated fixtures) -> device-tested -> native-reviewed
 * The UI uses `speech` to warn the farmer when voice in their language is unproven.
 */
import type { Lang } from "../i18n";

export type Status = "untested" | "unit-tested" | "device-tested" | "native-reviewed";

export interface Capability {
  uiTranslation: Status; // strings exist for every screen; first pass, native review pending
  speechInput: Status;   // the phone/browser accepts and transcribes this language
  extraction: Status;    // extract.ts fixtures (incl. negation, dates, vaccines)
  endToEnd: Status;      // speak -> check screen -> saved event, on a real device
}

const BASE: Capability = { uiTranslation: "unit-tested", speechInput: "untested", extraction: "unit-tested", endToEnd: "untested" };

export const CAPABILITY: Record<Lang, Capability> = {
  en: { ...BASE },
  hi: { ...BASE },
  mr: { ...BASE },
  gu: { ...BASE },
  pa: { ...BASE },
  bn: { ...BASE },
  ta: { ...BASE },
  te: { ...BASE },
  kn: { ...BASE },
};

export function voiceProven(lang: Lang): boolean {
  const c = CAPABILITY[lang];
  return c.speechInput !== "untested" && c.endToEnd !== "untested";
}
