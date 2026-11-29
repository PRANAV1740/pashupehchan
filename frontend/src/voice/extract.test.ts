/**
 * Phrase fixtures for the voice extractor. These are FIRST-PASS phrases written
 * without native-speaker review; they prove the extraction logic (negation,
 * dates, vaccines, uncertainty, code-switching), not real-world speech coverage.
 */
import { describe, expect, it } from "vitest";
import { extract } from "./extract";

describe("English + romanised Hindi", () => {
  it("named vaccine today", () => {
    const r = extract("she got the FMD vaccine today", "en");
    expect(r).toMatchObject({ type: "vaccination", vaccine: "fmd", date: { kind: "today" } });
    expect(r.clarifications).toEqual([]);
  });
  it("negation is never an event", () => {
    const r = extract("no fever, she is fine", "en");
    expect(r.type).toBeNull();
    expect(r.negated).toContain("illness");
    expect(r.clarifications).toContain("negated");
  });
  it("generic vaccination asks which vaccine", () => {
    const r = extract("vaccinated yesterday", "en");
    expect(r).toMatchObject({ type: "vaccination", vaccine: null, date: { kind: "yesterday" } });
    expect(r.clarifications).toContain("vaccine");
  });
  it("uncertainty is flagged", () => {
    const r = extract("maybe she is in heat", "en");
    expect(r.type).toBe("breeding");
    expect(r.clarifications).toContain("uncertain");
  });
  it("N days ago", () => {
    expect(extract("gave deworming tablet 3 days ago", "en")).toMatchObject({ type: "deworming", date: { kind: "daysAgo", daysAgo: 3 } });
  });
  it("two different events ask which one", () => {
    const r = extract("fever and she got a vaccine", "en");
    expect(r.type).toBeNull();
    expect(r.typeCandidates.sort()).toEqual(["illness", "vaccination"]);
    expect(r.clarifications).toContain("type");
  });
  it("no false positive inside other words", () => {
    expect(extract("she will be fine", "en").typeCandidates).toEqual([]);
  });
  it("romanised Hindi", () => {
    expect(extract("aaj teeka laga", "en")).toMatchObject({ type: "vaccination", date: { kind: "today" } });
    expect(extract("bukhar nahi hai", "en").negated).toContain("illness");
  });
});

describe("Hindi", () => {
  it("named vaccine today", () => {
    expect(extract("आज एफएमडी का टीका लगा", "hi")).toMatchObject({ type: "vaccination", vaccine: "fmd", date: { kind: "today" } });
  });
  it("negation", () => {
    const r = extract("बुखार नहीं है", "hi");
    expect(r.type).toBeNull();
    expect(r.negated).toContain("illness");
  });
  it("negated vaccination is not logged", () => {
    const r = extract("टीका नहीं लगा", "hi");
    expect(r.type).toBeNull();
    expect(r.negated).toContain("vaccination");
  });
  it("'kal' with past tense = yesterday", () => {
    expect(extract("कल टीका लगा था", "hi").date.kind).toBe("yesterday");
  });
  it("'kal' alone is ambiguous (yesterday or tomorrow) and asks", () => {
    const r = extract("कल टीका", "hi");
    expect(r.date.kind).toBe("ambiguous");
    expect(r.clarifications).toContain("date");
  });
  it("uncertainty", () => {
    const r = extract("शायद गाभिन है", "hi");
    expect(r.type).toBe("breeding");
    expect(r.uncertain).toBe(true);
  });
  it("vaccine name + days ago", () => {
    expect(extract("गलघोटू का टीका 2 दिन पहले लगा", "hi")).toMatchObject({ vaccine: "hs", date: { kind: "daysAgo", daysAgo: 2 } });
  });
  it("code-switching (English vaccine name in Devanagari sentence)", () => {
    expect(extract("आज FMD का टीका लगा", "hi")).toMatchObject({ type: "vaccination", vaccine: "fmd" });
  });
  it("a symptom that contains a negation word is still a symptom", () => {
    expect(extract("दो दिन से खा नहीं रही", "hi").type).toBe("illness");
  });
});

describe("Marathi", () => {
  it("named vaccine today", () => {
    expect(extract("आज लाळ्या खुरकूतची लस दिली", "mr")).toMatchObject({ type: "vaccination", vaccine: "fmd", date: { kind: "today" } });
  });
  it("negation", () => expect(extract("ताप नाही", "mr").negated).toContain("illness"));
  it("yesterday", () => expect(extract("काल लस दिली", "mr").date.kind).toBe("yesterday"));
});

describe("Gujarati", () => {
  it("named vaccine today", () => {
    expect(extract("આજે ખરવા મોવાસાની રસી આપી", "gu")).toMatchObject({ type: "vaccination", vaccine: "fmd", date: { kind: "today" } });
  });
  it("negation", () => expect(extract("તાવ નથી", "gu").negated).toContain("illness"));
});

describe("Punjabi", () => {
  it("'kallh' with past tense = yesterday", () => {
    expect(extract("ਕੱਲ੍ਹ ਟੀਕਾ ਲੱਗਾ ਸੀ", "pa")).toMatchObject({ type: "vaccination", date: { kind: "yesterday" } });
  });
  it("'kallh' alone is ambiguous", () => expect(extract("ਕੱਲ੍ਹ ਟੀਕਾ", "pa").date.kind).toBe("ambiguous"));
  it("negation", () => expect(extract("ਬੁਖਾਰ ਨਹੀਂ ਹੈ", "pa").negated).toContain("illness"));
});

describe("Bengali", () => {
  it("yesterday vaccination", () => {
    expect(extract("গতকাল টিকা দেওয়া হয়েছে", "bn")).toMatchObject({ type: "vaccination", date: { kind: "yesterday" } });
  });
  it("negation", () => expect(extract("জ্বর নেই", "bn").negated).toContain("illness"));
});

describe("Tamil", () => {
  it("yesterday named vaccine", () => {
    expect(extract("நேற்று கோமாரி தடுப்பூசி போட்டோம்", "ta")).toMatchObject({ type: "vaccination", vaccine: "fmd", date: { kind: "yesterday" } });
  });
  it("negation", () => expect(extract("காய்ச்சல் இல்லை", "ta").negated).toContain("illness"));
});

describe("Telugu", () => {
  it("yesterday named vaccine", () => {
    expect(extract("నిన్న గాలికుంటు టీకా వేశాం", "te")).toMatchObject({ type: "vaccination", vaccine: "fmd", date: { kind: "yesterday" } });
  });
  it("negation", () => expect(extract("జ్వరం లేదు", "te").negated).toContain("illness"));
});

describe("Kannada", () => {
  it("today named vaccine", () => {
    expect(extract("ಇಂದು ಕಾಲುಬಾಯಿ ಲಸಿಕೆ ಹಾಕಿದೆವು", "kn")).toMatchObject({ type: "vaccination", vaccine: "fmd", date: { kind: "today" } });
  });
  it("negation", () => expect(extract("ಜ್ವರ ಇಲ್ಲ", "kn").negated).toContain("illness"));
});
