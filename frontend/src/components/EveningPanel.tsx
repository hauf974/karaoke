import { useEffect, useState } from "react";
import { ApiError, EveningState, api } from "../api";
import { fromDatetimeLocalValue, toDatetimeLocalValue } from "../time";

const POLL_INTERVAL_MS = 30_000;

function formatTime(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

interface Props {
  evening: EveningState | null;
  onChange: (evening: EveningState | null) => void;
  refreshSignal: number;
}

/** Ouverture et clôture de la soirée, heure de fin réglable et son avertissement

 * (section 3), arrêt différé à la fin de la chanson en cours (section 8). */
export function EveningPanel({ evening, onChange, refreshSignal }: Props) {
  const [busy, setBusy] = useState(false);
  const [draftEndTime, setDraftEndTime] = useState("");

  const refresh = () => {
    api
      .getEvening()
      .then(onChange)
      .catch((error) => {
        if (error instanceof ApiError && error.status === 404) {
          onChange(null);
        }
      });
  };

  useEffect(() => {
    refresh();
    const timer = setInterval(refresh, POLL_INTERVAL_MS);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [refreshSignal]);

  useEffect(() => {
    setDraftEndTime(toDatetimeLocalValue(evening?.end_time ?? null));
  }, [evening?.end_time]);

  const open = async () => {
    setBusy(true);
    try {
      onChange(await api.openEvening(fromDatetimeLocalValue(draftEndTime)));
    } finally {
      setBusy(false);
    }
  };

  const close = async () => {
    setBusy(true);
    try {
      await api.closeEvening();
      onChange(null);
    } finally {
      setBusy(false);
    }
  };

  const saveEndTime = async () => {
    setBusy(true);
    try {
      onChange(await api.setEveningEndTime(fromDatetimeLocalValue(draftEndTime)));
    } finally {
      setBusy(false);
    }
  };

  const toggleStopAfterCurrent = async () => {
    if (!evening) {
      return;
    }
    setBusy(true);
    try {
      onChange(await api.setStopAfterCurrent(!evening.stop_after_current));
    } finally {
      setBusy(false);
    }
  };

  if (!evening) {
    return (
      <section className="evening-panel">
        <h2>Soirée</h2>
        <p className="hint">Aucune soirée en cours.</p>
        <label>
          Heure de fin (optionnelle)
          <input
            type="datetime-local"
            value={draftEndTime}
            onChange={(event) => setDraftEndTime(event.target.value)}
          />
        </label>
        <button type="button" disabled={busy} onClick={open}>
          Ouvrir la soirée
        </button>
      </section>
    );
  }

  return (
    <section className="evening-panel">
      <h2>Soirée en cours</h2>
      <p className="hint">Code de session : {evening.session_code}</p>
      <p className="hint">
        {evening.queue_length} chanson{evening.queue_length === 1 ? "" : "s"} en attente,
        fin estimée vers {formatTime(evening.estimated_queue_end)}
      </p>
      {!evening.accepting && (
        <p className="warning">
          Attention, la file d'attente dépasse l'heure de fin prévue
        </p>
      )}
      <div className="row">
        <label>
          Heure de fin
          <input
            type="datetime-local"
            value={draftEndTime}
            onChange={(event) => setDraftEndTime(event.target.value)}
          />
        </label>
        <button type="button" disabled={busy} onClick={saveEndTime}>
          Régler
        </button>
      </div>
      <label>
        <input
          type="checkbox"
          checked={evening.stop_after_current}
          onChange={toggleStopAfterCurrent}
          disabled={busy}
        />
        {" "}
        Arrêt à la fin de la chanson en cours
      </label>
      <button type="button" disabled={busy} onClick={close}>
        Fermer la soirée
      </button>
    </section>
  );
}
