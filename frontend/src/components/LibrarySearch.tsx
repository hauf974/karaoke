import { useState } from "react";
import { TrackSummary } from "../api";
import { TrackList } from "../search/trackList";
import { SEARCH_ERROR_MESSAGE, useLiveSearch } from "../search/useLiveSearch";

interface Props {
  onSelect: (track: TrackSummary) => void;
  // Plus chantées si la saisie est vide, recherche sinon (`makeTrackListLoader`
  // sur les routes du client, sans les pistes « à vérifier », section 5).
  load: (query: string) => Promise<TrackList>;
}

/** Champ de recherche de l'interface client (/join). La télécommande a son
 * propre onglet (`remote/SearchTab.tsx`) : deux composants, une seule logique
 * de recherche (`useLiveSearch`, `makeTrackListLoader`), décision du product
 * owner au sprint 3 ; l'ergonomie de /join sera reprise plus tard. */
export function LibrarySearch({ onSelect, load }: Props) {
  const [query, setQuery] = useState("");
  const { result, loading, error } = useLiveSearch(query, load);
  const results = result?.tracks ?? [];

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
      {error && <p className="error">{SEARCH_ERROR_MESSAGE}</p>}
      {result?.source === "most-played" && <p className="hint">Les plus chantées</p>}
      <ul className="library-search__results">
        {results.map((track) => (
          <li key={track.id}>
            <button type="button" onClick={() => onSelect(track)}>
              <strong>{track.artist}</strong> — {track.title}
              {!track.has_lyrics && <span className="hint"> (sans paroles)</span>}
            </button>
          </li>
        ))}
        {result && results.length === 0 && <li className="hint">Aucun résultat.</li>}
      </ul>
    </div>
  );
}
