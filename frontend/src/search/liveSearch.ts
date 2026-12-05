/** Recherche relancée à chaque lettre (section 5), sans React : testable avec
 * de faux minuteurs.
 *
 * Deux garde-fous : un court délai anti-rafale (une saisie rapide ne lance
 * qu'une requête, celle de la dernière lettre), et un jeton par requête (une
 * réponse lente, arrivée après une saisie plus récente, est ignorée au lieu
 * d'écraser les bons résultats). */
export interface LiveSearchOptions<T> {
  delayMs: number;
  run: (query: string) => Promise<T>;
  onStart?: () => void;
  onResult: (result: T) => void;
  onError?: (error: unknown) => void;
}

export interface LiveSearch {
  /** Programme une recherche pour cette saisie, en annulant la précédente. */
  update: (query: string) => void;
  /** Abandonne la recherche programmée et ignore celle en vol. */
  cancel: () => void;
}

export function createLiveSearch<T>(options: LiveSearchOptions<T>): LiveSearch {
  let timer: ReturnType<typeof setTimeout> | undefined;
  let latest = 0;

  const cancel = () => {
    clearTimeout(timer);
    latest += 1;
  };

  const update = (query: string) => {
    cancel();
    const token = latest;
    timer = setTimeout(() => {
      options.onStart?.();
      options.run(query).then(
        (result) => {
          if (token === latest) {
            options.onResult(result);
          }
        },
        (error) => {
          if (token === latest) {
            options.onError?.(error);
          }
        },
      );
    }, options.delayMs);
  };

  return { update, cancel };
}
