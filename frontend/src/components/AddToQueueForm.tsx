import { useEffect, useState } from "react";
import { SingerSummary, TrackSummary, api } from "../api";

interface Props {
  track: TrackSummary;
  onAdded: () => void;
  onCancel: () => void;
}

/** Choix du chanteur après sélection d'un titre : liste des prénoms déjà

 * utilisés dans la soirée, avec création à la volée d'un nouveau nom
 * (section 2, mode animateur). */
export function AddToQueueForm({ track, onAdded, onCancel }: Props) {
  const [singers, setSingers] = useState<SingerSummary[]>([]);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .getSingers()
      .then(setSingers)
      .catch(() => setSingers([]));
  }, []);

  const submit = async () => {
    if (!name.trim()) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.addToQueue(track.id, name.trim());
      onAdded();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur inattendue");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="add-to-queue">
      <p>
        <strong>{track.artist}</strong> — {track.title}
      </p>
      <label>
        Chanteur
        <input
          list="remote-singers"
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder="Prénom…"
          autoFocus
        />
      </label>
      <datalist id="remote-singers">
        {singers.map((singer) => (
          <option key={singer.id} value={singer.name} />
        ))}
      </datalist>
      {error && <p className="error">{error}</p>}
      <div className="row">
        <button type="button" disabled={busy || !name.trim()} onClick={submit}>
          Ajouter à la file
        </button>
        <button type="button" disabled={busy} onClick={onCancel}>
          Annuler
        </button>
      </div>
    </div>
  );
}
