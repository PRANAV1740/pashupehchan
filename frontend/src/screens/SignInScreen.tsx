import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import BigButton from "../components/BigButton";
import { useI18n } from "../i18n";
import type { TKey } from "../i18n";
import type { DemoAccount, DemoOtp, SessionInfo } from "../types";

interface Props {
  expired: boolean;
  onSignedIn: (s: SessionInfo) => void;
}

type Tab = "signin" | "register" | "demo";

const KNOWN_ERRORS = new Set([
  "invalid_credentials",
  "locked",
  "invalid_phone",
  "pin_format",
  "pin_too_weak",
  "phone_taken",
  "pin_mismatch",
]);

/**
 * Two clearly separated paths:
 *  - Sign in / New account: the REAL phone + PIN sign-in.
 *  - Judge demo: a SIMULATED one-time code that only opens seeded demo data.
 */
export default function SignInScreen({ expired, onSignedIn }: Props) {
  const { t } = useI18n();
  const [tab, setTab] = useState<Tab>("signin");
  const [phone, setPhone] = useState("");
  const [pin, setPin] = useState("");
  const [pin2, setPin2] = useState("");
  const [name, setName] = useState("");
  const [hhName, setHhName] = useState("");
  const [village, setVillage] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [demoAccounts, setDemoAccounts] = useState<DemoAccount[] | null>(null);
  const [demoPick, setDemoPick] = useState<DemoAccount | null>(null);
  const [demoOtp, setDemoOtp] = useState<DemoOtp | null>(null);
  const [demoCode, setDemoCode] = useState("");

  useEffect(() => {
    setError(null);
    if (tab === "demo" && demoAccounts === null) {
      api.demoAccounts().then(setDemoAccounts).catch(() => setDemoAccounts([]));
    }
  }, [tab, demoAccounts]);

  function errText(e: unknown): string {
    if (e instanceof ApiError) {
      if (KNOWN_ERRORS.has(e.code)) return t(`signin.err.${e.code}` as TKey);
      if (e.code === "invalid_code") return t("demo.err.invalid_code");
      return t("signin.err.generic", { msg: e.code });
    }
    return t("signin.err.generic", { msg: (e as Error).message });
  }

  async function run(fn: () => Promise<SessionInfo>) {
    setBusy(true);
    setError(null);
    try {
      onSignedIn(await fn());
    } catch (e) {
      setError(errText(e));
      setBusy(false);
    }
  }

  function submitSignIn() {
    run(() => api.login(phone, pin));
  }

  function submitRegister() {
    if (pin !== pin2) {
      setError(t("signin.err.pin_mismatch"));
      return;
    }
    run(() => api.register({ name, phone, pin, household_name: hhName || undefined, village: village || undefined }));
  }

  async function pickDemo(a: DemoAccount) {
    setDemoPick(a);
    setDemoOtp(null);
    setDemoCode("");
    setBusy(true);
    setError(null);
    try {
      const otp = await api.demoRequestOtp(a.phone);
      setDemoOtp(otp);
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      {expired && <div className="notice warn">{t("signin.expired")}</div>}

      <div className="seg tabs" role="tablist">
        {(["signin", "register", "demo"] as Tab[]).map((k) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "active" : ""} onClick={() => setTab(k)}>
            {t(k === "signin" ? "signin.tabSignIn" : k === "register" ? "signin.tabRegister" : "signin.tabDemo")}
          </button>
        ))}
      </div>

      {tab !== "demo" && (
        <form
          className="card"
          onSubmit={(e) => {
            e.preventDefault();
            if (tab === "signin") submitSignIn();
            else submitRegister();
          }}
        >
          {tab === "register" && (
            <>
              <label className="label">{t("signin.name")}</label>
              <input className="input" value={name} onChange={(e) => setName(e.target.value)} autoComplete="name" required />
            </>
          )}
          <label className="label">{t("signin.phone")}</label>
          <input
            className="input"
            inputMode="tel"
            autoComplete="tel"
            placeholder={t("signin.phonePlaceholder")}
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            required
          />
          <label className="label">{t("signin.pin")}</label>
          <input
            className="input"
            type="password"
            inputMode="numeric"
            autoComplete={tab === "signin" ? "current-password" : "new-password"}
            maxLength={6}
            value={pin}
            onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
            required
          />
          {tab === "register" && (
            <>
              <label className="label">{t("signin.pinConfirm")}</label>
              <input
                className="input"
                type="password"
                inputMode="numeric"
                autoComplete="new-password"
                maxLength={6}
                value={pin2}
                onChange={(e) => setPin2(e.target.value.replace(/\D/g, ""))}
                required
              />
              <label className="label">{t("signin.householdName")}</label>
              <input className="input" value={hhName} onChange={(e) => setHhName(e.target.value)} />
              <label className="label">{t("signin.village")}</label>
              <input className="input" value={village} onChange={(e) => setVillage(e.target.value)} />
            </>
          )}
          {error && <p className="error-text">{error}</p>}
          <button className="bigbtn" type="submit" disabled={busy} style={{ marginTop: 14, marginBottom: 0 }}>
            {busy ? t("signin.working") : tab === "signin" ? t("signin.submit") : t("signin.create")}
          </button>
        </form>
      )}

      {tab === "demo" && (
        <div>
          <div className="notice demo">🧪 {t("demo.intro")}</div>
          {demoAccounts === null ? (
            <div className="spinner" />
          ) : demoAccounts.length === 0 ? (
            <div className="card center muted">{t("demo.none")}</div>
          ) : (
            <>
              <div className="section-title">{t("demo.pick")}</div>
              <div className="card" style={{ padding: 0 }}>
                {demoAccounts.map((a, i) => (
                  <button
                    key={a.phone}
                    className={`animal-row list-btn ${demoPick?.phone === a.phone ? "selected" : ""}`}
                    style={{ borderTop: i ? "1px solid var(--line)" : "none" }}
                    onClick={() => pickDemo(a)}
                    disabled={busy}
                    aria-label={`${a.name}: ${a.description}`}
                  >
                    <div className="avatar">🧪</div>
                    <div style={{ textAlign: "left" }}>
                      <div className="name">{a.name}</div>
                      <div className="meta">{a.description}</div>
                    </div>
                  </button>
                ))}
              </div>
            </>
          )}
          {demoPick && demoOtp && (
            <div className="card">
              <div className="muted">{t("demo.otpShown")}</div>
              <div className="otp-box" aria-label="simulated code">
                {demoOtp.otp}
              </div>
              <input
                className="input"
                inputMode="numeric"
                maxLength={6}
                aria-label={t("demo.otpShown")}
                value={demoCode}
                onChange={(e) => setDemoCode(e.target.value.replace(/\D/g, ""))}
                placeholder={demoOtp.otp}
              />
              <BigButton
                emoji="🧪"
                label={busy ? t("signin.working") : t("demo.verify")}
                disabled={busy || demoCode.length < 6}
                onClick={() => run(() => api.demoVerify(demoPick.phone, demoCode))}
              />
            </div>
          )}
          {error && <p className="error-text">{error}</p>}
        </div>
      )}
    </div>
  );
}
