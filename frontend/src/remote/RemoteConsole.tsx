import { ReactNode, useEffect, useLayoutEffect, useState } from "react";
import { EveningState, QueueEntry, TrackSummary, api } from "../api";
import { EveningPanel } from "../components/EveningPanel";
import { PlaybackControls } from "../components/PlaybackControls";
import { QueueList } from "../components/QueueList";
import { usePlayback } from "../player/usePlayback";
import { NO_EVENING_HINT } from "./messages";
import { REMOTE_ROOT_CLASS, addRootClass } from "./rootClass";
import { SearchTab } from "./SearchTab";
import { RemoteTab, TabBar, tabPanelId } from "./TabBar";

interface Props {
  onLogout: () => void;
  loggingOut: boolean;
}

/** Télécommande de l'animateur (section 8) : une page à hauteur d'écran, sans
 * défilement propre, et trois onglets dont seul le contenu défile. Les
 * onglets restent montés : la saisie, la position de défilement et les
 * connexions temps réel survivent au changement d'onglet. Les onglets Lecture
 * et Options reprennent les composants existants, refaits au sprint 4. */
export function RemoteConsole({ onLogout, loggingOut }: Props) {
  const { state, send } = usePlayback();
  const [tab, setTab] = useState<RemoteTab>("search");
  const [track, setTrack] = useState<TrackSummary | null>(null);
  const [evening, setEvening] = useState<EveningState | null>(null);
  const [queue, setQueue] = useState<QueueEntry[]>([]);
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [advancing, setAdvancing] = useState(false);

  // Avant le premier affichage : pas d'image intermédiaire centrée par body.
  useLayoutEffect(() => addRootClass(document.documentElement, REMOTE_ROOT_CLASS), []);

  // Reconstruit le titre en cours à partir de l'état partagé, pas d'une
  // sélection locale : il reste correct après un rechargement de la page ou
  // une reconnexion, et suit les chargements faits depuis un autre appareil.
  useEffect(() => {
    const trackId = state?.track_id ?? null;
    if (!trackId) {
      setTrack(null);
      return;
    }
    let cancelled = false;
    api.getTrack(trackId).then((value) => {
      if (!cancelled) {
        setTrack(value);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [state?.track_id]);

  useEffect(() => {
    if (!evening) {
      setQueue([]);
      return;
    }
    api
      .getQueue()
      .then(setQueue)
      .catch(() => setQueue([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [evening?.id, refreshSignal]);

  const refresh = () => setRefreshSignal((value) => value + 1);

  const advance = async () => {
    setAdvancing(true);
    try {
      await api.advanceQueue();
      refresh();
    } finally {
      setAdvancing(false);
    }
  };

  return (
    <div className="remote-shell">
      <main className="remote-main">
        <TabPanel tab="search" active={tab}>
          <SearchTab evening={evening} onQueueChange={refresh} />
        </TabPanel>
        <TabPanel tab="playback" active={tab} legacy>
          <PlaybackControls state={state} send={send} track={track} />
          {evening ? (
            <section className="queue-section">
              <h2>File d'attente</h2>
              <QueueList entries={queue} onChange={refresh} />
              <button type="button" disabled={advancing} onClick={advance}>
                Chanson suivante
              </button>
            </section>
          ) : (
            <p className="hint">{NO_EVENING_HINT}</p>
          )}
        </TabPanel>
        <TabPanel tab="options" active={tab} legacy>
          <EveningPanel evening={evening} onChange={setEvening} refreshSignal={refreshSignal} />
          <button type="button" onClick={onLogout} disabled={loggingOut}>
            {loggingOut ? "Déconnexion…" : "Se déconnecter"}
          </button>
        </TabPanel>
      </main>
      <TabBar active={tab} onChange={setTab} />
    </div>
  );
}

interface TabPanelProps {
  tab: RemoteTab;
  active: RemoteTab;
  // Composants d'avant le sprint 3, stylés comme dans une carte (`.card`)
  // jusqu'à leur refonte au sprint 4.
  legacy?: boolean;
  children: ReactNode;
}

/** Onglet masqué par `visibility` et non par `display: none` : un élément
 * sans boîte perd sa position de défilement dans certains navigateurs. */
function TabPanel({ tab, active, legacy = false, children }: TabPanelProps) {
  const hidden = tab !== active;
  const className = ["remote-panel", legacy && "remote-legacy", hidden && "remote-panel--hidden"]
    .filter(Boolean)
    .join(" ");
  return (
    <section id={tabPanelId(tab)} role="tabpanel" className={className} aria-hidden={hidden}>
      {children}
    </section>
  );
}
