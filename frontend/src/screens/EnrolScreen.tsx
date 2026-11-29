import { useState } from "react";
import { api, ApiError } from "../api";
import type { Animal, Household, MatchCandidate, QualityReport } from "../types";
import BigButton from "../components/BigButton";
import Camera from "../components/Camera";
import { useT } from "../i18n";
import type { TKey } from "../i18n";

interface Props {
  household: Household;
  onDone: () => void;
  onOpenAnimal: (id: string) => void;
  onToast: (msg: string) => void;
}

const TARGET_SHOTS = 5;
const MIN_GOOD = 3;
const QUALITY_KEYS = new Set(["blurred", "too_dark", "too_bright"]);

interface Shot {
  blob: Blob;
  url: string;
}

/**
 * Guided enrolment: details → 5 framed nose photos (with progress) → a check that
 * this is not an animal already enrolled → save. Unclear photos are explained in
 * plain words and the family is asked for more until enough are clear.
 */
export default function EnrolScreen({ household, onDone, onOpenAnimal, onToast }: Props) {
  const t = useT();
  const [step, setStep] = useState<"details" | "capture">("details");
  const [name, setName] = useState("");
  const [species, setSpecies] = useState("cattle");
  const [ageYears, setAgeYears] = useState("");
  const [shots, setShots] = useState<Shot[]>([]);
  const [saving, setSaving] = useState(false);
  const [dupes, setDupes] = useState<MatchCandidate[] | null>(null);
  const [created, setCreated] = useState<Animal | null>(null); // set once the animal exists
  const [goodSoFar, setGoodSoFar] = useState(0);
  const [lastRejected, setLastRejected] = useState<QualityReport[]>([]);

  const needed = created ? Math.max(MIN_GOOD - goodSoFar, 1) : TARGET_SHOTS;

  function addShot(blob: Blob, url: string) {
    setShots((s) => (s.length >= needed ? s : [...s, { blob, url }]));
  }

  function reasonText(rs: QualityReport[]): string {
    const keys = [...new Set(rs.map((r) => r.reason ?? "unclear"))];
    return keys.map((k) => (QUALITY_KEYS.has(k) ? t(`identify.quality.${k}` as TKey) : k)).join(" ");
  }

  async function upload(animal: Animal, confirmNew: boolean) {
    const res = await api.enrol(animal.id, shots.map((s) => s.blob), confirmNew);
    const total = goodSoFar + res.accepted_shots;
    setGoodSoFar(total);
    setShots([]);
    setLastRejected(res.rejected);
    if (total >= MIN_GOOD) {
      if (res.rejected.length) onToast(t("enrol.someRejected", { ok: res.accepted_shots, bad: res.rejected.length }));
      onDone();
    } else {
      setCreated(animal); // stay here and ask for more photos for THIS animal
      setSaving(false);
    }
  }

  async function save(confirmNew = false) {
    setSaving(true);
    try {
      if (created) {
        await upload(created, true);
        return;
      }
      if (!confirmNew) {
        // Before creating anything: does this look like an animal already enrolled here?
        const check = await api.duplicateCheck(household.id, shots.map((s) => s.blob));
        if (check.candidates.length) {
          setDupes(check.candidates);
          setSaving(false);
          return;
        }
      }
      const animal = await api.createAnimal({
        household_id: household.id,
        name: name.trim() || t("enrol.unnamed"),
        species,
        approx_age_months: ageYears ? Math.round(parseFloat(ageYears) * 12) : null,
      });
      await upload(animal, true);
    } catch (e) {
      const code = e instanceof ApiError ? e.code : (e as Error).message;
      onToast(code.startsWith("invalid_image") ? t("err.invalid_image") : t("enrol.saveFailed", { msg: code }));
      setSaving(false);
    }
  }

  if (dupes) {
    const top = dupes[0];
    return (
      <div>
        <div className="card">
          <h3 style={{ marginTop: 0 }}>{t("enrol.dupTitle", { name: top.name, pct: Math.round(top.similarity * 100) })}</h3>
          <p>{t("enrol.dupQ")}</p>
        </div>
        <BigButton emoji="📖" label={t("enrol.dupSame", { name: top.name })} onClick={() => onOpenAnimal(top.animal_id)} />
        <BigButton
          emoji="➕"
          label={t("enrol.dupDifferent")}
          variant="secondary"
          disabled={saving}
          onClick={() => {
            setDupes(null);
            save(true);
          }}
        />
      </div>
    );
  }

  if (step === "details") {
    return (
      <div>
        <div className="card">
          <label className="label">{t("enrol.nameLabel")}</label>
          <input className="input" value={name} onChange={(e) => setName(e.target.value)} placeholder={t("enrol.namePlaceholder")} />

          <label className="label">{t("enrol.speciesLabel")}</label>
          <select className="input" value={species} onChange={(e) => setSpecies(e.target.value)}>
            <option value="cattle">🐄 {t("species.cattle")}</option>
            <option value="buffalo">🐃 {t("species.buffalo")}</option>
          </select>

          <label className="label">{t("enrol.ageLabel")}</label>
          <input
            className="input"
            type="number"
            inputMode="decimal"
            value={ageYears}
            onChange={(e) => setAgeYears(e.target.value)}
            placeholder={t("enrol.agePlaceholder")}
          />
        </div>
        <BigButton emoji="📸" label={t("enrol.next")} onClick={() => setStep("capture")} />
      </div>
    );
  }

  const displayName = name.trim() || t("enrol.newAnimal");

  return (
    <div>
      {created ? (
        <div className="notice warn">
          {t("enrol.needMore", { n: goodSoFar, k: needed })}
          {lastRejected.length > 0 && <div className="meta">{reasonText(lastRejected)}</div>}
        </div>
      ) : (
        <div className="card">
          <b>{t("enrol.tipsTitle")}</b>
          <ul className="tips">
            <li>{t("enrol.tip1")}</li>
            <li>{t("enrol.tip2")}</li>
            <li>{t("enrol.tip3")}</li>
            <li>{t("enrol.tip4")}</li>
          </ul>
          {t("enrol.captureIntro", { name: displayName, total: TARGET_SHOTS })}
        </div>
      )}
      <div className="shots">
        {Array.from({ length: needed }).map((_, i) =>
          shots[i] ? (
            <img key={i} className="thumb" src={shots[i].url} alt={`shot ${i + 1}`} />
          ) : (
            <div key={i} className="slot">
              {i + 1}
            </div>
          )
        )}
      </div>

      {shots.length < needed ? (
        <Camera
          tip={t("enrol.captureTip", { k: shots.length + 1, total: needed })}
          captureLabel={t("camera.capture")}
          onCapture={addShot}
        />
      ) : (
        <div className="card center">
          <div style={{ fontSize: 36 }}>✅</div>
          <p>{t("enrol.allDone")}</p>
        </div>
      )}

      <BigButton
        emoji="💾"
        label={saving ? t("enrol.saving") : created ? t("enrol.addMore") : t("enrol.save", { n: shots.length, total: TARGET_SHOTS })}
        disabled={saving || shots.length === 0}
        onClick={() => save(false)}
      />
      {shots.length > 0 && !saving && (
        <BigButton label={t("enrol.removeLast")} variant="ghost" onClick={() => setShots((s) => s.slice(0, -1))} />
      )}
    </div>
  );
}
