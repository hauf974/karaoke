import { ApiError, EveningState, QueueEntry } from "../api";

export interface EveningSnapshot {
  evening: EveningState | null;
  queue: QueueEntry[];
  current: QueueEntry | null;
}

export const NO_EVENING: EveningSnapshot = { evening: null, queue: [], current: null };

interface EveningApi {
  getEvening(): Promise<EveningState>;
  getQueue(): Promise<QueueEntry[]>;
  getCurrentEntry(): Promise<QueueEntry | null>;
}

/** État de la soirée vu par la télécommande, relu d'un bloc : soirée, file
 * et chanson en cours. Une soirée absente (404, y compris si elle se ferme
 * entre deux requêtes) donne un état vide ; toute autre erreur est propagée
 * pour que l'appelant garde le dernier état connu (coupure réseau). */
export async function loadEveningSnapshot(source: EveningApi): Promise<EveningSnapshot> {
  try {
    const evening = await source.getEvening();
    const [queue, current] = await Promise.all([source.getQueue(), source.getCurrentEntry()]);
    return { evening, queue, current };
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) {
      return NO_EVENING;
    }
    throw error;
  }
}
