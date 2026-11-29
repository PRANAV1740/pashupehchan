"""Suggest triage symptom keys from the farmer's own words.

Deterministic keyword matching with simple negation handling. The output is a
SUGGESTION shown to the farmer, who must tap to confirm each one; it is stored
separately from farmer-reported facts and never feeds triage by itself.

Coverage is deliberately small and is NOT a claim of language support. See
docs/voice-capability-matrix.md for what has actually been tested.
"""
from __future__ import annotations

import re

LEXICON: dict[str, list[str]] = {
    "cantStand": ["can't stand", "cannot stand", "not standing", "lying down", "उठ नहीं", "खड़ी नहीं", "बैठ गई"],
    "bloat": ["bloat", "swollen belly", "पेट फूल", "अफारा"],
    "breathing": ["breathing", "breathless", "सांस", "साँस", "हांफ"],
    "bleeding": ["bleeding", "blood", "खून"],
    "calving": ["calving", "delivery", "बच्चा फँस", "ब्यांत"],
    "notEating": ["not eating", "stopped eating", "won't eat", "खाना छोड़", "खा नहीं रही", "चारा नहीं"],
    "eatingLess": ["eating less", "less feed", "कम खा"],
    "lame": ["limp", "lame", "swelling", "लंगड़", "सूजन"],
    "looseDung": ["loose dung", "diarrh", "दस्त", "पतला गोबर"],
    "lessMilk": ["less milk", "milk down", "दूध कम"],
    "dull": ["dull", "weak", "low energy", "सुस्त", "कमजोर"],
}

# Words that negate a nearby keyword ("no bleeding", "खून नहीं").
NEGATIONS = ["no ", "not ", "never ", "without ", "नहीं", "ना ", "मत "]
_WINDOW = 18  # characters either side of the keyword


# Negation never crosses a clause boundary ("not eating AND limping": limping stands).
_BOUNDARY = re.compile(r"[,.;!?।]|\b(?:and|but|or)\b|\s(?:और|लेकिन|पर|मगर|या)\s")


def _clause_before(text: str, start: int) -> str:
    seg = text[max(0, start - _WINDOW):start]
    cuts = [m.end() for m in _BOUNDARY.finditer(seg)]
    return seg[cuts[-1]:] if cuts else seg


def _clause_after(text: str, end: int) -> str:
    seg = text[end:end + _WINDOW]
    m = _BOUNDARY.search(seg)
    return seg[: m.start()] if m else seg


def _negated(text: str, start: int, end: int, keyword: str) -> bool:
    if any(n.strip() in keyword for n in NEGATIONS):
        return False  # the keyword itself carries the negation ("not eating")
    before, after = _clause_before(text, start), _clause_after(text, end)
    return (
        any(n in before for n in ("no ", "not ", "never ", "without ", "नहीं", "मत "))
        or any(n in after for n in ("नहीं", " ना", "नही"))
    )


def suggest_symptoms(text: str) -> dict:
    t = f" {text.lower()} "
    found, negated = [], []
    for key, words in LEXICON.items():
        for w in words:
            for m in re.finditer(re.escape(w.lower()), t):
                if _negated(t, m.start(), m.end(), w.lower()):
                    negated.append(key)
                else:
                    found.append(key)
    found = [k for k in dict.fromkeys(found)]
    negated = [k for k in dict.fromkeys(negated) if k not in found]
    return {"suggested": found, "negated": negated, "method": "keyword-v1"}
