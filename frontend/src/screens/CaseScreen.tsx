import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../api";
import BigButton from "../components/BigButton";
import { useI18n } from "../i18n";
import type { TKey } from "../i18n";
import { HELPLINE } from "../triageRules";
import type { CaseEvent, HealthCase, HouseholdAccess } from "../types";

interface Props {
  caseId: string;
  household: HouseholdAccess;
  onToast: (msg: string) => void;
  onChanged?: () => void;
}

const LEVEL_EMOJI = { green: "👀", amber: "🩺", red: "🚨" } as const;
const OUTCOMES = ["improved", "same", "worse", "died", "other"] as const;

/** One health case: what the agent did, what it needs from a person now, and the full timeline. */
export default function CaseScreen({ caseId, household, onToast, onChanged }: Props) {
  const { t } = useI18n();
  const [c, setC] = useState<HealthCase | null>(null);
  const [busy, setBusy] = useState(false);
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  const [loadError, setLoadError] = useState<string | null>(null);
  const isMember = household.access_via === "member";
  const staffCanWrite = household.write_scopes.includes("cases");

  const load = useCallback(async () => {
    try {
      setC(await api.getCase(caseId));
    } catch (e) {
      setLoadError(e instanceof ApiError && e.status === 403 ? t("access.denied") : String(e));
    }
  }, [caseId, t]);

  useEffect(() => {
    load();
  }, [load]);

  async function act(fn: () => Promise<HealthCase>) {
    setBusy(true);
    try {
      const next = await fn();
      setC(next);
      setAnswers({});
      onChanged?.();
    } catch (e) {
      if (e instanceof ApiError && e.code === "stale_version") await load();
      onToast(t("signin.err.generic", { msg: e instanceof ApiError ? e.code : String(e) }));
    } finally {
      setBusy(false);
    }
  }

  if (loadError) return <div className="card center">{loadError}</div>;
  if (!c) return <div className="spinner" />;

  const method =
    c.identity_method === "manual_select"
      ? t("method.manual_select")
      : t(`method.${c.identity_method}` as TKey, { pct: Math.round((c.identity_similarity ?? 0) * 100) });

  return (
    <div>
      <div className="card">
        <div className="animal-row" style={{ padding: 0 }}>
          <div className="avatar">{c.species === "buffalo" ? "🐃" : "🐄"}</div>
          <div>
            <div className="name">{c.animal_name}</div>
            <div className="meta">{t("case.identityHow", { method })}</div>
          </div>
        </div>
        <div className={`status-pill s-${c.status}`}>{t(`status.${c.status}` as TKey)}</div>
      </div>

      {c.last_error && (
        <div className="notice warn">
          {t("case.errorBox", { msg: c.last_error })}
          {isMember && <BigButton label={t("case.resume")} variant="secondary" disabled={busy} onClick={() => act(() => api.resumeCase(c.id))} />}
        </div>
      )}

      {/* ---- what a person must do now ---- */}
      {c.waiting_for === "identity_confirmation" && isMember && (
        <div className="card">
          <h3 style={{ marginTop: 0 }}>{t("case.confirmTitle", { name: c.animal_name })}</h3>
          <BigButton emoji="✅" label={t("case.yes")} disabled={busy} onClick={() => act(() => api.confirmIdentity(c.id, true, c.version))} />
          <BigButton label={t("case.no")} variant="ghost" disabled={busy} onClick={() => act(() => api.confirmIdentity(c.id, false, c.version))} />
        </div>
      )}

      {c.waiting_for === "clarification" && isMember && (
        <div className="card">
          {c.questions.map((q) => (
            <div key={q.key}>
              <div className="label">{t(`q.${q.key}` as TKey)}</div>
              <div className="seg">
                {q.options.map((o) => (
                  <button key={o} className={answers[q.key] === o ? "active" : ""} onClick={() => setAnswers((a) => ({ ...a, [q.key]: o }))}>
                    {t(`q.${q.key}.${o}` as TKey)}
                  </button>
                ))}
              </div>
            </div>
          ))}
          <BigButton
            emoji="➡️"
            label={busy ? t("case.working") : t("case.send")}
            disabled={busy || c.questions.some((q) => !answers[q.key])}
            onClick={() => act(() => api.answerCase(c.id, answers, c.version))}
          />
        </div>
      )}

      {c.triage_level && (
        <div className={`result ${c.triage_level}`}>
          <div className="big-emoji">{LEVEL_EMOJI[c.triage_level]}</div>
          <h2>{t(`triage.${c.triage_level}.head` as TKey)}</h2>
          <p>{t(`triage.${c.triage_level}.msg` as TKey)}</p>
          <p className="reasons">
            <b>{t("case.why")}</b>{" "}
            {c.triage_reasons
              .map((r) =>
                r.rule === "symptom" ? t(`symptom.${String(r.detail)}` as TKey) : t(`reason.${r.rule}` as TKey)
              )
              .join(" · ")}
          </p>
          <p className="muted" style={{ fontSize: 12 }}>
            {t("case.rules", { version: c.triage_rule_version ?? "?" })}
          </p>
        </div>
      )}
      {(c.triage_level === "red" || c.triage_level === "amber") && c.status !== "resolved" && (
        <a className={`bigbtn ${c.triage_level === "red" ? "danger" : ""}`} href={`tel:${HELPLINE}`}>
          <span className="emoji">📞</span> {c.triage_level === "red" ? t("triage.callVet") : t("triage.callParavet")}
        </a>
      )}

      {c.waiting_for === "share_approval" && isMember && (
        <div className="card">
          {c.share_candidates.map((o) => (
            <div key={o.org_id}>
              <h3 style={{ marginTop: 0 }}>{t("case.shareTitle", { org: o.name })}</h3>
              <p className="muted">{t("case.shareWhat", { animal: c.animal_name })}</p>
              <BigButton emoji="🤝" label={t("case.approve")} disabled={busy} onClick={() => act(() => api.shareCase(c.id, true, o.org_id, c.version))} />
            </div>
          ))}
          <BigButton label={t("case.decline")} variant="ghost" disabled={busy} onClick={() => act(() => api.shareCase(c.id, false, null, c.version))} />
        </div>
      )}

      {c.share_decision === "approved" && (
        <div className="card">
          {c.delivery_status === "delivered" ? (
            <>
              <div>✅ {t("case.delivered", { org: c.share_org_name ?? "" })}</div>
              <div className="meta">{c.assignee_name ? t("case.assignedTo", { name: c.assignee_name }) : t("case.unassigned")}</div>
            </>
          ) : c.delivery_status === "failed" ? (
            <>
              <div className="error-text">⚠️ {t("case.failed", { attempt: c.delivery_attempts, max: 3 })}</div>
              {c.can_retry && isMember ? (
                <BigButton emoji="🔄" label={busy ? t("case.working") : t("case.retry")} disabled={busy} onClick={() => act(() => api.retryRouting(c.id))} />
              ) : (
                <p className="muted">{t("case.retryLimit")}</p>
              )}
            </>
          ) : (
            <div className="muted">{t("case.working")}</div>
          )}
          {c.external_notice === "simulated" && <div className="meta sim-note">🧪 {t("case.externalSimulated")}</div>}
        </div>
      )}
      {c.share_decision === "declined" && <div className="notice">{t("case.notShared")}</div>}

      {c.follow_up_due_on && c.status !== "resolved" && c.status !== "cancelled" && (
        <div className="notice">📅 {t("case.followUp", { date: c.follow_up_due_on })}</div>
      )}

      {!isMember && staffCanWrite && c.status === "assigned" && (
        <BigButton emoji="🩺" label={t("status.in_progress")} disabled={busy} onClick={() => act(() => api.setCaseStatus(c.id, "in_progress", c.version))} />
      )}

      {["assigned", "in_progress", "follow_up_due", "not_shared"].includes(c.status) && (isMember || staffCanWrite) && (
        <div className="card">
          <div className="label">{t("case.outcomeQ")}</div>
          <div className="chip-list">
            {OUTCOMES.map((o) => (
              <button key={o} className="chip" disabled={busy} onClick={() => act(() => api.caseOutcome(c.id, o, note.trim() || null, c.version))}>
                {t(`outcome.${o}` as TKey)}
              </button>
            ))}
          </div>
          <input className="input" placeholder={t("case.noteOptional")} value={note} onChange={(e) => setNote(e.target.value)} maxLength={500} />
        </div>
      )}
      {c.status === "resolved" && c.outcome && <div className="notice">✅ {t("case.resolved", { outcome: t(`outcome.${c.outcome}` as TKey) })}</div>}

      {c.summary_text && (
        <details className="card">
          <summary>
            <b>{t("case.summaryLabel")}</b>
          </summary>
          <div className="history-box" style={{ marginTop: 10 }}>
            {c.summary_text}
          </div>
        </details>
      )}

      <div className="section-title">{t("case.timeline")}</div>
      <div className="card timeline">
        {c.timeline.map((e) => (
          <TimelineRow key={e.seq} e={e} />
        ))}
      </div>

      {isMember && !["resolved", "cancelled"].includes(c.status) && (
        <BigButton label={t("case.cancel")} variant="ghost" disabled={busy} onClick={() => act(() => api.cancelCase(c.id))} />
      )}
      <p className="muted center">{t("triage.noDiagnosis")}</p>
    </div>
  );
}

function TimelineRow({ e }: { e: CaseEvent }) {
  const { t } = useI18n();
  let badge = "";
  let text = "";
  if (e.kind === "tool_call") {
    badge = `🤖 ${t("tl.agent")}`;
    text = t(`tool.${e.tool}` as TKey);
  } else if (e.kind === "state_change") {
    badge = `⚙️ ${t("tl.state")}`;
    text = `→ ${t(`status.${e.to_status}` as TKey)}`;
  } else if (e.kind === "approval") {
    badge = `🤝 ${t("tl.approval")}`;
    text = String((e.output as { decision?: string } | null)?.decision ?? "");
  } else if (e.kind === "answer") {
    badge = `👤 ${t("tl.answer")}`;
    text = e.input ? Object.entries(e.input).map(([k, v]) => `${t(`q.${k}` as TKey)} ${t(`q.${k}.${v}` as TKey)}`).join(" · ") : e.message ?? "";
  } else if (e.kind === "error") {
    badge = `⚠️ ${t("tl.error")}`;
    text = e.message ?? "";
  } else if (e.kind === "note" && e.message === "retry requested") {
    badge = `👤 ${t("tl.answer")}`;
    text = t("tl.retry");
  } else if (e.actor_kind === "system") {
    badge = `🔎 ${t("tl.extracted")}`;
    const out = e.output as { suggested?: string[] } | null;
    text = (out?.suggested ?? []).map((k) => t(`symptom.${k}` as TKey)).join(", ") || "-";
  } else {
    badge = `👤 ${t("tl.farmer")}`;
    const inp = e.input as { symptoms?: string[]; text?: string | null } | null;
    text = [...(inp?.symptoms ?? []).map((k) => t(`symptom.${k}` as TKey)), inp?.text ? `“${inp.text}”` : ""].filter(Boolean).join(", ");
  }
  return (
    <div className={`tl-row tl-${e.actor_kind}`}>
      <div className="tl-badge">{badge}</div>
      <div className="tl-text">{text}</div>
      <div className="tl-time">{new Date(e.at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</div>
    </div>
  );
}
