import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api";
import BigButton from "../components/BigButton";
import { newClientId } from "../ids";
import { queueEvent } from "../offline/sync";
import { useI18n } from "../i18n";
import type { TKey } from "../i18n";
import type { VaccineKey } from "../types";
import { voiceProven } from "../voice/capability";
import { extract, type Extraction } from "../voice/extract";
import type { LogType } from "../voice/lexicon";
import { defaultSpeechAdapter } from "../voice/speechAdapter";

interface Props {
  animalId: string;
  animalName: string;
  species: string;
  onSaved: () => void;
  onToast: (msg: string) => void;
  /** Where to queue the event when there is no connection. */
  queueTo: { userId: string; householdId: string };
  /** Bounded offline mode: always queue on the phone. */
  offline?: boolean;
}

const TYPES: { type: LogType; emoji: string; key: TKey }[] = [
  { type: "vaccination", emoji: "💉", key: "event.vaccination" },
  { type: "deworming", emoji: "🪱", key: "event.deworming" },
  { type: "illness", emoji: "🤒", key: "event.illness" },
  { type: "breeding", emoji: "🐣", key: "event.breeding" },
  { type: "note", emoji: "📝", key: "event.note" },
];

// Mirrors the server's schedule; the server re-checks species applicability.
const VACCINES_BY_SPECIES: Record<string, VaccineKey[]> = { cattle: ["fmd", "hs", "bq"], buffalo: ["fmd", "hs"] };

function isoDaysAgo(n: number): string {
  const d = new Date();
  d.setDate(d.getDate() - n);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

/**
 * Log an event by voice OR by tapping. Speech is only a convenience: the
 * transcript is shown and editable, extracted fields are shown with any
 * clarification needed, and nothing is saved until the farmer confirms on the
 * check screen. Tap-only logging always works.
 */
export default function VoiceLogScreen({ animalId, animalName, species, onSaved, onToast, queueTo, offline }: Props) {
  const { t, lang } = useI18n();
  const [type, setType] = useState<LogType | null>(null);
  const [vaccine, setVaccine] = useState<VaccineKey | null | undefined>(undefined); // undefined = not chosen, null = not sure
  const [date, setDate] = useState(isoDaysAgo(0));
  const [transcript, setTranscript] = useState("");
  const [ext, setExt] = useState<Extraction | null>(null);
  const [dateResolved, setDateResolved] = useState(true);
  const [listening, setListening] = useState(false);
  const [hint, setHint] = useState<string | null>(null);
  const [step, setStep] = useState<"edit" | "check">("edit");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const clientIdRef = useRef(newClientId());
  const speech = defaultSpeechAdapter;
  const supported = speech.isAvailable();
  const vaccineChoices = VACCINES_BY_SPECIES[species] ?? VACCINES_BY_SPECIES.cattle;
  const ready = !!type && (type !== "vaccination" || vaccine !== undefined) && dateResolved;

  useEffect(() => () => speech.abort(), [speech]);

  function pickType(next: LogType) {
    setType(next);
    if (next !== "vaccination") setVaccine(undefined);
  }

  /** Apply what was understood from the words; every field stays editable. */
  function understand(text: string) {
    setTranscript(text);
    if (!text.trim()) {
      setExt(null);
      setDateResolved(true);
      return;
    }
    const e = extract(text, lang);
    setExt(e);
    if (e.type) pickType(e.type);
    if (e.vaccine && (e.type === "vaccination" || e.typeCandidates.includes("vaccination"))) setVaccine(e.vaccine);
    if (e.date.kind === "ambiguous") setDateResolved(false);
    else {
      setDateResolved(true);
      if (e.date.daysAgo !== null) setDate(isoDaysAgo(e.date.daysAgo));
    }
  }

  function startListening() {
    setHint(null);
    setListening(true);
    speech.start(lang, {
      onText: understand,
      onError: (kind) => {
        setHint(kind === "denied" || kind === "unavailable" ? t("voice.micDenied") : t("voice.noSpeech"));
        setListening(false);
      },
      onEnd: () => setListening(false),
    });
  }

  async function save() {
    if (!type) return;
    setSaving(true);
    setError(null);
    const note = transcript.trim();
    const input = {
      animal_id: animalId,
      type,
      vaccine: type === "vaccination" ? (vaccine ?? null) : null,
      note_text: note || null,
      source: note ? "voice" : "icon",
      occurred_on: date,
      payload: note ? { transcript: note, lang, extraction: "voice-extract-v1", clarifications: ext?.clarifications ?? [] } : null,
      client_id: clientIdRef.current,
    };
    // Keep it on the phone (same client_id => the later sync can never duplicate it).
    const keepOnPhone = async () => {
      await queueEvent({ userId: queueTo.userId, householdId: queueTo.householdId, animalName, payload: input });
      onToast(t("sync.queuedToast"));
      onSaved();
    };
    if (offline || (typeof navigator !== "undefined" && navigator.onLine === false)) {
      await keepOnPhone();
      return;
    }
    try {
      await api.createEvent(input);
      onToast(t("voice.savedToast"));
      onSaved();
    } catch (e) {
      if (!(e instanceof ApiError) || e.status === 0 || e.status >= 500) {
        await keepOnPhone(); // no connection / server down: queue instead of losing it
        return;
      }
      if (e.code === "vaccine_not_applicable") setError(t("voice.err.vaccine_not_applicable"));
      else setError(t("voice.saveFailed", { msg: e instanceof ApiError ? e.code : (e as Error).message }));
      setSaving(false);
    }
  }

  const typeLabel = TYPES.find((x) => x.type === type);
  const dateLabel = date === isoDaysAgo(0) ? `${t("voice.today")} · ${date}` : date === isoDaysAgo(1) ? `${t("voice.yesterday")} · ${date}` : date;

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
            <b>{dateLabel}</b>
          </div>
          {transcript && (
            <div className="summary-row">
              <span className="muted">{t("voice.heard")}</span>
              <span>“{transcript}”</span>
            </div>
          )}
        </div>
        {type === "vaccination" && vaccine === null && <div className="notice warn">{t("voice.generalNoteHint")}</div>}
        {ext?.uncertain && <div className="notice warn">{t("voice.clar.uncertain")}</div>}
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

      <div className="mic-area">
        {supported ? (
          <button className={`mic-btn ${listening ? "listening" : ""}`} onClick={listening ? () => speech.stop() : startListening} aria-label={t("voice.tapSpeak")}>
            🎙️
          </button>
        ) : (
          <div style={{ fontSize: 44 }}>🔇</div>
        )}
        <div className="muted center">{supported ? (listening ? t("voice.listening") : t("voice.tapSpeak")) : t("voice.notSupported")}</div>
        {supported && !voiceProven(lang) && <div className="muted center small">{t("voice.untested")}</div>}
        {hint && <div className="muted center">{hint}</div>}
      </div>

      {(transcript || supported) && (
        <>
          <label className="label">{t("voice.editLabel")}</label>
          <textarea className="input" rows={2} value={transcript} maxLength={500} onChange={(e) => understand(e.target.value)} />
        </>
      )}

      {ext && ext.clarifications.includes("type") && <div className="notice warn">{t("voice.clar.type")}</div>}
      {ext && ext.negated.length > 0 && (
        <div className="notice">{t("voice.clar.negated", { list: ext.negated.map((k) => t(`event.${k}` as TKey)).join(", ") })}</div>
      )}
      {ext?.uncertain && <div className="notice warn">{t("voice.clar.uncertain")}</div>}
      {!dateResolved && (
        <div className="card">
          <p style={{ marginTop: 0 }}>{t("voice.clar.date")}</p>
          <div className="seg">
            <button
              onClick={() => {
                setDate(isoDaysAgo(1));
                setDateResolved(true);
              }}
            >
              {t("voice.clar.dateYesterday")}
            </button>
            <button onClick={() => setHint(t("voice.notYet"))}>{t("voice.clar.dateFuture")}</button>
          </div>
        </div>
      )}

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
          <div className="section-title">{ext && ext.type === "vaccination" && !ext.vaccine ? t("voice.clar.vaccine") : t("voice.whichVaccine")}</div>
          <div className="chip-list">
            {vaccineChoices.map((v) => (
              <button key={v} className={`chip ${vaccine === v ? "active" : ""}`} onClick={() => setVaccine(v)}>
                {t(`vaccine.${v}` as TKey)}
                {ext?.vaccine === v ? ` · ${t("voice.fromWords")}` : ""}
              </button>
            ))}
            <button className={`chip ${vaccine === null ? "active" : ""}`} onClick={() => setVaccine(null)}>
              {t("voice.vaccineUnsure")}
            </button>
          </div>
        </>
      )}

      <div className="section-title">{t("voice.when")}</div>
      <div className="seg">
        <button className={date === isoDaysAgo(0) ? "active" : ""} onClick={() => { setDate(isoDaysAgo(0)); setDateResolved(true); }}>
          {t("voice.today")}
        </button>
        <button className={date === isoDaysAgo(1) ? "active" : ""} onClick={() => { setDate(isoDaysAgo(1)); setDateResolved(true); }}>
          {t("voice.yesterday")}
        </button>
      </div>
      <label className="label">{t("voice.otherDate")}</label>
      <input
        className="input"
        type="date"
        value={date}
        max={isoDaysAgo(0)}
        min={isoDaysAgo(365 * 3)}
        onChange={(e) => {
          if (e.target.value) {
            setDate(e.target.value);
            setDateResolved(true);
          }
        }}
      />

      <BigButton emoji="➡️" label={t("voice.next")} disabled={!ready} onClick={() => setStep("check")} />
    </div>
  );
}
