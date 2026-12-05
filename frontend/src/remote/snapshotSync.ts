/** Cohérence entre les relectures de la file et ce que la télécommande vient
 * d'afficher. Chaque changement local (ordre affiché après un dépôt, début
 * et fin d'un envoi) ouvre une nouvelle génération ; une relecture n'est
 * appliquée que si elle est partie dans la génération courante et qu'aucun
 * envoi n'est en cours. Sans cela, une relecture lancée juste avant un
 * glisser-déposer remettrait l'ancien ordre à l'écran. */
export interface SnapshotSync {
  generation: number;
  sending: boolean;
}

export type SnapshotSyncEvent = "shown" | "sendStart" | "sendEnd";

export const INITIAL_SYNC: SnapshotSync = { generation: 0, sending: false };

export function snapshotSyncReducer(state: SnapshotSync, event: SnapshotSyncEvent): SnapshotSync {
  const generation = state.generation + 1;
  switch (event) {
    case "shown":
      return { ...state, generation };
    case "sendStart":
      return { generation, sending: true };
    case "sendEnd":
      return { generation, sending: false };
  }
}

/** Faut-il appliquer une relecture partie à la génération `startedAt` ? */
export function acceptsReload(state: SnapshotSync, startedAt: number): boolean {
  return !state.sending && state.generation === startedAt;
}

/** La relecture périodique est suspendue pendant un envoi. */
export function pollingAllowed(state: SnapshotSync): boolean {
  return !state.sending;
}
