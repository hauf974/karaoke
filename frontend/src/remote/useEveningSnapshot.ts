import { useCallback, useEffect, useState } from "react";
import { QueueEntry, api } from "../api";
import { EveningSnapshot, NO_EVENING, loadEveningSnapshot } from "./eveningSnapshot";

const POLL_INTERVAL_MS = 15_000;

/** Soirée, file et chanson en cours, relues après chaque action de la
 * télécommande (`refresh`), à chaque changement de piste (fin naturelle
 * détectée par l'écran), à la reconnexion et, faute de diffusion temps réel
 * de la file, toutes les 15 secondes (ajouts des clients en mode autonome).
 * Une coupure réseau garde le dernier état connu. */
export function useEveningSnapshot(trackId: number | null, online: boolean) {
  const [snapshot, setSnapshot] = useState<EveningSnapshot>(NO_EVENING);
  const [signal, setSignal] = useState(0);
  const refresh = useCallback(() => setSignal((value) => value + 1), []);

  useEffect(() => {
    let cancelled = false;
    const load = () =>
      loadEveningSnapshot(api)
        .then((value) => {
          if (!cancelled) {
            setSnapshot(value);
          }
        })
        .catch(() => undefined);
    load();
    const timer = setInterval(load, POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [signal, trackId, online]);

  // Ordre affiché tout de suite après un glisser-déposer, avant la relecture.
  const showQueue = useCallback(
    (queue: QueueEntry[]) => setSnapshot((value) => ({ ...value, queue })),
    [],
  );

  return { ...snapshot, refresh, showQueue };
}
