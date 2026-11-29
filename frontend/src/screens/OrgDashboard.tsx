import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { useI18n } from "../i18n";
import type { TKey } from "../i18n";
import type { OrgRole, OrgSummary, RosterRow, Worklist } from "../types";

interface Props {
  org: OrgRole;
  onOpenCase: (caseId: string) => void;
  onToast: (msg: string) => void;
}

type Tab = "overview" | "worklist" | "households" | "export";

/**
 * Organisation dashboard (co-op / livestock-service MSME). Shows ONLY households
 * that consented to this organisation, within their consented scopes; field
 * workers and vets see only their assigned households. Export is admin-only and
 * every export is recorded on the server.
 */
export default function OrgDashboard({ org, onOpenCase, onToast }: Props) {
  const { t } = useI18n();
  const isAdmin = org.role === "admin";
  const [tab, setTab] = useState<Tab>("overview");
  const [village, setVillage] = useState("");
  const [summary, setSummary] = useState<OrgSummary | null>(null);
  const [work, setWork] = useState<Worklist | null>(null);
  const [roster, setRoster] = useState<RosterRow[] | null>(null);
  const [members, setMembers] = useState<{ user_id: string; name: string; role: string }[]>([]);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const v = village || undefined;
      const [s, w, r] = await Promise.all([api.orgSummary(org.org_id, v), api.orgWorklist(org.org_id, v), api.orgRoster(org.org_id, v)]);
      setSummary(s);
      setWork(w);
      setRoster(r);
      if (isAdmin) setMembers((await api.orgMembers(org.org_id)).filter((m) => m.role !== "admin"));
    } catch (e) {
      setError(e instanceof ApiError && e.status === 403 ? t("access.denied") : String(e));
    }
  }, [org.org_id, village, isAdmin, t]);

  useEffect(() => {
    load();
  }, [load]);

  async function download(kind: "animals" | "overdue" | "cases") {
    try {
      const { blob, filename } = await api.exportCsv(org.org_id, kind);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.click();
      URL.revokeObjectURL(url);
      onToast(t("org.exported"));
    } catch (e) {
      onToast(e instanceof ApiError && e.status === 403 ? t("org.adminOnly") : String(e));
    }
  }

  async function assign(householdId: string, userId: string) {
    try {
      await api.assignStaff(org.org_id, householdId, userId);
      onToast(t("org.assigned"));
      load();
    } catch (e) {
      onToast(t("signin.err.generic", { msg: e instanceof ApiError ? e.code : String(e) }));
    }
  }

  if (error) return <div className="card center">{error}</div>;
  if (!summary || !work || !roster) return <div className="spinner" />;
  const tt = summary.totals;
  const tabs: Tab[] = isAdmin ? ["overview", "worklist", "households", "export"] : ["overview", "worklist", "households"];

  return (
    <div>
      {summary.org.is_demo && <div className="notice demo">🧪 {t("org.demoData")}</div>}
      <div className="seg tabs" role="tablist">
        {tabs.map((k) => (
          <button key={k} role="tab" aria-selected={tab === k} className={tab === k ? "active" : ""} onClick={() => setTab(k)}>
            {t(`org.tab.${k}` as TKey)}
          </button>
        ))}
      </div>

      {tab !== "export" && summary.villages.length > 1 && (
        <select className="input" value={village} onChange={(e) => setVillage(e.target.value)} aria-label={t("org.village")}>
          <option value="">{t("org.allVillages")}</option>
          {summary.villages.map((v) => (
            <option key={v.village} value={v.village}>
              {v.village}
            </option>
          ))}
        </select>
      )}

      {tab === "overview" && (
        <>
          <div className="stat-grid">
            <Stat label={t("org.t.households")} value={tt.households} />
            <Stat label={t("org.t.animals")} value={tt.animals} />
            <Stat label={t("org.t.coverage")} value={tt.coverage_pct === null ? t("org.coverageNa") : `${tt.coverage_pct}%`} />
            <Stat label={t("org.t.overdue")} value={tt.overdue_vaccinations} warn={tt.overdue_vaccinations > 0} />
            <Stat label={t("org.t.cases")} value={tt.open_cases} />
            <Stat label={t("org.t.alerts")} value={tt.open_alerts} warn={tt.open_alerts > 0} />
            <Stat label={t("org.t.followups")} value={tt.followups_overdue} warn={tt.followups_overdue > 0} />
          </div>
          <div className="card" style={{ padding: 0 }}>
            <table className="tbl">
              <thead>
                <tr>
                  <th>{t("org.village")}</th>
                  <th>{t("org.t.animals")}</th>
                  <th>{t("org.t.coverage")}</th>
                  <th>{t("org.t.overdue")}</th>
                </tr>
              </thead>
              <tbody>
                {summary.villages.map((v) => (
                  <tr key={v.village}>
                    <td>{v.village}</td>
                    <td>{v.animals}</td>
                    <td>{v.coverage_pct === null ? "—" : `${v.coverage_pct}%`}</td>
                    <td className={v.overdue ? "warn-text" : ""}>{v.overdue}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {tab === "worklist" && (
        <>
          <div className="section-title">{t("org.casesList")}</div>
          <div className="card" style={{ padding: 0 }}>
            {work.open_cases.length === 0 && <div className="muted center" style={{ padding: 12 }}>{t("org.none")}</div>}
            {work.open_cases.map((c, i) => (
              <button key={c.case_id} className="animal-row list-btn" style={{ borderTop: i ? "1px solid var(--line)" : "none" }} onClick={() => onOpenCase(c.case_id)}>
                <div className="avatar">{c.level === "red" ? "🚨" : c.level === "amber" ? "🩺" : "📋"}</div>
                <div>
                  <div className="name" style={{ fontSize: 16 }}>
                    {c.animal} · {c.household}
                  </div>
                  <div className="meta">
                    {t(`status.${c.status}` as TKey)} · {c.village}
                    {work.followups_overdue.some((f) => f.case_id === c.case_id) ? ` · ⚠️ ${t("org.followupLate")}` : ""}
                  </div>
                </div>
              </button>
            ))}
          </div>
          <div className="section-title">{t("org.overdueList")}</div>
          <div className="card" style={{ padding: 0 }}>
            {work.overdue_vaccinations.length === 0 && <div className="muted center" style={{ padding: 12 }}>{t("org.none")}</div>}
            {work.overdue_vaccinations.map((r, i) => (
              <div key={`${r.animal}-${r.item}-${i}`} className="reminder-row" style={{ borderTop: i ? "1px solid var(--line)" : "none" }}>
                <div style={{ flex: 1 }}>
                  <div className="name" style={{ fontSize: 16 }}>
                    {t(`vaccine.${r.item}` as TKey)} · {r.animal}
                  </div>
                  <div className="meta due-overdue">
                    {t("org.daysOverdue", { n: r.days_overdue })} · {r.household} · {r.village}
                  </div>
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {tab === "households" && (
        <div className="card" style={{ padding: 0 }}>
          {roster.length === 0 && <div className="muted center" style={{ padding: 12 }}>{t("org.none")}</div>}
          {roster.map((h, i) => (
            <div key={h.household_id} className="roster-row" style={{ borderTop: i ? "1px solid var(--line)" : "none" }}>
              <div className="name" style={{ fontSize: 16 }}>
                {h.name} · {h.village}
              </div>
              <div className="meta">
                {t("org.scopes", { list: h.scopes.map((s) => t(`scope.${s}` as TKey)).join(", ") })}
                {h.consent_expires_at ? ` · ${t("consent.until", { date: h.consent_expires_at.slice(0, 10) })}` : ""}
              </div>
              <div className="meta">
                {h.staff.length ? t("org.staff", { list: h.staff.map((s) => `${s.name} (${t(`role.${s.role}` as TKey)})`).join(", ") }) : t("org.noStaff")}
              </div>
              {isAdmin && members.length > 0 && (
                <select
                  className="input"
                  defaultValue=""
                  aria-label={t("org.assignTo")}
                  onChange={(e) => e.target.value && assign(h.household_id, e.target.value)}
                >
                  <option value="">{t("org.assignTo")}</option>
                  {members
                    .filter((m) => !h.staff.some((s) => s.user_id === m.user_id))
                    .map((m) => (
                      <option key={m.user_id} value={m.user_id}>
                        {m.name} ({t(`role.${m.role}` as TKey)})
                      </option>
                    ))}
                </select>
              )}
            </div>
          ))}
        </div>
      )}

      {tab === "export" && isAdmin && (
        <div className="card">
          <p className="muted" style={{ marginTop: 0 }}>
            {t("org.exportIntro")}
          </p>
          {(["animals", "overdue", "cases"] as const).map((k) => (
            <button key={k} className="bigbtn secondary" onClick={() => download(k)}>
              <span className="emoji">⬇️</span> {t(`org.export.${k}` as TKey)}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Stat({ label, value, warn }: { label: string; value: number | string; warn?: boolean }) {
  return (
    <div className={`stat ${warn ? "warn" : ""}`}>
      <div className="stat-value">{value}</div>
      <div className="stat-label">{label}</div>
    </div>
  );
}
