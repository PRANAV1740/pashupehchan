import { useI18n } from "../i18n";
import type { TKey } from "../i18n";
import type { HouseholdAccess, Me } from "../types";

interface Props {
  me: Me;
  currentId: string | null;
  onPick: (h: HouseholdAccess) => void;
  onShare: () => void;
  onOpenOrg: (orgId: string) => void;
  onSignOut: () => void;
  onClose: () => void;
}

/** Account sheet: who is signed in, which households they may open, sign out. */
export default function AccountSheet({ me, currentId, onPick, onShare, onOpenOrg, onSignOut, onClose }: Props) {
  const { t } = useI18n();
  const current = me.households.find((h) => h.id === currentId);
  return (
    <div className="lang-sheet" role="dialog" aria-modal="true">
      <div className="lang-sheet-inner">
        <div className="lang-sheet-head">
          <div>
            <div className="brand">{me.user.name}</div>
            <div className="muted" style={{ fontSize: 13 }}>
              {me.user.phone}
              {me.is_demo && <span className="badge demo-badge"> DEMO</span>}
            </div>
          </div>
          <button className="back" onClick={onClose} aria-label={t("common.back")}>
            ✕
          </button>
        </div>

        <div className="section-title">{t("account.households")}</div>
        <div className="lang-list">
          {me.households.map((h) => (
            <button
              key={h.id}
              className={`lang-item ${h.id === currentId ? "active" : ""}`}
              onClick={() => {
                onPick(h);
                onClose();
              }}
            >
              <span className="lang-native">{h.name}</span>
              <span className="lang-english">
                {h.access_via === "member"
                  ? t("account.yours", { role: t(`role.${h.role}` as TKey) })
                  : t("account.via", { org: h.org_name ?? "?", role: t(`role.${h.role}` as TKey) })}
              </span>
              {h.id === currentId && <span className="lang-check">✓</span>}
            </button>
          ))}
        </div>

        {me.orgs.length > 0 && (
          <>
            <div className="section-title">{t("account.orgs")}</div>
            <div className="card">
              {me.orgs.map((o) => (
                <div key={o.org_id} className="org-row">
                  <div className="meta">
                    {o.org_name} · {t(`role.${o.role}` as TKey)}
                    {o.join_code ? ` · ${t("consent.code")}: ${o.join_code}` : ""}
                  </div>
                  <button className="done-btn" onClick={() => onOpenOrg(o.org_id)}>
                    {t("org.open")}
                  </button>
                </div>
              ))}
            </div>
          </>
        )}

        {current?.access_via === "member" && current.role === "owner" && (
          <button className="bigbtn secondary" onClick={onShare}>
            <span className="emoji">🤝</span>
            <span>{t("account.share")}</span>
          </button>
        )}
        <button className="bigbtn ghost" onClick={onSignOut}>
          {t("account.signOut")}
        </button>
      </div>
    </div>
  );
}
