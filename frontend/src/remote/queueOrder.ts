import { QueuePin } from "../api";

interface Movable {
  id: number;
  pinned: boolean;
}

export interface PlannedMove<T> {
  order: T[];
  // File affichée avant le dépôt : le serveur refuse (409) si elle a changé.
  expectedIds: number[];
  pins: QueuePin[];
}

/** Dépôt d'une tuile de la file à la place d'une autre (glisser-déposer).
 *
 * Renvoie l'ordre affiché tout de suite, la file affichée avant le dépôt et
 * les épinglages à envoyer d'un bloc à `PUT /api/remote/queue/order` :
 * l'entrée déplacée et toutes les
 * entrées déjà épinglées, chacune à son rang affiché. Le rang stocké d'un
 * épinglage peut être périmé (chansons passées depuis, décalages de « Attendre »
 * ou de l'ajout en fin de file) : seul le rang affiché fait foi. Les entrées
 * non épinglées gardent leur ordre relatif, que le tri du serveur conserve.
 * `null` si rien ne bouge.
 */
export function planMove<T extends Movable>(
  entries: T[],
  activeId: number,
  overId: number,
): PlannedMove<T> | null {
  const from = entries.findIndex((entry) => entry.id === activeId);
  const to = entries.findIndex((entry) => entry.id === overId);
  if (from < 0 || to < 0 || from === to) {
    return null;
  }
  const order = [...entries];
  const [moved] = order.splice(from, 1);
  order.splice(to, 0, { ...moved, pinned: true });

  const pins = order.flatMap((entry, index) =>
    entry.pinned ? [{ entry_id: entry.id, position: index }] : [],
  );
  return { order, expectedIds: entries.map((entry) => entry.id), pins };
}
