import { useState } from "react";
import { api, ApiError } from "../api";
import type { Household, IdentifyResult, MatchCandidate } from "../types";
import BigButton from "../components/BigButton";
import Camera from "../components/Camera";
import { useT } from "../i18n";
import type { TKey } from "../i18n";

export interface IdentityChoice {
  animalId: string;
  method: "nose_match" | "nose_review";
  similarity: number;
}

interface Props {
  household: Household;
  canEnrol: boolean;
  onOpenAnimal: (id: string) => void;
  onReport: (choice: IdentityChoice) => void;
  onEnrolNew: () => void;
}

const DECISION_EMOJI: Record<string, string> = { match: "✅", review: "🤔", no_match: "❓", low_quality: "📷" };
const QUALITY_KEYS = new Set(["blurred", "too_dark", "too_bright"]);

/**
 * Identify from one nose photo. A person always confirms the animal before its
 * record opens (thresholds are not yet calibrated on real animals); uncertain
 * results offer a retake or a manual choice; "not found" never creates an animal
 * on its own.
 */
export default function IdentifyScreen({ household, canEnrol, onOpenAnimal, onReport, onEnrolNew }: Props) {
  const t = useT();
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<IdentifyResult | null>(null);
  const [probeUrl, setProbeUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [rejectedMatch, setRejectedMatch] = useState(false);

  async function run(blob: Blob, url: string) {
    setBusy(true);
    setError(null);
    setRejectedMatch(false);
    setProbeUrl(url);
    try {
      setResult(await api.identify(household.id, blob));
    } catch (e) {
      setError(e instanceof ApiError && e.code.startsWith("invalid_image") ? t("err.invalid_image") : t("identify.error"));
      setResult(null);
    } finally {
      setBusy(false);
    }
  }

  function reset() {
    setResult(null);
    setProbeUrl(null);
    setError(null);
    setRejectedMatch(false);
  }

  function pick(c: MatchCandidate, method: "nose_match" | "nose_review") {
    if (method === "nose_review" && !window.confirm(t("identify.confirmPick", { name: c.name }))) return;
    onOpenAnimal(c.animal_id);
  }

  function localizedMessage(r: IdentifyResult): string {
    if (r.decision === "low_quality") {
      const reason = r.quality.reason;
      const base = reason && QUALITY_KEYS.has(reason) ? t(`identify.quality.${reason}` as TKey) : t("identify.msg.low_quality");
      return `${base} ${t("identify.quality.retakeTips")}`;
    }
    if (r.decision === "match" && r.best) return `${t("identify.msg.match", { name: r.best.name })} ${t("identify.checkIt")}`;
    if (r.decision === "review") return t("identify.msg.review");
    return t("identify.msg.no_match");
  }

  if (busy) return <div className="spinner" />;

  if (error) {
    return (
      <div>
        <div className="result no_match">
          <div className="big-emoji">⚠️</div>
          <h2>{error}</h2>
        </div>
        <BigButton emoji="🔄" label={t("identify.again")} variant="secondary" onClick={reset} />
      </div>
    );
  }

  if (result) {
    const showManual = result.decision === "review" || rejectedMatch;
    const heading = result.decision === "match" && result.best ? result.best.name : t(`identify.decision.${result.decision}` as TKey);
    return (
      <div>
        {probeUrl && (
          <div className="camera-wrap" style={{ aspectRatio: "1 / 1", marginBottom: 14 }}>
            <img className="preview" src={probeUrl} alt="probe" />
          </div>
        )}
        <div className={`result ${result.decision}`}>
          <div className="big-emoji">{DECISION_EMOJI[result.decision]}</div>
          <h2>{heading}</h2>
          {result.best && <p className="sim">{t("identify.similarity", { percent: Math.round(result.best.similarity * 100) })}</p>}
          <p>{localizedMessage(result)}</p>
        </div>
        {result.thresholds !== "calibrated" && <p className="muted center">{t("identify.unvalidated")}</p>}
        {result.incompatible_prints > 0 && <div className="notice warn">{t("identify.incompatible", { n: result.incompatible_prints })}</div>}

        {result.decision === "match" && result.best && !rejectedMatch && (
          <>
            <BigButton emoji="📖" label={t("identify.openConfirmed", { name: result.best.name })} onClick={() => pick(result.best!, "nose_match")} />
            <BigButton
              emoji="🚑"
              label={t("identify.reportFor", { name: result.best.name })}
              variant="secondary"
              onClick={() => onReport({ animalId: result.best!.animal_id, method: "nose_match", similarity: result.best!.similarity })}
            />
            <BigButton label={t("identify.notThis")} variant="ghost" onClick={() => setRejectedMatch(true)} />
          </>
        )}

        {showManual && result.candidates.length > 0 && (
          <div className="card">
            <div className="section-title" style={{ marginTop: 0 }}>
              {t("identify.pickManually")}
            </div>
            {result.candidates.map((c) => (
              <button key={c.animal_id} className="animal-row list-btn" style={{ padding: "8px 0" }} onClick={() => pick(c, "nose_review")}>
                <div className="avatar">{c.species === "buffalo" ? "🐃" : "🐄"}</div>
                <div className="name">{t("identify.thisIs", { name: c.name })}</div>
                <span className="badge">{Math.round(c.similarity * 100)}</span>
              </button>
            ))}
          </div>
        )}

        {(result.decision === "no_match" || rejectedMatch) && canEnrol && (
          <BigButton emoji="➕" label={t("identify.enrolNew")} variant="secondary" onClick={onEnrolNew} />
        )}
        <BigButton emoji="🔄" label={t("identify.retake")} variant="secondary" onClick={reset} />
      </div>
    );
  }

  return (
    <div>
      <div className="card center">
        <p className="muted" style={{ margin: 0 }}>
          {t("identify.intro")}
        </p>
      </div>
      <Camera tip={t("identify.tip")} captureLabel={t("identify.capture")} onCapture={run} />
    </div>
  );
}
