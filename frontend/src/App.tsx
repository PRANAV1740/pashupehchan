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
import OfflineHome from "./screens/OfflineHome";
import OrgDashboard from "./screens/OrgDashboard";
import OrgCaseScreen from "./screens/OrgCaseScreen";
import SyncStatus from "./components/SyncStatus";
import {
  anyProfile,
  clearUser,
  forgetOtherUsersCache,
  getAnimals,
  listQueue,
  saveAnimals,
  saveProfile,
  type CachedAnimal,
  type QueuedEvent,
} from "./offline/db";
import { discardItem, pruneSynced, retryItem, syncNow } from "./offline/sync";

type Screen =
  | { name: "home" }
  | { name: "enrol" }
  | { name: "identify" }
  | { name: "animal"; animalId: string }
  | { name: "voice"; animalId: string }
  | { name: "reminders" }
  | { name: "caseNew"; animalId?: string; identity?: { method: "nose_match" | "nose_review"; similarity: number; confirmed: boolean } }
  | { name: "case"; caseId: string; animalId?: string }
  | { name: "consent" }
  | { name: "org"; orgId: string }
  | { name: "orgCase"; caseId: string; orgId: string };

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
  const [conn, setConn] = useState<"connecting" | "waking" | "online" | "offline" | "offlineMode">("connecting");
  const [queue, setQueue] = useState<QueuedEvent[]>([]);
  const [offlineAvailable, setOfflineAvailable] = useState(false);
  const [offlineAnimals, setOfflineAnimals] = useState<CachedAnimal[]>([]);
  const [offlineLog, setOfflineLog] = useState<CachedAnimal | null>(null);
  const [updateWorker, setUpdateWorker] = useState<ServiceWorker | null>(null);
  const [embedder, setEmbedder] = useState<string>("");
  const [toast, setToast] = useState<string | null>(null);
  const [langOpen, setLangOpen] = useState(false);
  const [accountOpen, setAccountOpen] = useState(false);
  const connectingRef = useRef(false);
  // Set when the farmer chooses offline mode: stops the reconnect loop from overriding it.
  const offlineChosenRef = useRef(false);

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
    // Minimal profile for the bounded offline mode (no token, no records beyond animal names).
    saveProfile({
      user_id: m.user.id,
      name: m.user.name,
      is_demo: m.is_demo,
      households: m.households.map(({ id, name, access_via, role, org_name, scopes, write_scopes, is_demo }) => ({
        id, name, access_via, role, org_name, scopes, write_scopes, is_demo,
      })),
    })
      .then(() => forgetOtherUsersCache(m.user.id))
      .catch(() => {});
    await selectHousehold(pickHousehold(m), m.user);
  }, [selectHousehold]);

  // ------------------------------------------------------------ offline queue
  const refreshQueue = useCallback(async () => {
    if (me) setQueue(await listQueue(me.user.id).catch(() => []));
  }, [me]);

  const runSync = useCallback(
    async (force = false) => {
      if (!me || conn !== "online") return;
      const out = await syncNow(me.user.id, (p) => api.createEvent(p), { force }).catch(() => null);
      await refreshQueue();
      if (out && out.synced > 0) {
        showToast(t("sync.sentToast", { n: out.synced }));
        refreshReminders().catch(() => {});
      }
    },
    [me, conn, refreshQueue, refreshReminders, showToast, t]
  );

  useEffect(() => {
    if (!me) return;
    pruneSynced(me.user.id).catch(() => {});
    refreshQueue();
    runSync();
    const onOnline = () => runSync();
    window.addEventListener("online", onOnline);
    const timer = window.setInterval(() => runSync(), 30_000);
    return () => {
      window.removeEventListener("online", onOnline);
      window.clearInterval(timer);
    };
  }, [me, refreshQueue, runSync]);

  // Keep the minimal animal list for offline use.
  useEffect(() => {
    if (me && household && conn === "online") saveAnimals(me.user.id, household.id, animals).catch(() => {});
  }, [me, household, animals, conn]);

  // A new app version is waiting (see main.tsx).
  useEffect(() => {
    const onUpdate = (e: Event) => setUpdateWorker((e as CustomEvent<ServiceWorker>).detail);
    window.addEventListener("pashu-update", onUpdate);
    return () => window.removeEventListener("pashu-update", onUpdate);
  }, []);

  /** Open the deliberately limited offline mode from the cached profile. */
  const enterOffline = useCallback(async () => {
    const profile = await anyProfile().catch(() => undefined);
    if (!profile || !getToken()) {
      setOfflineAvailable(false);
      showToast(t("offline.noCache"));
      return;
    }
    const hh =
      profile.households.find((h) => h.id === getSavedHousehold(profile.user_id)) ??
      profile.households.find((h) => h.access_via === "member") ??
      profile.households[0];
    if (!hh) return;
    setMe({
      user: { id: profile.user_id, name: profile.name, phone: "", is_demo: profile.is_demo },
      session_method: "pin",
      session_expires_at: "",
      is_demo: profile.is_demo,
      households: profile.households as HouseholdAccess[],
      orgs: [],
    });
    setHousehold(hh as HouseholdAccess);
    setOfflineAnimals(await getAnimals(profile.user_id, hh.id));
    setQueue(await listQueue(profile.user_id));
    offlineChosenRef.current = true;
    setAuth("signedIn");
    setConn("offlineMode");
  }, [showToast, t]);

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
    const cached = !!getToken() && !!(await anyProfile().catch(() => undefined));
    setOfflineAvailable(cached);
    try {
      if (cached && typeof navigator !== "undefined" && navigator.onLine === false) {
        await enterOffline();
        return;
      }
      while (Date.now() < deadline && !offlineChosenRef.current) {
        try {
          const h = await api.health(45000);
          if (offlineChosenRef.current) return;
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
          if (offlineChosenRef.current) return;
          setConn("waking");
          await new Promise((r) => setTimeout(r, 2000));
        }
      }
      if (!offlineChosenRef.current) setConn("offline");
    } finally {
      connectingRef.current = false;
    }
  }, [loadMe, enterOffline]);

  useEffect(() => {
    connect();
  }, [connect]);

  async function onSignedIn(s: SessionInfo) {
    setToken(s.token);
    await loadMe();
  }

  async function signOut() {
    const unsent = queue.filter((i) => i.status !== "synced").length;
    if (unsent > 0 && !window.confirm(t("sync.signoutWarn", { n: unsent }))) return;
    setAccountOpen(false);
    try {
      await api.logout();
    } catch {
      /* already invalid: clear locally anyway */
    }
    if (me) await clearUser(me.user.id).catch(() => {});
    setQueue([]);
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
                  : screen.name === "org" || screen.name === "orgCase"
                    ? (me?.orgs.find((o) => o.org_id === screen.orgId)?.org_name ?? "")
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
                screen.name === "orgCase"
                  ? { name: "org", orgId: screen.orgId }
                  : (screen.name === "voice" || screen.name === "caseNew" || screen.name === "case") && screen.animalId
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

      {updateWorker && (
        <div className="update-strip">
          {t("update.available")}{" "}
          <button className="done-btn" onClick={() => updateWorker.postMessage("SKIP_WAITING")}>
            {t("update.reload")}
          </button>
        </div>
      )}
      <div className="content">
        {conn === "connecting" || conn === "waking" ? (
          <div className="card center">
            <div className="spinner" />
            {conn === "waking" && <p className="muted">{t("offline.waking")}</p>}
            {conn === "waking" && offlineAvailable && (
              <BigButton emoji="📴" label={t("offline.continue")} variant="secondary" onClick={enterOffline} />
            )}
          </div>
        ) : conn === "offline" ? (
          <div className="card center">
            <div style={{ fontSize: 40 }}>🔌</div>
            <h3>{t("offline.title")}</h3>
            <p className="muted">{t("offline.body")}</p>
            <BigButton emoji="🔄" label={t("offline.retry")} onClick={connect} />
            {offlineAvailable && <BigButton emoji="📴" label={t("offline.continue")} variant="secondary" onClick={enterOffline} />}
          </div>
        ) : conn === "offlineMode" && me && household ? (
          offlineLog ? (
            <VoiceLogScreen
              animalId={offlineLog.id}
              animalName={offlineLog.name}
              species={offlineLog.species}
              offline
              queueTo={{ userId: me.user.id, householdId: household.id }}
              onSaved={async () => {
                setOfflineLog(null);
                setQueue(await listQueue(me.user.id));
              }}
              onToast={showToast}
            />
          ) : (
            <OfflineHome
              householdName={household.name}
              animals={offlineAnimals}
              queue={queue}
              onLog={(a) => setOfflineLog(a)}
              onReconnect={() => {
                setOfflineLog(null);
                offlineChosenRef.current = false;
                connect();
              }}
              onRetry={async (id) => {
                await retryItem(id);
                setQueue(await listQueue(me.user.id));
              }}
              onDiscard={async (id) => {
                await discardItem(id);
                setQueue(await listQueue(me.user.id));
              }}
            />
          )
        ) : auth === "unknown" ? (
          <div className="spinner" />
        ) : auth !== "signedIn" ? (
          <SignInScreen expired={auth === "expired"} onSignedIn={onSignedIn} />
        ) : screen.name === "org" ? (
          me && me.orgs.length > 0 ? (
            <OrgDashboard
              org={me.orgs.find((o) => o.org_id === screen.orgId) ?? me.orgs[0]}
              onOpenCase={(id) => go({ name: "orgCase", caseId: id, orgId: screen.orgId })}
              onToast={showToast}
            />
          ) : null
        ) : screen.name === "orgCase" ? (
          <OrgCaseScreen caseId={screen.caseId} onToast={showToast} />
        ) : !household && me && me.orgs.length > 0 ? (
          <OrgDashboard org={me.orgs[0]} onOpenCase={(id) => go({ name: "orgCase", caseId: id, orgId: me.orgs[0].org_id })} onToast={showToast} />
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
            {screen.name === "home" &&
              me?.orgs.map((o) => (
                <BigButton key={o.org_id} emoji="🏢" label={t("org.dashboard", { org: o.org_name })} variant="secondary" onClick={() => go({ name: "org", orgId: o.org_id })} />
              ))}
            {screen.name === "home" && me && (
              <SyncStatus
                items={queue}
                online={conn === "online"}
                onSyncNow={() => runSync(true)}
                onRetry={async (id) => {
                  await retryItem(id);
                  await runSync(true);
                }}
                onDiscard={async (id) => {
                  await discardItem(id);
                  await refreshQueue();
                }}
              />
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
                queueTo={{ userId: me!.user.id, householdId: household.id }}
                onSaved={async () => {
                  await refreshReminders();
                  await refreshQueue();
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
          onOpenOrg={(orgId) => {
            setAccountOpen(false);
            go({ name: "org", orgId });
          }}
          onSignOut={signOut}
          onClose={() => setAccountOpen(false)}
        />
      )}
      {(!chosen || langOpen) && <LanguageSheet dismissable={chosen} onClose={() => setLangOpen(false)} />}
    </div>
  );
}
