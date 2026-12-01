import { useState } from "react";
import { QueueEntry, api } from "../api";

interface Props {
  entries: QueueEntry[];
  onChange: () => void;
}

function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  const minutes = Math.floor(total / 60);
  const rest = total % 60;
  return `${minutes}:${rest.toString().padStart(2, "0")}`;
}

/** Liste de la file d'attente avec les actions de l'animateur : déplacement

 * manuel (épinglé une fois posé, section 3), mise en attente et reprise,
 * report, signalement d'une piste défectueuse, retrait (section 8). */
export function QueueList({ entries, onChange }: Props) {
  const [busyId, setBusyId] = useState<number | null>(null);

  const run = async (id: number, action: () => Promise<unknown>) => {
    setBusyId(id);
    try {
      await action();
      onChange();
    } finally {
      setBusyId(null);
    }
  };

  if (entries.length === 0) {
    return <p className="hint">La file d'attente est vide.</p>;
  }

  return (
    <ul className="queue-list">
      {entries.map((entry, index) => (
        <li key={entry.id} className="queue-entry">
          <div className="queue-entry__info">
            <strong>{entry.singer_name}</strong> — {entry.artist} — {entry.title}{" "}
            <span className="hint">({formatDuration(entry.duration_seconds)})</span>
            {entry.status === "on_hold" && <span className="hint"> en attente</span>}
          </div>
          <div className="queue-entry__actions">
            <button
              type="button"
              disabled={busyId === entry.id || index === 0}
              onClick={() => run(entry.id, () => api.pinQueueEntry(entry.id, index - 1))}
            >
              Monter
            </button>
            <button
              type="button"
              disabled={busyId === entry.id || index === entries.length - 1}
              onClick={() => run(entry.id, () => api.pinQueueEntry(entry.id, index + 1))}
            >
              Descendre
            </button>
            {entry.status === "on_hold" ? (
              <button
                type="button"
                disabled={busyId === entry.id}
                onClick={() => run(entry.id, () => api.resumeQueueEntry(entry.id))}
              >
                Reprendre
              </button>
            ) : (
              <button
                type="button"
                disabled={busyId === entry.id}
                onClick={() => run(entry.id, () => api.holdQueueEntry(entry.id))}
              >
                Mettre en attente
              </button>
            )}
            <button
              type="button"
              disabled={busyId === entry.id}
              onClick={() => run(entry.id, () => api.postponeQueueEntry(entry.id))}
            >
              Reporter
            </button>
            <button
              type="button"
              disabled={busyId === entry.id}
              onClick={() => run(entry.id, () => api.reportQueueEntry(entry.id))}
            >
              Signaler
            </button>
            <button
              type="button"
              disabled={busyId === entry.id}
              onClick={() => run(entry.id, () => api.removeQueueEntry(entry.id))}
            >
              Supprimer
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}
