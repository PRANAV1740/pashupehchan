/**
 * Every English UI string must exist in all nine languages (first-pass
 * translations are allowed; English fallback is not counted as "available").
 */
import { describe, expect, it } from "vitest";
import { dictionaries, en, LANGS } from "./strings";

const KEYS = Object.keys(en);

describe("UI translation completeness", () => {
  for (const { code } of LANGS) {
    if (code === "en") continue;
    it(`${code} has every key`, () => {
      const dict = dictionaries[code] as Record<string, string | undefined>;
      const missing = KEYS.filter((k) => !dict[k]);
      expect(missing).toEqual([]);
    });
  }

  it("placeholders match English in every language", () => {
    const ph = (s: string) => [...new Set([...s.matchAll(/\{(\w+)\}/g)].map((m) => m[1]))].sort().join(",");
    const bad: string[] = [];
    for (const { code } of LANGS) {
      const dict = dictionaries[code] as Record<string, string | undefined>;
      for (const k of KEYS) {
        const v = dict[k];
        if (v && ph(v) !== ph((en as Record<string, string>)[k])) bad.push(`${code}:${k}`);
      }
    }
    expect(bad).toEqual([]);
  });
});
