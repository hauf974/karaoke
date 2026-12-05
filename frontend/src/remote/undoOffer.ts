import { QueuePin } from "../api";

/** Durée pendant laquelle « Annuler » reste proposé après un tri automatique. */
export const UNDO_WINDOW_MS = 6000;

export type UndoOffer =
  | { kind: "none" }
  | { kind: "offered"; pins: QueuePin[]; expiresAt: number };

export type UndoOfferAction =
  | { type: "sorted"; pins: QueuePin[]; now: number }
  | { type: "tick"; now: number }
  | { type: "failed"; now: number }
  | { type: "dismissed" };

export const NO_UNDO_OFFER: UndoOffer = { kind: "none" };

/** Message « File triée » et son bouton « Annuler » (section 3) : un
 * nouveau tri remplace l'offre précédente et relance le délai ; l'offre
 * disparaît à échéance, dès qu'on l'a utilisée avec succès, ou dès toute
 * autre action sur la file (`dismissed`), qui rendrait l'annulation
 * trompeuse. Une annulation refusée garde l'offre et relance le délai, pour
 * pouvoir réessayer. Le temps est passé en argument : le réducteur reste pur. */
export function undoOfferReducer(state: UndoOffer, action: UndoOfferAction): UndoOffer {
  switch (action.type) {
    case "sorted":
      return { kind: "offered", pins: action.pins, expiresAt: action.now + UNDO_WINDOW_MS };
    case "tick":
      return state.kind === "offered" && action.now >= state.expiresAt ? NO_UNDO_OFFER : state;
    case "failed":
      return state.kind === "offered" ? { ...state, expiresAt: action.now + UNDO_WINDOW_MS } : state;
    case "dismissed":
      return NO_UNDO_OFFER;
  }
}

/** Délai avant échéance, pour programmer le prochain `tick`. */
export function remainingMs(state: UndoOffer, now: number): number | null {
  return state.kind === "offered" ? Math.max(0, state.expiresAt - now) : null;
}
