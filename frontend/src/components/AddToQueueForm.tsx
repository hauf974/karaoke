import { FormEvent, useEffect, useState } from "react";
import { SingerSummary, TrackSummary, api } from "../api";

interface Props {
  track: TrackSummary;
  // Faux quand la file dépasse l'heure de fin : l'animateur peut forcer
  // l'ajout, avec l'avertissement de la section 3.
  accepting: boolean;
  onAdded: (singerName: string) => void;
}

/** Choix du chanteur après sélection d'un titre : un des prénoms déjà utilisés

 * dans la soirée, ou un nouveau nom (section 2, mode animateur). Les règles
 * (doublon, limite par chanteur) sont appliquées par le serveur, dont le
 * message est affiché tel quel. */
export function AddToQueueForm({ track, accepting, onAdded }: Props) {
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

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const singerName = name.trim();
    if (!singerName) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.addToQueue(track.id, singerName);
      onAdded(singerName);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Erreur inattendue");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="add-to-queue" onSubmit={submit}>
      <p className="add-to-queue__track">
        <strong>{track.title}</strong>
        <span>{track.artist}</span>
      </p>
      {singers.length > 0 && (
        <div className="singer-choices" role="group" aria-label="Chanteurs de la soirée">
          {singers.map((singer) => (
            <button
              key={singer.id}
              type="button"
              className="singer-choice"
              aria-pressed={singer.name === name.trim()}
              onClick={() => setName(singer.name)}
            >
              {singer.name}
            </button>
          ))}
        </div>
      )}
      <label>
        {singers.length > 0 ? "Ou un nouveau chanteur" : "Chanteur"}
        <input
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder="Prénom…"
          autoComplete="off"
          enterKeyHint="done"
        />
      </label>
      {!accepting && (
        <p className="warning">Attention, la file d'attente dépasse l'heure de fin prévue</p>
      )}
      {error && <p className="error">{error}</p>}
      <button type="submit" className="sheet__action" disabled={busy || !name.trim()}>
        Ajouter
      </button>
    </form>
  );
}
