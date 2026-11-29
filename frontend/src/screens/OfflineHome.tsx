import BigButton from "../components/BigButton";
import SyncStatus from "../components/SyncStatus";
import { useI18n } from "../i18n";
import type { CachedAnimal, QueuedEvent } from "../offline/db";

interface Props {
  householdName: string;
  animals: CachedAnimal[];
  queue: QueuedEvent[];
  onLog: (animal: CachedAnimal) => void;
  onReconnect: () => void;
  onRetry: (clientId: string) => void;
  onDiscard: (clientId: string) => void;
}

/** The deliberately LIMITED offline mode: see your animals, record events, see what waits to sync. */
export default function OfflineHome({ householdName, animals, queue, onLog, onReconnect, onRetry, onDiscard }: Props) {
  const { t } = useI18n();
  return (
    <div>
      <div className="notice warn">
        <b>📴 {t("offline.mode")}</b>
        <div className="meta">{t("offline.limits")}</div>
      </div>
      <div className="section-title">{householdName}</div>
      <div className="card" style={{ padding: 0 }}>
        {animals.map((a, i) => (
          <button key={a.id} className="animal-row list-btn" style={{ borderTop: i ? "1px solid var(--line)" : "none" }} onClick={() => onLog(a)}>
            <div className="avatar">{a.species === "buffalo" ? "🐃" : "🐄"}</div>
            <div className="name">{a.name}</div>
            <span className="badge">🎙️</span>
          </button>
        ))}
      </div>
      <SyncStatus items={queue} online={false} onSyncNow={() => {}} onRetry={onRetry} onDiscard={onDiscard} />
      <BigButton emoji="🔄" label={t("offline.reconnect")} variant="secondary" onClick={onReconnect} />
    </div>
  );
}
