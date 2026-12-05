import { useEffect, useState } from "react";
import { EveningState, TrackSummary, api } from "../api";
import { AddToQueueForm } from "../components/AddToQueueForm";
import { keepLyricsOpen, makeTrackListLoader } from "../search/trackList";
import { SEARCH_ERROR_MESSAGE, useLiveSearch } from "../search/useLiveSearch";
import { NO_EVENING_HINT } from "./messages";
import { RequestForm } from "./RequestForm";
import { Sheet } from "./Sheet";
import { TrackRow } from "./TrackRow";

const loadTrackList = makeTrackListLoader({
  mostPlayed: api.mostPlayed,
  search: api.searchTracks,
});

const NOTICE_MS = 4000;

type OpenSheet = { kind: "add"; track: TrackSummary } | { kind: "request" } | null;

interface Props {
  evening: EveningState | null;
  onQueueChange: () => void;
}

/** Onglet Recherche de la télécommande (sections 5 et 8). */
export function SearchTab({ evening, onQueueChange }: Props) {
  const [query, setQuery] = useState("");
  const [lyricsOpen, setLyricsOpen] = useState(false);
  const [sheet, setSheet] = useState<OpenSheet>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const lyricsVisible = keepLyricsOpen(lyricsOpen, query);
  const { result: list, error: listError } = useLiveSearch(query, loadTrackList);
  const { result: lyricsTracks, error: lyricsError } = useLiveSearch(
    lyricsVisible ? query.trim() : null,
    api.searchLyrics,
  );

  useEffect(() => {
    if (!lyricsVisible) {
      setLyricsOpen(false);
    }
  }, [lyricsVisible]);

  useEffect(() => {
    if (!notice) {
      return;
    }
    const timer = setTimeout(() => setNotice(null), NOTICE_MS);
    return () => clearTimeout(timer);
  }, [notice]);

  const selectTrack = (track: TrackSummary) => setSheet({ kind: "add", track });
  const closeSheet = () => setSheet(null);

  return (
    <div className="search-tab">
      <input
        type="search"
        className="search-tab__field"
        aria-label="Chercher un titre ou un artiste"
        placeholder="Titre ou artiste…"
        value={query}
        onChange={(event) => setQuery(event.target.value)}
        enterKeyHint="search"
        autoComplete="off"
      />

      {list?.source === "most-played" && <h2 className="search-tab__heading">Les plus chantées</h2>}
      {list && (
        <ul className="track-list" aria-label="Résultats">
          {list.tracks.map((track) => (
            <TrackRow key={track.id} track={track} onSelect={selectTrack} />
          ))}
        </ul>
      )}
      {list?.tracks.length === 0 && (
        <p className="hint">
          {list.source === "most-played"
            ? "Aucune chanson chantée pour l'instant : tapez un titre ou un artiste."
            : "Aucun titre ni artiste ne correspond."}
        </p>
      )}
      {listError && <p className="error">{SEARCH_ERROR_MESSAGE}</p>}

      <div className="search-tab__more">
        <button type="button" className="secondary-button" onClick={() => setSheet({ kind: "request" })}>
          Faire une demande d'ajout
        </button>
        {query.trim() !== "" && !lyricsVisible && (
          <button type="button" className="secondary-button" onClick={() => setLyricsOpen(true)}>
            Élargir la recherche aux paroles
          </button>
        )}
      </div>

      {lyricsVisible && (
        <section className="search-tab__lyrics" aria-label="Dans les paroles">
          <h2 className="search-tab__heading">Dans les paroles</h2>
          {lyricsTracks && (
            <ul className="track-list">
              {lyricsTracks.map((track) => (
                <TrackRow key={track.id} track={track} onSelect={selectTrack} />
              ))}
            </ul>
          )}
          {lyricsTracks?.length === 0 && <p className="hint">Aucune parole ne correspond.</p>}
          {lyricsError && <p className="error">{SEARCH_ERROR_MESSAGE}</p>}
        </section>
      )}

      {notice && (
        <p className="search-tab__notice" role="status">
          {notice}
        </p>
      )}

      {sheet?.kind === "add" && (
        <Sheet title="Ajouter à la file" onClose={closeSheet}>
          {evening ? (
            <AddToQueueForm
              track={sheet.track}
              accepting={evening.accepting}
              onAdded={(singerName) => {
                closeSheet();
                setNotice(`« ${sheet.track.title} » ajouté pour ${singerName}.`);
                onQueueChange();
              }}
            />
          ) : (
            <p className="hint">{NO_EVENING_HINT}</p>
          )}
        </Sheet>
      )}
      {sheet?.kind === "request" && (
        <Sheet title="Demande d'ajout" onClose={closeSheet}>
          <RequestForm
            onSent={(message) => {
              closeSheet();
              setNotice(message);
            }}
          />
        </Sheet>
      )}
    </div>
  );
}
