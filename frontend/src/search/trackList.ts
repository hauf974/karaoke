import type { TrackSummary } from "../api";

/** Champ vide : « Les plus chantées » ; sinon la recherche classée (section 5). */
export type TrackListSource = "most-played" | "search";

export interface TrackList {
  source: TrackListSource;
  tracks: TrackSummary[];
}

export function isBlankQuery(query: string): boolean {
  return query.trim() === "";
}

export function trackListSource(query: string): TrackListSource {
  return isBlankQuery(query) ? "most-played" : "search";
}

/** Charge la liste qui correspond à la saisie. Une saisie vide n'appelle
 * jamais la recherche : elle renverrait toute la bibliothèque. */
export function makeTrackListLoader(sources: {
  mostPlayed: () => Promise<TrackSummary[]>;
  search: (query: string) => Promise<TrackSummary[]>;
}): (query: string) => Promise<TrackList> {
  return async (query) => {
    const source = trackListSource(query);
    const tracks =
      source === "most-played" ? await sources.mostPlayed() : await sources.search(query.trim());
    return { source, tracks };
  };
}

/** La section « Dans les paroles » ne s'ouvre qu'au bouton ; une saisie vidée
 * la referme. */
export function keepLyricsOpen(open: boolean, query: string): boolean {
  return open && !isBlankQuery(query);
}
