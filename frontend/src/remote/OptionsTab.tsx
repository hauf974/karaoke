import { useEffect, useState } from "react";
import { EveningState, TrackSummary, api } from "../api";
import { formatClock, fromClockValue, isTomorrow, toClockValue } from "../time";
import { LyricsOffsetBlock } from "./LyricsOffsetBlock";
import { OptionBlock } from "./OptionBlock";
import { useAction } from "./useAction";

interface Props {
  evening: EveningState | null;
  track: TrackSummary | null;
  onEveningChange: () => void;
  onLogout: () => void;
  loggingOut: boolean;
}

/** Onglet Options (section 8) : soirée, heure de fin, arrêt à la fin de la
 * chanson en cours, décalage des paroles. Seulement ce que le rôle
 * télécommande peut régler : les réglages d'administration restent sur
 * /admin, comme le traitement des demandes d'ajout. */
export function OptionsTab({ evening, track, onEveningChange, onLogout, loggingOut }: Props) {
  const { busy, error, run } = useAction();
  const [draftEndTime, setDraftEndTime] = useState("");

  useEffect(() => {
    setDraftEndTime(toClockValue(evening?.end_time ?? null));
  }, [evening?.end_time]);

  const act = async (action: () => Promise<unknown>) => {
    await run(action);
    onEveningChange();
  };
  const endTime = () => fromClockValue(draftEndTime, new Date());
  const plannedEnd = endTime();

  const endTimeField = (
    <span className="option-clock">
      <input
        type="time"
        aria-label="Heure de fin de la soirée"
        value={draftEndTime}
        onChange={(event) => setDraftEndTime(event.target.value)}
      />
      {plannedEnd && isTomorrow(plannedEnd, new Date()) && <span>demain</span>}
    </span>
  );

  return (
    <div className="options-tab">
      {error && <p className="error">{error}</p>}
      {evening ? (
        <>
          <OptionBlock title="Soirée en cours">
            <p className="hint">Code de session : {evening.session_code}</p>
            <p className="hint">
              {evening.queue_length} chanson{evening.queue_length === 1 ? "" : "s"} en attente, fin
              estimée vers {formatClock(evening.estimated_queue_end)}
            </p>
            {!evening.accepting && (
              <p className="warning">Attention, la file d'attente dépasse l'heure de fin prévue</p>
            )}
            <button type="button" className="secondary-button" disabled={busy} onClick={() => act(api.closeEvening)}>
              Fermer la soirée
            </button>
          </OptionBlock>
          <OptionBlock title="Heure de fin">
            <div className="option-row">
              {endTimeField}
              <button
                type="button"
                className="secondary-button"
                disabled={busy}
                onClick={() => act(() => api.setEveningEndTime(endTime()))}
              >
                Régler
              </button>
            </div>
          </OptionBlock>
          <OptionBlock title="Fin de chanson">
            <label className="option-switch">
              <input
                type="checkbox"
                checked={evening.stop_after_current}
                disabled={busy}
                onChange={() => act(() => api.setStopAfterCurrent(!evening.stop_after_current))}
              />
              Arrêt à la fin de la chanson en cours
            </label>
          </OptionBlock>
        </>
      ) : (
        <OptionBlock title="Soirée">
          <p className="hint">Aucune soirée en cours.</p>
          <label className="option-field">
            Heure de fin (optionnelle)
            {endTimeField}
          </label>
          <button
            type="button"
            className="sheet__action"
            disabled={busy}
            onClick={() => act(() => api.openEvening(endTime()))}
          >
            Ouvrir la soirée
          </button>
        </OptionBlock>
      )}
      {track && <LyricsOffsetBlock key={track.id} track={track} />}
      <OptionBlock title="Bandeaux">
        <p className="hint">Bientôt disponible.</p>
      </OptionBlock>
      <button type="button" className="secondary-button options-tab__logout" onClick={onLogout} disabled={loggingOut}>
        {loggingOut ? "Déconnexion…" : "Se déconnecter"}
      </button>
    </div>
  );
}
