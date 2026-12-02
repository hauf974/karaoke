import { useEffect, useRef, useState } from "react";
import { TrackSummary, api } from "../api";

interface Props {
  onSelect: (track: TrackSummary) => void;
  // Route de recherche : celle de la télécommande par défaut, celle du client
  // (sans les pistes « à vérifier ») sur /join (section 5).
  search?: (query: string) => Promise<TrackSummary[]>;
}

const DEBOUNCE_MS = 250;

/** Champ de recherche unique sur artiste et titre. Même composant pour la
 * télécommande et l'interface client (section 5 du cahier des charges). */
export function LibrarySearch({ onSelect, search = api.searchTracks }: Props) {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<TrackSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout>>();

  useEffect(() => {
    if (timer.current) {
      clearTimeout(timer.current);
    }
    timer.current = setTimeout(() => {
      setLoading(true);
      search(query)
        .then(setResults)
        .finally(() => setLoading(false));
    }, DEBOUNCE_MS);
    return () => {
      if (timer.current) {
        clearTimeout(timer.current);
      }
    };
  }, [query]);

  return (
    <div className="library-search">
      <label>
        Chercher un titre
        <input
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="Artiste ou titre…"
        />
      </label>
      {loading && <p className="hint">Recherche…</p>}
      <ul className="library-search__results">
        {results.map((track) => (
          <li key={track.id}>
            <button type="button" onClick={() => onSelect(track)}>
              <strong>{track.artist}</strong> — {track.title}
              {!track.has_lyrics && <span className="hint"> (sans paroles)</span>}
            </button>
          </li>
        ))}
        {!loading && results.length === 0 && <li className="hint">Aucun résultat.</li>}
      </ul>
    </div>
  );
}
