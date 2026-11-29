import { useI18n } from "../i18n";
import type { TKey } from "../i18n";
import type { QueuedEvent } from "../offline/db";

interface Props {
  items: QueuedEvent[];
  online: boolean;
  onSyncNow: () => void;
  onRetry: (clientId: string) => void;
  onDiscard: (clientId: string) => void;
}

const BADGE: Record<QueuedEvent["status"], string> = { pending: "⏳", syncing: "🔄", synced: "✅", failed: "⚠️" };

/** Events captured offline, with their TRUE sync status (never "sent" until the server confirms). */
export default function SyncStatus({ items, online, onSyncNow, onRetry, onDiscard }: Props) {
  const { t } = useI18n();
  if (items.length === 0) return null;
  const waiting = items.filter((i) => i.status !== "synced").length;
  return (
    <div className="card sync-card">
      <div className="sync-head">
        <b>{t("sync.title")}</b>
        {online && waiting > 0 && (
          <button className="done-btn" onClick={onSyncNow}>
            {t("sync.now")}
          </button>
        )}
      </div>
      {items.map((i) => (
        <div key={i.client_id} className="sync-row">
          <span className="sync-badge" aria-hidden>
            {BADGE[i.status]}
          </span>
          <div style={{ flex: 1, minWidth: 0 }}>
            <div>
              {i.animal_name} · {t(`event.${i.payload.type}` as TKey)}
              {i.payload.vaccine ? ` · ${t(`vaccine.${i.payload.vaccine}` as TKey)}` : ""}
            </div>
            <div className={`meta sync-${i.status}`}>
              {t(`sync.${i.status}` as TKey)} · {i.payload.occurred_on}
              {i.status !== "synced" && i.last_error ? ` · ${i.last_error === "session_expired" ? t("sync.reason.session_expired") : i.last_error}` : ""}
            </div>
          </div>
          {i.status === "failed" && (
            <>
              <button className="done-btn" onClick={() => onRetry(i.client_id)}>
                {t("sync.retry")}
              </button>
              <button className="done-btn danger" onClick={() => onDiscard(i.client_id)}>
                {t("sync.discard")}
              </button>
            </>
          )}
        </div>
      ))}
    </div>
  );
}
