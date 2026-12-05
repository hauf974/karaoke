import { FormEvent, useState } from "react";
import { QueueEntry, api } from "../api";
import { SingerPicker } from "../components/SingerPicker";
import { Sheet } from "./Sheet";
import { useAction } from "./useAction";

interface Props {
  entry: QueueEntry;
  onClose: () => void;
  // Action réussie : la feuille se ferme et la file est relue.
  onDone: () => void;
}

/** Options d'une tuile de la file (sections 3 et 8) : chanteur, mise en
 * attente ou reprise, report, retrait, signalement d'une piste défectueuse. */
export function EntrySheet({ entry, onClose, onDone }: Props) {
  const [singer, setSinger] = useState(entry.singer_name);
  const { busy, error, run } = useAction();
  const onHold = entry.status === "on_hold";
  const newSinger = singer.trim();
  const actions: [string, (id: number) => Promise<unknown>][] = [
    onHold ? ["Reprendre", api.resumeQueueEntry] : ["Mettre en attente", api.holdQueueEntry],
    ["Reporter", api.postponeQueueEntry],
    ["Retirer de la file", api.removeQueueEntry],
    ["Signaler une piste défectueuse", api.reportQueueEntry],
  ];

  const act = async (action: () => Promise<unknown>) => {
    if (await run(action)) {
      onDone();
    }
  };
  const changeSinger = (event: FormEvent) => {
    event.preventDefault();
    act(() => api.changeEntrySinger(entry.id, newSinger));
  };

  return (
    <Sheet title="Options de la chanson" onClose={onClose}>
      <p className="add-to-queue__track">
        <strong>{entry.title}</strong>
        <span>
          {entry.artist}
          {onHold && " · mise en attente"}
        </span>
      </p>
      <form onSubmit={changeSinger}>
        <SingerPicker value={singer} onChange={setSinger} />
        <button
          type="submit"
          className="sheet__action"
          disabled={busy || !newSinger || newSinger === entry.singer_name}
        >
          Modifier le chanteur
        </button>
      </form>
      <div className="entry-actions">
        {actions.map(([label, action]) => (
          <button
            key={label}
            type="button"
            className="secondary-button"
            disabled={busy}
            onClick={() => act(() => action(entry.id))}
          >
            {label}
          </button>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
    </Sheet>
  );
}
