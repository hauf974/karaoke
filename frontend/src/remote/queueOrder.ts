import { QueuePin } from "../api";

interface Movable {
  id: number;
  pinned: boolean;
}

export interface PlannedMove<T> {
  order: T[];
  pins: QueuePin[];
}

/** Dépôt d'une tuile de la file à la place d'une autre (glisser-déposer).
 *
 * Renvoie l'ordre affiché tout de suite et les épinglages à envoyer à la
 * route de déplacement manuel pour que le serveur arrive au même ordre. La
 * tuile déplacée est épinglée à sa nouvelle place ; les autres tuiles déjà
 * épinglées qu'elle a décalées d'un rang le sont aussi à leur nouvelle place,
 * sans quoi le serveur les réinsérerait à leur ancien rang et l'ordre obtenu
 * différerait de l'ordre affiché. Les tuiles non épinglées gardent leur ordre
 * relatif, que le tri du serveur conserve. `null` si rien ne bouge.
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

  const pins: QueuePin[] = [{ entry_id: moved.id, position: to }];
  order.forEach((entry, index) => {
    const shifted = entry.id !== moved.id && entries[index].id !== entry.id;
    if (entry.pinned && shifted) {
      pins.push({ entry_id: entry.id, position: index });
    }
  });
  return { order, pins };
}
