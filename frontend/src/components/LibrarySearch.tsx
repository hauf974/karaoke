import { useState } from "react";
import { TrackSummary } from "../api";
import { useLiveSearch } from "../search/useLiveSearch";

interface Props {
  onSelect: (track: TrackSummary) => void;
  // Route de recherche du client, sans les pistes « à vérifier » (section 5).
  search: (query: string) => Promise<TrackSummary[]>;
}

/** Champ de recherche de l'interface client (/join). La télécommande a son
 * propre onglet Recherche depuis le sprint 3 (`remote/SearchTab.tsx`), avec la
 * même recherche dynamique (`useLiveSearch`) ; les deux convergeront quand
 * l'ergonomie de /join sera reprise. */
export function LibrarySearch({ onSelect, search }: Props) {
  const [query, setQuery] = useState("");
  // Une saisie vide liste toute la bibliothèque (comportement du jalon 5).
  const { result, loading } = useLiveSearch(query, search);
  const results = result ?? [];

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
