import { useRef, useState } from "react";
import { api, ApiError } from "../api";
import BigButton from "../components/BigButton";
import { newClientId } from "../ids";
import { useI18n } from "../i18n";
import type { TKey } from "../i18n";
import { computeLevel, HELPLINE, SYMPTOMS } from "../triageRules";
import type { Animal, HealthCase } from "../types";

interface Props {
  animals: Animal[];
  animalId?: string;
  identity?: { method: "nose_match" | "nose_review"; similarity: number; confirmed: boolean };
  isDemo: boolean;
  onCreated: (c: HealthCase) => void;
}

/**
 * Step 1 of a health case: pick the animal, tap the signs, optionally describe in
 * your own words. A red-flag sign shows the helpline IMMEDIATELY (local rules),
 * before anything is sent.
 */
export default function CaseReportScreen({ animals, animalId, identity, isDemo, onCreated }: Props) {
  const { t } = useI18n();
  const [chosenId, setChosenId] = useState<string | null>(animalId ?? (animals.length === 1 ? animals[0].id : null));
  const [selected, setSelected] = useState<string[]>([]);
  const [text, setText] = useState("");
  const [suggested, setSuggested] = useState<string[]>([]);
  const [negated, setNegated] = useState<string[]>([]);
  const [failDrill, setFailDrill] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const keyRef = useRef(newClientId()); // one key per report: a resend never duplicates the case

  const animal = animals.find((a) => a.id === chosenId) ?? null;
  const localLevel = computeLevel(selected);

  function toggle(key: string) {
    setSelected((s) => (s.includes(key) ? s.filter((k) => k !== key) : [...s, key]));
  }

  async function suggest() {
    if (!text.trim()) return;
    try {
      const r = await api.suggestSymptoms(text.trim());
      setSuggested(r.suggested.filter((k) => !selected.includes(k)));
      setNegated(r.negated);
    } catch {
      /* suggestions are optional */
    }
  }

  async function send() {
    if (!animal) return;
    setBusy(true);
    setError(null);
    try {
      const c = await api.createCase({
        animal_id: animal.id,
        idempotency_key: keyRef.current,
        identity_method: identity?.method ?? "manual_select",
        identity_similarity: identity?.similarity ?? null,
        identity_confirmed: identity?.confirmed ?? false,
        symptoms: selected,
        text: text.trim() || null,
        simulate_routing_failure: isDemo && failDrill,
      });
      onCreated(c);
    } catch (e) {
      setError(t("signin.err.generic", { msg: e instanceof ApiError ? e.code : (e as Error).message }));
      setBusy(false);
    }
  }

  if (!chosenId) {
    return (
      <div>
        <div className="section-title" style={{ marginTop: 0 }}>
          {t("triage.choose")}
        </div>
        <div className="card" style={{ padding: 0 }}>
          {animals.map((a, i) => (
            <button
              key={a.id}
              className="animal-row list-btn"
              style={{ borderTop: i ? "1px solid var(--line)" : "none" }}
              onClick={() => setChosenId(a.id)}
            >
              <div className="avatar">{a.species === "buffalo" ? "🐃" : "🐄"}</div>
              <div className="name">{a.name}</div>
            </button>
          ))}
        </div>
      </div>
    );
  }

  return (
    <div>
      <div className="card">
        <b>{animal?.name}</b> — {t("triage.whatWrong")}
      </div>

      {localLevel === "red" && (
        <div className="result red" role="alert">
          <h2>🚨 {t("triage.red.head")}</h2>
          <p>{t("case.urgentNow")}</p>
          <a className="bigbtn danger" href={`tel:${HELPLINE}`}>
            <span className="emoji">📞</span> {t("triage.callVet")}
          </a>
        </div>
      )}

      <div className="type-grid">
        {SYMPTOMS.map((s) => (
          <button key={s.key} className={`type-btn ${selected.includes(s.key) ? "active" : ""}`} onClick={() => toggle(s.key)}>
            <span className="emoji">{s.emoji}</span>
            <span style={{ fontSize: 13, lineHeight: 1.2 }}>{t(s.labelKey)}</span>
          </button>
        ))}
      </div>

      <label className="label">{t("case.describe")}</label>
      <textarea className="input" rows={2} value={text} maxLength={1000} onChange={(e) => setText(e.target.value)} />
      {text.trim() && (
        <button className="done-btn" style={{ marginTop: 8 }} onClick={suggest}>
          {t("case.suggest")}
        </button>
      )}
      {suggested.length > 0 && (
        <div className="card suggest-box">
          <div className="muted">{t("case.suggested")}</div>
          <div className="chip-list" style={{ marginBottom: 0 }}>
            {suggested.map((k) => (
              <button
                key={k}
                className="chip"
                onClick={() => {
                  toggle(k);
                  setSuggested((s) => s.filter((x) => x !== k));
                }}
              >
                + {t(`symptom.${k}` as TKey)}
              </button>
            ))}
          </div>
        </div>
      )}
      {negated.length > 0 && (
        <p className="muted">{t("case.notSaid", { list: negated.map((k) => t(`symptom.${k}` as TKey)).join(", ") })}</p>
      )}

      {isDemo && (
        <label className="check-row demo-drill">
          <input type="checkbox" checked={failDrill} onChange={(e) => setFailDrill(e.target.checked)} />
          🧪 {t("case.demoFail")}
        </label>
      )}

      {error && <p className="error-text">{error}</p>}
      <BigButton
        emoji="➡️"
        label={busy ? t("case.working") : t("case.send")}
        disabled={busy || (selected.length === 0 && !text.trim())}
        onClick={send}
      />
      <p className="muted center">{t("triage.noDiagnosis")}</p>
    </div>
  );
}
