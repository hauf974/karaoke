import { useSortable } from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { QueueEntry } from "../api";
import { GripIcon } from "./icons";

interface Props {
  entry: QueueEntry;
  // Poignée inactive pendant l'envoi d'un dépôt : un seul envoi à la fois.
  locked: boolean;
  onOpen: (entry: QueueEntry) => void;
}

/** Une chanson de la file : titre, artiste, chanteur. Un appui ouvre ses
 * options ; seule la poignée déplace la tuile, pour que le reste de la tuile
 * laisse défiler la liste au doigt. Une entrée mise en attente est estompée. */
export function QueueTile({ entry, locked, onOpen }: Props) {
  const { attributes, listeners, setNodeRef, setActivatorNodeRef, transform, transition, isDragging } =
    useSortable({ id: entry.id, disabled: locked });
  const className = [
    "queue-tile",
    entry.status === "on_hold" && "queue-tile--on-hold",
    isDragging && "queue-tile--dragging",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <li
      ref={setNodeRef}
      className={className}
      style={{ transform: CSS.Translate.toString(transform), transition }}
      data-entry-id={entry.id}
    >
      <button type="button" className="queue-tile__body" onClick={() => onOpen(entry)}>
        <span className="queue-tile__title">{entry.title}</span>
        <span className="queue-tile__artist">{entry.artist}</span>
        <span className="queue-tile__singer">{entry.singer_name}</span>
      </button>
      <button
        type="button"
        ref={setActivatorNodeRef}
        className="queue-tile__handle"
        aria-label={`Déplacer « ${entry.title} »`}
        {...attributes}
        {...listeners}
        disabled={locked}
      >
        <GripIcon />
      </button>
    </li>
  );
}
