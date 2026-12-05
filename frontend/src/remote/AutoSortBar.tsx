import { useEffect, useReducer } from "react";
import { QueueEntry, api } from "../api";
import { useAction } from "./useAction";
import { NO_UNDO_OFFER, remainingMs, undoOfferReducer } from "./undoOffer";

interface Props {
  hidden: boolean;
  disabled: boolean;
  // Change à chaque autre action sur la file : l'offre d'annulation disparaît.
  queueActions: number;
  onSorted: (queue: QueueEntry[]) => void;
  onQueueChange: () => void;
}

/** « Trier automatiquement », fixé juste au-dessus de la barre d'onglets
 * (section 8), suivi pendant quelques secondes de « File triée » et
 * « Annuler » (section 3). Monté en permanence, masqué hors de l'onglet
 * Lecture : l'offre d'annulation survit à un aller-retour entre onglets. */
export function AutoSortBar({ hidden, disabled, queueActions, onSorted, onQueueChange }: Props) {
  const [offer, dispatch] = useReducer(undoOfferReducer, NO_UNDO_OFFER);
  const { busy, error, run } = useAction();

  useEffect(() => dispatch({ type: "dismissed" }), [queueActions]);

  useEffect(() => {
    const delay = remainingMs(offer, Date.now());
    if (delay === null) {
      return;
    }
    const timer = setTimeout(() => dispatch({ type: "tick", now: Date.now() }), delay);
    return () => clearTimeout(timer);
  }, [offer]);

  const sort = () =>
    run(async () => {
      const result = await api.autoSortQueue();
      onSorted(result.queue);
      dispatch({ type: "sorted", pins: result.previous_pins, now: Date.now() });
    });

  const undo = async () => {
    if (offer.kind !== "offered") {
      return;
    }
    const undone = await run(async () => onSorted(await api.undoAutoSort(offer.pins)));
    dispatch(undone ? { type: "dismissed" } : { type: "failed", now: Date.now() });
    onQueueChange();
  };

  return (
    <div className="auto-sort-bar" hidden={hidden}>
      {offer.kind === "offered" && (
        <p className="auto-sort-bar__notice" role="status">
          File triée
          <button type="button" className="auto-sort-bar__undo" disabled={busy} onClick={undo}>
            Annuler
          </button>
        </p>
      )}
      {error && <p className="error">{error}</p>}
      <button type="button" className="auto-sort-bar__sort" disabled={disabled || busy} onClick={sort}>
        Trier automatiquement
      </button>
    </div>
  );
}
