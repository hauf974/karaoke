import { useCallback, useEffect, useRef, useState } from "react";
import { QueueEntry, api } from "../api";
import { EveningSnapshot, NO_EVENING, loadEveningSnapshot } from "./eveningSnapshot";
import {
  INITIAL_SYNC,
  SnapshotSyncEvent,
  acceptsReload,
  pollingAllowed,
  snapshotSyncReducer,
} from "./snapshotSync";

const POLL_INTERVAL_MS = 15_000;

/** Soirée, file et chanson en cours, relues après chaque action de la
 * télécommande (`refresh`), à chaque changement de piste (fin naturelle
 * détectée par l'écran), à la reconnexion et, faute de diffusion temps réel
 * de la file, toutes les 15 secondes (ajouts des clients en mode autonome).
 * Une coupure réseau garde le dernier état connu ; une relecture dépassée
 * par un affichage local ou un envoi est ignorée (`snapshotSync.ts`). */
export function useEveningSnapshot(trackId: number | null, online: boolean) {
  const [snapshot, setSnapshot] = useState<EveningSnapshot>(NO_EVENING);
  const [signal, setSignal] = useState(0);
  const [sending, setSending] = useState(false);
  // Lu par les relectures en vol : une référence, pas un état figé au rendu.
  const sync = useRef(INITIAL_SYNC);
  const refresh = useCallback(() => setSignal((value) => value + 1), []);

  const mark = (event: SnapshotSyncEvent) => {
    sync.current = snapshotSyncReducer(sync.current, event);
  };

  useEffect(() => {
    if (!pollingAllowed(sync.current)) {
      return; // relu à la fin de l'envoi, quand `sending` repasse à faux
    }
    let cancelled = false;
    const load = () => {
      const startedAt = sync.current.generation;
      loadEveningSnapshot(api)
        .then((value) => {
          if (!cancelled && acceptsReload(sync.current, startedAt)) {
            setSnapshot(value);
          }
        })
        .catch(() => undefined);
    };
    load();
    const timer = setInterval(load, POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [signal, trackId, online, sending]);

  // Ordre affiché tout de suite (dépôt, tri, annulation), avant la relecture.
  const showQueue = useCallback((queue: QueueEntry[]) => {
    mark("shown");
    setSnapshot((value) => ({ ...value, queue }));
  }, []);

  /** Affiche `queue` et envoie `action` ; aucune relecture ne s'applique
   * pendant l'envoi, puis la file est relue. */
  const sendQueue = useCallback(
    async (queue: QueueEntry[], action: () => Promise<unknown>) => {
      showQueue(queue);
      mark("sendStart");
      setSending(true);
      try {
        await action();
      } finally {
        mark("sendEnd");
        setSending(false);
      }
    },
    [showQueue],
  );

  return { ...snapshot, sending, refresh, showQueue, sendQueue };
}
