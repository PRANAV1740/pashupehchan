import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import BigButton from "../components/BigButton";
import { newClientId } from "../ids";
import { useI18n } from "../i18n";
import type { TKey } from "../i18n";
import type { VaccineKey } from "../types";
import { parseUtterance, speechLang, type EventType } from "../voiceParse";

interface Props {
  animalId: string;
  animalName: string;
  species: string;
  onSaved: () => void;
  onToast: (msg: string) => void;
}

type LogType = EventType | "deworming";

const TYPES: { type: LogType; emoji: string; key: TKey }[] = [
  { type: "vaccination", emoji: "💉", key: "event.vaccination" },
  { type: "deworming", emoji: "🪱", key: "event.deworming" },
  { type: "illness", emoji: "🤒", key: "event.illness" },
  { type: "breeding", emoji: "🐣", key: "event.breeding" },
  { type: "note", emoji: "📝", key: "event.note" },
];

// Mirrors the server's schedule (backend/app/reminders/engine.py); the server
// re-checks and rejects a vaccine that does not apply to the species.
const VACCINES_BY_SPECIES: Record<string, VaccineKey[]> = {
  cattle: ["fmd", "hs", "bq"],
  buffalo: ["fmd", "hs"],
};

function isoDay(deltaDays: number): string {
  const d = new Date();
  d.setDate(d.getDate() + deltaDays);
  const local = new Date(d.getTime() - d.getTimezoneOffset() * 60000);
  return local.toISOString().slice(0, 10);
}

export default function VoiceLogScreen({ animalId, animalName, species, onSaved, onToast }: Props) {
  const { t, lang } = useI18n();
  const [type, setType] = useState<LogType | null>(null);
  // undefined = not chosen yet; null = "not sure" (saved as a general note).
  const [vaccine, setVaccine] = useState<VaccineKey | null | undefined>(undefined);
  const [when, setWhen] = useState<"today" | "yesterday">("today");
  const [transcript, setTranscript] = useState("");
  const [listening, setListening] = useState(false);
  const [hint, setHint] = useState<string | null>(null);
  const [step, setStep] = useState<"edit" | "check">("edit");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const recRef = useRef<SpeechRecognitionLike | null>(null);
  // One id per form: a retry after a network failure is stored only once.
  const clientIdRef = useRef(newClientId());

  const SR = typeof window !== "undefined" ? window.SpeechRecognition ?? window.webkitSpeechRecognition : undefined;
  const supported = !!SR;
  const vaccineChoices = VACCINES_BY_SPECIES[species] ?? VACCINES_BY_SPECIES.cattle;
  const ready = !!type && (type !== "vaccination" || vaccine !== undefined);

  useEffect(() => () => recRef.current?.abort(), []);

  function pickType(next: LogType) {
    setType(next);
    if (next !== "vaccination") setVaccine(undefined);
  }

  function startListening() {
    if (!SR) return;
    setHint(null);
    const rec = new SR();
    recRef.current = rec;
    rec.lang = speechLang(lang);
    rec.interimResults = false;
    rec.maxAlternatives = 1;
    rec.continuous = false;
    rec.onresult = (e) => {
      const text = e.results?.[0]?.[0]?.transcript ?? "";
      if (!text) {
        setHint(t("voice.noSpeech"));
        return;
      }
      setTranscript(text);
      const parsed = parseUtterance(text, lang);
      if (parsed.type) pickType(parsed.type);
      setWhen(parsed.when);
    };
    rec.onerror = (ev) => {
      const denied = ev.error === "not-allowed" || ev.error === "service-not-allowed";
      setHint(denied ? t("voice.micDenied") : t("voice.noSpeech"));
      setListening(false);
    };
    rec.onend = () => setListening(false);
    try {
      rec.start();
      setListening(true);
    } catch {
      setHint(t("voice.micDenied"));
      setListening(false);
    }
  }

  function stopListening() {
    recRef.current?.stop();
    setListening(false);
  }

  async function save() {
    if (!type) return;
    setSaving(true);
    setError(null);
    const note = transcript.trim();
    try {
      await api.createEvent({
        animal_id: animalId,
        type,
        vaccine: type === "vaccination" ? (vaccine ?? null) : null,
        note_text: note || null,
        source: note ? "voice" : "icon",
        occurred_on: when === "today" ? isoDay(0) : isoDay(-1),
        payload: note ? { transcript: note, lang } : null,
        client_id: clientIdRef.current,
      });
      onToast(t("voice.savedToast"));
      onSaved();
    } catch (e) {
      if (e instanceof ApiError && e.code === "vaccine_not_applicable") setError(t("voice.err.vaccine_not_applicable"));
      else setError(t("voice.saveFailed", { msg: e instanceof ApiError ? e.code : (e as Error).message }));
      setSaving(false);
    }
  }

  const typeLabel = TYPES.find((x) => x.type === type);

  if (step === "check" && type) {
    return (
      <div>
        <div className="section-title" style={{ marginTop: 0 }}>
          {t("voice.checkTitle")}
        </div>
        <div className="card summary">
          <div className="summary-row">
            <span className="muted">{t("voice.fieldAnimal")}</span>
            <b>{animalName}</b>
          </div>
          <div className="summary-row">
            <span className="muted">{t("voice.fieldEvent")}</span>
            <b>
              {typeLabel?.emoji} {typeLabel && t(typeLabel.key)}
            </b>
          </div>
          {type === "vaccination" && (
            <div className="summary-row">
              <span className="muted">{t("voice.fieldVaccine")}</span>
              <b>{vaccine ? t(`vaccine.${vaccine}` as TKey) : t("voice.vaccineUnsure")}</b>
            </div>
          )}
          <div className="summary-row">
            <span className="muted">{t("voice.fieldDate")}</span>
            <b>{when === "today" ? `${t("voice.today")} · ${isoDay(0)}` : `${t("voice.yesterday")} · ${isoDay(-1)}`}</b>
          </div>
          {transcript && (
            <div className="summary-row">
              <span className="muted">{t("voice.heard")}</span>
              <span>“{transcript}”</span>
            </div>
          )}
        </div>
        {type === "vaccination" && vaccine === null && <div className="notice warn">{t("voice.generalNoteHint")}</div>}
        {error && <p className="error-text">{error}</p>}
        <BigButton emoji="✅" label={saving ? t("enrol.saving") : t("voice.confirm")} disabled={saving} onClick={save} />
        <BigButton label={t("voice.edit")} variant="ghost" disabled={saving} onClick={() => setStep("edit")} />
      </div>
    );
  }

  return (
    <div>
      <div className="card">
        <div className="animal-row" style={{ padding: 0 }}>
          <div className="avatar">{species === "buffalo" ? "🐃" : "🐄"}</div>
          <div>
            <div className="name">{animalName}</div>
            <div className="meta">{t("voice.title")}</div>
          </div>
        </div>
      </div>

      <div className="section-title" style={{ marginTop: 4 }}>
        {t("voice.pickType")}
      </div>
      <div className="type-grid">
        {TYPES.map((x) => (
          <button key={x.type} className={`type-btn ${type === x.type ? "active" : ""}`} onClick={() => pickType(x.type)}>
            <span className="emoji">{x.emoji}</span>
            {t(x.key)}
          </button>
        ))}
      </div>

      {type === "vaccination" && (
        <>
          <div className="section-title">{t("voice.whichVaccine")}</div>
          <div className="chip-list">
            {vaccineChoices.map((v) => (
              <button key={v} className={`chip ${vaccine === v ? "active" : ""}`} onClick={() => setVaccine(v)}>
                {t(`vaccine.${v}` as TKey)}
              </button>
            ))}
            <button className={`chip ${vaccine === null ? "active" : ""}`} onClick={() => setVaccine(null)}>
              {t("voice.vaccineUnsure")}
            </button>
          </div>
        </>
      )}

      <div className="mic-area">
        {supported ? (
          <button
            className={`mic-btn ${listening ? "listening" : ""}`}
            onClick={listening ? stopListening : startListening}
            aria-label={t("voice.tapSpeak")}
          >
            🎙️
          </button>
        ) : (
          <div style={{ fontSize: 44 }}>🔇</div>
        )}
        <div className="muted center">
          {supported ? (listening ? t("voice.listening") : t("voice.tapSpeak")) : t("voice.notSupported")}
        </div>
        {supported && !transcript && !hint && (
          <div className="muted center" style={{ fontSize: 13 }}>
            {t("voice.examples")}
          </div>
        )}
        {hint && <div className="muted center">{hint}</div>}
        {transcript && (
          <div className="heard-box">
            <b>{t("voice.heard")}:</b> “{transcript}”
          </div>
        )}
      </div>

      <div className="section-title">{t("voice.when")}</div>
      <div className="seg">
        <button className={when === "today" ? "active" : ""} onClick={() => setWhen("today")}>
          {t("voice.today")}
        </button>
        <button className={when === "yesterday" ? "active" : ""} onClick={() => setWhen("yesterday")}>
          {t("voice.yesterday")}
        </button>
      </div>

      <BigButton emoji="➡️" label={t("voice.next")} disabled={!ready} onClick={() => setStep("check")} />
      {transcript && (
        <BigButton
          label={t("voice.again")}
          variant="ghost"
          onClick={() => {
            setTranscript("");
            setHint(null);
          }}
        />
      )}
    </div>
  );
}
