import { useEffect, useReducer, useRef, useState } from "react";
import { createLiveSearch } from "./liveSearch";

export const SEARCH_DELAY_MS = 250;
export const SEARCH_ERROR_MESSAGE = "Recherche impossible, réessayez.";

export interface LiveSearchState<T> {
  result: T | null;
  loading: boolean;
  error: boolean;
}

export type LiveSearchEvent<T> =
  | { type: "start" }
  | { type: "result"; result: T }
  | { type: "error" }
  | { type: "disable" };

export const IDLE_SEARCH = { result: null, loading: false, error: false } as const;

/** États de la recherche, en fonction pure. Le dernier résultat reste affiché
 * pendant la requête suivante (pas de clignotement à chaque lettre), mais une
 * erreur l'efface : des résultats périmés passeraient pour ceux de la saisie.
 * `disable` (saisie `null`) revient à l'état vide. */
export function liveSearchReducer<T>(
  state: LiveSearchState<T>,
  event: LiveSearchEvent<T>,
): LiveSearchState<T> {
  switch (event.type) {
    case "start":
      return { ...state, loading: true };
    case "result":
      return { result: event.result, loading: false, error: false };
    case "error":
      return { result: null, loading: false, error: true };
    case "disable":
      return IDLE_SEARCH;
  }
}

/** Enveloppe React de `createLiveSearch` : relance `run` à chaque changement de
 * `query` ; `null` désactive la recherche (section « Dans les paroles »
 * refermée). */
export function useLiveSearch<T>(
  query: string | null,
  run: (query: string) => Promise<T>,
): LiveSearchState<T> {
  const [state, dispatch] = useReducer(liveSearchReducer<T>, IDLE_SEARCH);
  // `run` lu au moment de la requête : une fonction recréée à chaque rendu ne
  // relance rien.
  const runRef = useRef(run);
  runRef.current = run;
  const [search] = useState(() =>
    createLiveSearch<T>({
      delayMs: SEARCH_DELAY_MS,
      run: (value) => runRef.current(value),
      onStart: () => dispatch({ type: "start" }),
      onResult: (result) => dispatch({ type: "result", result }),
      onError: () => dispatch({ type: "error" }),
    }),
  );

  useEffect(() => {
    if (query === null) {
      search.cancel();
      dispatch({ type: "disable" });
      return;
    }
    search.update(query);
  }, [query, search]);

  useEffect(() => search.cancel, [search]);

  return state;
}
