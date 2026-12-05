import { useEffect, useRef, useState } from "react";
import { createLiveSearch } from "./liveSearch";

export const SEARCH_DELAY_MS = 250;

/** Enveloppe React de `createLiveSearch` : relance `run` à chaque changement de
 * `query`. `null` désactive la recherche et vide son résultat (section « Dans
 * les paroles » refermée). Le dernier résultat reste affiché pendant la
 * requête suivante, pour éviter un clignotement à chaque lettre. */
export function useLiveSearch<T>(
  query: string | null,
  run: (query: string) => Promise<T>,
): { result: T | null; loading: boolean } {
  const [result, setResult] = useState<T | null>(null);
  const [loading, setLoading] = useState(false);
  // `run` lu au moment de la requête : une fonction recréée à chaque rendu ne
  // relance rien.
  const runRef = useRef(run);
  runRef.current = run;
  const [search] = useState(() =>
    createLiveSearch<T>({
      delayMs: SEARCH_DELAY_MS,
      run: (value) => runRef.current(value),
      onStart: () => setLoading(true),
      onResult: (value) => {
        setResult(value);
        setLoading(false);
      },
      onError: () => setLoading(false),
    }),
  );

  useEffect(() => {
    if (query === null) {
      search.cancel();
      setResult(null);
      setLoading(false);
      return;
    }
    search.update(query);
  }, [query, search]);

  useEffect(() => search.cancel, [search]);

  return { result, loading };
}
