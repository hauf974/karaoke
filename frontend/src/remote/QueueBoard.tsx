import {
  DndContext,
  DragEndEvent,
  KeyboardSensor,
  Modifier,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
} from "@dnd-kit/core";
import { SortableContext, sortableKeyboardCoordinates, verticalListSortingStrategy } from "@dnd-kit/sortable";
import { useState } from "react";
import { QueueEntry, api } from "../api";
import { EntrySheet } from "./EntrySheet";
import { planMove } from "./queueOrder";
import { QueueTile } from "./QueueTile";
import { useAction } from "./useAction";

interface Props {
  queue: QueueEntry[];
  // Affiche un ordre tout de suite, avant la relecture de la file.
  onReorder: (queue: QueueEntry[]) => void;
  onQueueChange: () => void;
}

// La file est une colonne : la tuile ne suit le doigt que verticalement.
const verticalOnly: Modifier = ({ transform }) => ({ ...transform, x: 0 });

// Défilement automatique dans les 10 % du haut et du bas de la liste, au
// lieu de 20 % par défaut : sur un petit téléphone, la zone par défaut
// couvrait les dernières tuiles visibles, qu'on ne pouvait plus viser sans
// faire défiler la liste.
const AUTO_SCROLL = { threshold: { x: 0, y: 0.1 } };

/** File de l'onglet Lecture : glisser-déposer par la poignée (pointeur,
 * toucher et clavier, défilement automatique près des bords par dnd-kit),
 * options de chaque tuile dans une feuille. */
export function QueueBoard({ queue, onReorder, onQueueChange }: Props) {
  const [selected, setSelected] = useState<QueueEntry | null>(null);
  const { error, run } = useAction();
  const sensors = useSensors(
    // Quelques pixels avant de saisir la tuile : un simple appui sur la
    // poignée ne déclenche rien.
    useSensor(PointerSensor, { activationConstraint: { distance: 4 } }),
    useSensor(KeyboardSensor, { coordinateGetter: sortableKeyboardCoordinates }),
  );

  const drop = async ({ active, over }: DragEndEvent) => {
    const plan = over ? planMove(queue, Number(active.id), Number(over.id)) : null;
    if (!plan) {
      return;
    }
    onReorder(plan.order);
    // Une requête par épinglage, dans l'ordre : la route existante ne
    // déplace qu'une entrée à la fois.
    await run(async () => {
      for (const pin of plan.pins) {
        await api.pinQueueEntry(pin.entry_id, pin.position);
      }
    });
    onQueueChange();
  };

  if (queue.length === 0) {
    return <p className="hint">La file d'attente est vide.</p>;
  }

  return (
    <>
      <DndContext
        sensors={sensors}
        collisionDetection={closestCenter}
        modifiers={[verticalOnly]}
        autoScroll={AUTO_SCROLL}
        onDragEnd={drop}
      >
        <SortableContext items={queue.map((entry) => entry.id)} strategy={verticalListSortingStrategy}>
          <ol className="queue-board" aria-label="File d'attente">
            {queue.map((entry) => (
              <QueueTile key={entry.id} entry={entry} onOpen={setSelected} />
            ))}
          </ol>
        </SortableContext>
      </DndContext>
      {error && <p className="error">{error}</p>}
      {selected && (
        <EntrySheet
          entry={selected}
          onClose={() => setSelected(null)}
          onDone={() => {
            setSelected(null);
            onQueueChange();
          }}
        />
      )}
    </>
  );
}
