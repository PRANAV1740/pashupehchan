import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api";
import BigButton from "../components/BigButton";
import { useI18n } from "../i18n";
import type { TKey } from "../i18n";
import type { Consent, HouseholdAccess, OrgPublic, Scope } from "../types";

interface Props {
  household: HouseholdAccess;
  onToast: (msg: string) => void;
}

const ALL_SCOPES: Scope[] = ["animals", "events", "reminders", "cases"];
const DURATIONS = [30, 90, 180, 365];

/** Grant, review and revoke a co-op's access to this household's records. */
export default function ConsentScreen({ household, onToast }: Props) {
  const { t } = useI18n();
  const [consents, setConsents] = useState<Consent[] | null>(null);
  const [code, setCode] = useState("");
  const [org, setOrg] = useState<OrgPublic | null>(null);
  const [scopes, setScopes] = useState<Scope[]>(["animals", "reminders"]);
  const [days, setDays] = useState(180);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isOwner = household.access_via === "member" && household.role === "owner";

  const load = useCallback(() => {
    api.listConsents(household.id).then(setConsents).catch(() => setConsents([]));
  }, [household.id]);

  useEffect(load, [load]);

  async function lookup() {
    setError(null);
    setOrg(null);
    try {
      setOrg(await api.lookupOrg(code.trim()));
    } catch (e) {
      setError(e instanceof ApiError && e.code === "org_not_found" ? t("consent.err.org_not_found") : t("signin.err.generic", { msg: String(e) }));
    }
  }

  async function grant() {
    if (!org || scopes.length === 0) return;
    setBusy(true);
    try {
      await api.grantConsent(household.id, code.trim(), scopes, days);
      onToast(t("consent.granted"));
      setOrg(null);
      setCode("");
      load();
    } catch (e) {
      setError(t("signin.err.generic", { msg: e instanceof ApiError ? e.code : String(e) }));
    } finally {
      setBusy(false);
    }
  }

  async function revoke(c: Consent) {
    if (!window.confirm(t("consent.revokeConfirm", { org: c.org_name }))) return;
    try {
      await api.revokeConsent(c.id);
      onToast(t("consent.revoked"));
      load();
    } catch (e) {
      onToast(t("signin.err.generic", { msg: e instanceof ApiError ? e.code : String(e) }));
    }
  }

  return (
    <div>
      <div className="card">
        <p className="muted" style={{ margin: 0 }}>
          {t("consent.intro")}
        </p>
      </div>

      {!isOwner && <div className="notice">{t("consent.ownerOnly")}</div>}

      {isOwner && (
        <div className="card">
          <label className="label">{t("consent.code")}</label>
          <div style={{ display: "flex", gap: 8 }}>
            <input className="input" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())} maxLength={12} />
            <button className="done-btn" onClick={lookup} disabled={code.trim().length < 4}>
              {t("consent.lookup")}
            </button>
          </div>
          {error && <p className="error-text">{error}</p>}
          {org && (
            <>
              <h3 style={{ marginBottom: 6 }}>{t("consent.willShare", { org: org.name })}</h3>
              <div className="label">{t("consent.scopes")}</div>
              {ALL_SCOPES.map((s) => (
                <label key={s} className="check-row">
                  <input
                    type="checkbox"
                    checked={scopes.includes(s)}
                    onChange={() => setScopes((cur) => (cur.includes(s) ? cur.filter((x) => x !== s) : [...cur, s]))}
                  />
                  {t(`scope.${s}` as TKey)}
                </label>
              ))}
              <div className="label">{t("consent.duration")}</div>
              <div className="seg">
                {DURATIONS.map((d) => (
                  <button key={d} className={days === d ? "active" : ""} onClick={() => setDays(d)}>
                    {t("consent.days", { n: d })}
                  </button>
                ))}
              </div>
              <BigButton emoji="🤝" label={t("consent.confirm")} disabled={busy || scopes.length === 0} onClick={grant} />
            </>
          )}
        </div>
      )}

      <div className="section-title">{t("consent.list")}</div>
      {consents === null ? (
        <div className="spinner" />
      ) : consents.length === 0 ? (
        <div className="card center muted">{t("consent.none")}</div>
      ) : (
        <div className="card" style={{ padding: 0 }}>
          {consents.map((c, i) => (
            <div key={c.id} className="reminder-row" style={{ borderTop: i ? "1px solid var(--line)" : "none" }}>
              <div style={{ flex: 1, minWidth: 0 }}>
                <div className="name" style={{ fontSize: 16 }}>
                  {c.org_name}
                </div>
                <div className="meta">
                  {t(`consent.status.${c.status}` as TKey)}
                  {c.status === "active" && c.expires_at ? ` · ${t("consent.until", { date: c.expires_at.slice(0, 10) })}` : ""}
                  {" · "}
                  {c.scopes.map((s) => t(`scope.${s}` as TKey)).join(", ")}
                </div>
              </div>
              {isOwner && c.status === "active" && (
                <button className="done-btn danger" onClick={() => revoke(c)}>
                  {t("consent.revoke")}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
