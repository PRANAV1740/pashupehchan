"""Deterministic triage rules (no AI). The agent may call ``evaluate`` but can
never set or override a triage level itself."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

RULES_PATH = Path(__file__).resolve().parent / "rules_v1.json"
SEVERITY_RANK = {"green": 0, "amber": 1, "red": 2}


@lru_cache
def rules() -> dict:
    return json.loads(RULES_PATH.read_text(encoding="utf-8"))


def symptom_keys() -> set[str]:
    return {s["key"] for s in rules()["symptoms"]}


@dataclass
class TriageResult:
    level: str
    rule_version: str
    vet_review: str
    reasons: list[dict] = field(default_factory=list)  # [{rule, detail, level}]

    def as_dict(self) -> dict:
        return {"level": self.level, "rule_version": self.rule_version, "vet_review": self.vet_review, "reasons": self.reasons}


def questions_needed(symptoms: list[str], answers: dict[str, str]) -> list[dict]:
    """Clarification questions still unanswered for these reported symptoms.
    None are asked when a red flag is already reported: answers could only raise
    the level, so asking first would only delay urgent help."""
    r = rules()
    sev = {s["key"]: s["severity"] for s in r["symptoms"]}
    if any(sev.get(s) == r.get("skip_questions_if_any_symptom_is") for s in symptoms):
        return []
    out = []
    for q in r["questions"]:
        if q["key"] in answers:
            continue
        if set(q.get("ask_unless_symptom", [])) & set(symptoms):
            continue
        out.append({"key": q["key"], "options": q["options"]})
    return out


def validate_answers(answers: dict[str, str]) -> None:
    known = {q["key"]: set(q["options"]) for q in rules()["questions"]}
    for k, v in answers.items():
        if k not in known or v not in known[k]:
            raise ValueError(f"invalid_answer:{k}")


def evaluate(symptoms: list[str], answers: dict[str, str]) -> TriageResult:
    r = rules()
    sev = {s["key"]: s["severity"] for s in r["symptoms"]}
    unknown = set(symptoms) - set(sev)
    if unknown:
        raise ValueError(f"unknown_symptoms:{','.join(sorted(unknown))}")
    level, reasons = "green", []
    for s in symptoms:
        reasons.append({"rule": "symptom", "detail": s, "level": sev[s]})
        if SEVERITY_RANK[sev[s]] > SEVERITY_RANK[level]:
            level = sev[s]
    for esc in r["escalations"]:
        if all(answers.get(k) == v for k, v in esc["when_answer"].items()) and (
            "when_level" not in esc or esc["when_level"] == level
        ):
            reasons.append({"rule": esc["id"], "detail": esc["when_answer"], "level": esc["level"]})
            if SEVERITY_RANK[esc["level"]] > SEVERITY_RANK[level]:
                level = esc["level"]
    if not reasons:
        reasons.append({"rule": "no_red_flags", "detail": None, "level": "green"})
    return TriageResult(level=level, rule_version=r["version"], vet_review=r["vet_review"], reasons=reasons)
