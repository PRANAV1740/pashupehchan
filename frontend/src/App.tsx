import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError, setUnauthorizedHandler } from "./api";
import { clearToken, getSavedHousehold, getToken, saveHousehold, setToken } from "./auth/session";
import type { Animal, HouseholdAccess, Me, Reminder, SessionInfo } from "./types";
import { useI18n } from "./i18n";
import LanguageSheet from "./components/LanguageSheet";
import AccountSheet from "./components/AccountSheet";
import BigButton from "./components/BigButton";
import Home from "./screens/Home";
import EnrolScreen from "./screens/EnrolScreen";
import IdentifyScreen from "./screens/IdentifyScreen";
import AnimalScreen from "./screens/AnimalScreen";
import VoiceLogScreen from "./screens/VoiceLogScreen";
import RemindersScreen from "./screens/RemindersScreen";
import CaseReportScreen from "./screens/CaseReportScreen";
import CaseScreen from "./screens/CaseScreen";
import SignInScreen from "./screens/SignInScreen";
import ConsentScreen from "./screens/ConsentScreen";

type Screen =
  | { name: "home" }
  | { name: "enrol" }
  | { name: "identify" }
  | { name: "animal"; animalId: string }
  | { name: "voice"; animalId: string }
  | { name: "reminders" }
  | { name: "caseNew"; animalId?: string; identity?: { method: "nose_match" | "nose_review"; similarity: number; confirmed: boolean } }
  | { name: "case"; caseId: string; animalId?: string }
  | { name: "consent" };

/** A case id in the URL hash lets a reload resume the same case. */
function caseFromHash(): string | null {
  const m = /case=([A-Za-z0-9]+)/.exec(window.location.hash);
  return m ? m[1] : null;
}

function setCaseHash(id: string | null): void {
  const url = id ? `#case=${id}` : window.location.pathname + window.location.search;
  window.history.replaceState(null, "", url);
}

type AuthState = "unknown" | "signedOut" | "expired" | "signedIn";

function pickHousehold(me: Me): HouseholdAccess | null {
  const saved = getSavedHousehold(me.user.id);
  return (
    me.households.find((h) => h.id === saved) ??
    me.households.find((h) => h.access_via === "member") ??
    me.households[0] ??
    null
  );
}

export default function App() {
  const { t, chosen } = useI18n();
  const [me, setMe] = useState<Me | null>(null);
  const [auth, setAuth] = useState<AuthState>("unknown");
  const [household, setHousehold] = useState<HouseholdAccess | null>(null);
  const [denied, setDenied] = useState(false);
  const [animals, setAnimals] = useState<Animal[]>([]);
  const [reminders, setReminders] = useState<Reminder[]>([]);
  const [screen, setScreen] = useState<Screen>({ name: "home" });
  const [conn, setConn] = useState<"connecting" | "waking" | "online" | "offline">("connecting");
  const [embedder, setEmbedder] = useState<string>("");
  const [toast, setToast] = useState<string | null>(null);
  const [langOpen, setLangOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const connectingRef = useRef(false);

  const canEnrol = household?.access_via === "member";
  const canLogEvents = !!household?.write_scopes.includes("events");
  const canCompleteReminders = !!household?.write_scopes.includes("reminders");

  const showToast = useCallback((msg: string) => {
    setToast(msg);
    window.setTimeout(() => setToast(null), 2600);
  }, []);

  const signOutLocal = useCallback((expired: boolean) => {
    clearToken();
    setMe(null);
    setHousehold(null);
    setAnimals([]);
    setReminders([]);
    setScreen({ name: "home" });
    setAuth(expired ? "expired" : "signedOut");
  }, []);

  // Any signed-in request that comes back 401 ends the session everywhere.
  useEffect(() => {
    setUnauthorizedHandler(() => signOutLocal(true));
    return () => setUnauthorizedHandler(null);
  }, [signOutLocal]);

  const loadHousehold = useCallback(async (hh: HouseholdAccess) => {
    setDenied(false);
    try {
      const [a, r] = await Promise.all([
        api.listAnimals(hh.id),
        hh.scopes.includes("reminders") ? api.listReminders(hh.id) : Promise.resolve([] as Reminder[]),
      ]);
      setAnimals(a);
      setReminders(r);
    } catch (e) {
      if (e instanceof ApiError && e.status === 403) {
        setDenied(true);
        setAnimals([]);
        setReminders([]);
      } else {
        throw e;
      }
    }
  }, []);

  const refreshAnimals = useCallback(async () => {
    if (household) setAnimals(await api.listAnimals(household.id));
  }, [household]);

  const refreshReminders = useCallback(async () => {
    if (household?.scopes.includes("reminders")) setReminders(await api.listReminders(household.id));
  }, [household]);

  const selectHousehold = useCallback(
    async (hh: HouseholdAccess | null, user: Me["user"]) => {
      setHousehold(hh);
      const resume = caseFromHash();
      setScreen(resume ? { name: "case", caseId: resume } : { name: "home" });
      if (hh) {
        saveHousehold(user.id, hh.id);
        await loadHousehold(hh);
      }
    },
    [loadHousehold]
  );

  const loadMe = useCallback(async () => {
    const m = await api.me();
    setMe(m);
    setAuth("signedIn");
    await selectHousehold(pickHousehold(m), m.user);
  }, [selectHousehold]);

  const onReminderDone = useCallback(
    async (id: string) => {
      try {
        await api.markReminderDone(id);
      } catch (e) {
        showToast(t("reminders.failed", { msg: e instanceof ApiError ? e.code : String(e) }));
        return;
      }
      await refreshReminders();
      showToast(t("reminders.markedDone"));
    },
    [refreshReminders, showToast, t]
  );

  // Connect to the backend, retrying through a free-tier cold start (the server
  // can take ~30-60s to wake). Then restore the session, if any.
  const connect = useCallback(async () => {
    if (connectingRef.current) return;
    connectingRef.current = true;
    setConn("connecting");
    const deadline = Date.now() + 180_000;
    try {
      while (Date.now() < deadline) {
        try {
          const h = await api.health(45000);
          setEmbedder(h.embedder);
          setConn("online");
          if (getToken()) {
            try {
              await loadMe();
            } catch (e) {
              if (!(e instanceof ApiError && e.status === 401)) throw e;
              // 401 already handled by the global handler (expired session).
            }
          } else {
            setAuth("signedOut");
          }
          return;
        } catch {
          setConn("waking");
          await new Promise((r) => setTimeout(r, 2000));
        }
      }
      setConn("offline");
    } finally {
      connectingRef.current = false;
    }
  }, [loadMe]);

  useEffect(() => {
    connect();
  }, [connect]);

  async function onSignedIn(s: SessionInfo) {
    setToken(s.token);
    await loadMe();
  }

  async function signOut() {
    setAccountOpen(false);
    try {
      await api.logout();
    } catch {
      /* already invalid: clear locally anyway */
    }
    signOutLocal(false);
  }

  const go = useCallback((s: Screen) => {
    setCaseHash(s.name === "case" ? s.caseId : null);
    setScreen(s);
  }, []);

  const title =
    auth !== "signedIn"
      ? t("signin.title")
      : screen.name === "enrol"
        ? t("title.enrol")
        : screen.name === "identify"
          ? t("title.identify")
          : screen.name === "voice"
            ? t("voice.title")
            : screen.name === "reminders"
              ? t("reminders.title")
              : screen.name === "caseNew" || screen.name === "case"
                ? t("case.title")
                : screen.name === "consent"
                  ? t("consent.title")
                  : screen.name === "animal"
                    ? t("title.animal")
                    : "PashuPehchan";

  const readOnlyNote = household && household.access_via === "org";

  return (
    <div className="app">
      {me?.is_demo && <div className="demo-strip">🧪 {t("demo.banner")}</div>}
      <div className="topbar">
        {auth === "signedIn" && screen.name !== "home" ? (
          <button
            className="back"
            onClick={() =>
              go(
                (screen.name === "voice" || screen.name === "caseNew" || screen.name === "case") && screen.animalId
                  ? { name: "animal", animalId: screen.animalId }
                  : { name: "home" }
              )
            }
            aria-label={t("common.back")}
          >
            ‹
          </button>
        ) : (
          <button
            className="avatar avatar-btn"
            onClick={() => me && setAccountOpen(true)}
            aria-label={t("account.title")}
            disabled={!me}
          >
            {me ? "👤" : "🐃"}
          </button>
        )}
        <div>
          <div className="brand">{title}</div>
          <div className="sub">{auth === "signedIn" ? (household?.name ?? me?.user.name) : t("brandTagline")}</div>
        </div>
        <span className="pill-status">
          <span className={`dot ${conn === "online" ? "ok" : "off"}`} />
          {conn === "online" ? t("status.online") : t("status.offline")}
        </span>
        <button className="globe" onClick={() => setLangOpen(true)} aria-label={t("lang.change")}>
          🌐
        </button>
      </div>

      <div className="content">
        {conn === "connecting" || conn === "waking" ? (
          <div className="card center">
            <div className="spinner" />
            {conn === "waking" && <p className="muted">{t("offline.waking")}</p>}
          </div>
        ) : conn === "offline" ? (
          <div className="card center">
            <div style={{ fontSize: 40 }}>🔌</div>
            <h3>{t("offline.title")}</h3>
            <p className="muted">{t("offline.body")}</p>
            <BigButton emoji="🔄" label={t("offline.retry")} onClick={connect} />
          </div>
        ) : auth === "unknown" ? (
          <div className="spinner" />
        ) : auth !== "signedIn" ? (
          <SignInScreen expired={auth === "expired"} onSignedIn={onSignedIn} />
        ) : !household ? (
          <div className="card center">
            <div style={{ fontSize: 40 }}>🏠</div>
            <h3>{t("noHousehold.title")}</h3>
            <p className="muted">{t("noHousehold.body")}</p>
          </div>
        ) : denied ? (
          <div className="card center">
            <div style={{ fontSize: 40 }}>🔒</div>
            <h3>{t("access.denied")}</h3>
          </div>
        ) : (
          <>
            {readOnlyNote && screen.name === "home" && (
              <div className="notice">
                {household.write_scopes.length ? t("access.shared") : t("access.readOnly")} · {household.org_name}
              </div>
            )}
            {screen.name === "home" ? (
              <Home
                household={household}
                animals={animals}
                reminders={reminders}
                embedder={embedder}
                canEnrol={canEnrol}
                onIdentify={() => go({ name: "identify" })}
                onEnrol={() => go({ name: "enrol" })}
                onOpenAnimal={(id) => go({ name: "animal", animalId: id })}
                onOpenReminders={() => go({ name: "reminders" })}
                onOpenTriage={() => go({ name: "caseNew" })}
              />
            ) : screen.name === "enrol" ? (
              <EnrolScreen
                household={household}
                onDone={async () => {
                  await refreshAnimals();
                  await refreshReminders();
                  showToast(t("enrol.savedToast"));
                  go({ name: "home" });
                }}
                onOpenAnimal={async (id) => {
                  await refreshAnimals();
                  go({ name: "animal", animalId: id });
                }}
                onToast={showToast}
              />
            ) : screen.name === "identify" ? (
              <IdentifyScreen
                household={household}
                canEnrol={canEnrol}
                onOpenAnimal={(id) => go({ name: "animal", animalId: id })}
                onEnrolNew={() => go({ name: "enrol" })}
                onReport={(c) =>
                  go({ name: "caseNew", animalId: c.animalId, identity: { method: c.method, similarity: c.similarity, confirmed: true } })
                }
              />
            ) : screen.name === "voice" ? (
              <VoiceLogScreen
                animalId={screen.animalId}
                animalName={animals.find((a) => a.id === screen.animalId)?.name ?? t("common.animal")}
                species={animals.find((a) => a.id === screen.animalId)?.species ?? "cattle"}
                onSaved={async () => {
                  await refreshReminders();
                  go({ name: "animal", animalId: screen.animalId });
                }}
                onToast={showToast}
              />
            ) : screen.name === "reminders" ? (
              <RemindersScreen reminders={reminders} animals={animals} onDone={canCompleteReminders ? onReminderDone : undefined} />
            ) : screen.name === "caseNew" ? (
              <CaseReportScreen
                animals={animals}
                animalId={screen.animalId}
                identity={screen.identity}
                isDemo={!!me?.is_demo}
                onCreated={(c) => go({ name: "case", caseId: c.id, animalId: c.animal_id })}
              />
            ) : screen.name === "case" ? (
              <CaseScreen caseId={screen.caseId} household={household} onToast={showToast} onChanged={refreshReminders} />
            ) : screen.name === "consent" ? (
              <ConsentScreen household={household} onToast={showToast} />
            ) : (
              <AnimalScreen
                animal={animals.find((a) => a.id === screen.animalId) ?? null}
                animalId={screen.animalId}
                reminders={reminders}
                canLog={canLogEvents}
                onVoiceLog={() => go({ name: "voice", animalId: screen.animalId })}
                onReminderDone={canCompleteReminders ? onReminderDone : undefined}
                canReport={canEnrol}
                onReportProblem={() => go({ name: "caseNew", animalId: screen.animalId })}
                onOpenCase={(id) => go({ name: "case", caseId: id, animalId: screen.animalId })}
                showCases={household.scopes.includes("cases")}
              />
            )}
          </>
        )}
      </div>

      {toast && <div className="toast">{toast}</div>}
      {accountOpen && me && (
        <AccountSheet
          me={me}
          currentId={household?.id ?? null}
          onPick={(h) => selectHousehold(h, me.user)}
          onShare={() => {
            setAccountOpen(false);
            go({ name: "consent" });
          }}
          onSignOut={signOut}
          onClose={() => setAccountOpen(false)}
        />
      )}
      {(!chosen || langOpen) && <LanguageSheet dismissable={chosen} onClose={() => setLangOpen(false)} />}
    </div>
  );
}
