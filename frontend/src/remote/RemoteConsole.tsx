import { ReactNode, useEffect, useLayoutEffect, useState } from "react";
import { TrackSummary, api } from "../api";
import { usePlayback } from "../player/usePlayback";
import { AutoSortBar } from "./AutoSortBar";
import { NO_EVENING_HINT } from "./messages";
import { NowPlayingCard } from "./NowPlayingCard";
import { OptionsTab } from "./OptionsTab";
import { QueueBoard } from "./QueueBoard";
import { REMOTE_ROOT_CLASS, addRootClass } from "./rootClass";
import { SearchTab } from "./SearchTab";
import { RemoteTab, TabBar, tabPanelId } from "./TabBar";
import { useEveningSnapshot } from "./useEveningSnapshot";

interface Props {
  onLogout: () => void;
  loggingOut: boolean;
}

/** Télécommande de l'animateur (section 8) : une page à hauteur d'écran, sans
 * défilement propre, et trois onglets dont seul le contenu défile. Les
 * onglets restent montés : la saisie, la position de défilement et les
 * connexions temps réel survivent au changement d'onglet. */
export function RemoteConsole({ onLogout, loggingOut }: Props) {
  const { state, send, connected, lost } = usePlayback();
  const [tab, setTab] = useState<RemoteTab>("search");
  const [track, setTrack] = useState<TrackSummary | null>(null);
  const trackId = state?.track_id ?? null;
  const { evening, queue, current, sending, refresh, showQueue, sendQueue } = useEveningSnapshot(
    trackId,
    connected,
  );
  // Compteur des actions sur la file autres que le tri : chacune retire
  // l'offre « Annuler » du dernier tri, qui ne refléterait plus la file.
  const [queueActions, setQueueActions] = useState(0);
  const noteQueueAction = () => setQueueActions((value) => value + 1);
  const queueChanged = () => {
    noteQueueAction();
    refresh();
  };

  // Avant le premier affichage : pas d'image intermédiaire centrée par body.
  useLayoutEffect(() => addRootClass(document.documentElement, REMOTE_ROOT_CLASS), []);

  // Reconstruit le titre en cours à partir de l'état partagé, pas d'une
  // sélection locale : il reste correct après un rechargement de la page ou
  // une reconnexion, et suit les chargements faits depuis un autre appareil.
  useEffect(() => {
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
  }, [trackId]);

  return (
    <div className="remote-shell">
      {lost && (
        <p className="remote-banner" role="alert">
          Connexion perdue
        </p>
      )}
      <main className="remote-main">
        <TabPanel tab="search" active={tab}>
          <SearchTab evening={evening} onQueueChange={queueChanged} />
        </TabPanel>
        <TabPanel tab="playback" active={tab}>
          <NowPlayingCard
            state={state}
            send={send}
            online={connected}
            track={track}
            current={current}
            queue={queue}
            onQueueChange={queueChanged}
          />
          <h2 className="remote-heading">File d'attente</h2>
          {evening ? (
            <QueueBoard
              queue={queue}
              sending={sending}
              sendQueue={sendQueue}
              onQueueAction={noteQueueAction}
              onQueueChange={queueChanged}
              onRefresh={refresh}
            />
          ) : (
            <p className="hint">{NO_EVENING_HINT}</p>
          )}
        </TabPanel>
        <TabPanel tab="options" active={tab}>
          <OptionsTab
            evening={evening}
            track={track}
            onEveningChange={refresh}
            onLogout={onLogout}
            loggingOut={loggingOut}
          />
        </TabPanel>
      </main>
      <AutoSortBar
        hidden={tab !== "playback"}
        disabled={!evening || queue.length < 2 || sending}
        queueActions={queueActions}
        onSorted={showQueue}
        onQueueChange={refresh}
      />
      <TabBar active={tab} onChange={setTab} />
    </div>
  );
}

interface TabPanelProps {
  tab: RemoteTab;
  active: RemoteTab;
  children: ReactNode;
}

/** Onglet masqué par `visibility` et non par `display: none` : un élément
 * sans boîte perd sa position de défilement dans certains navigateurs. */
function TabPanel({ tab, active, children }: TabPanelProps) {
  const hidden = tab !== active;
  const className = hidden ? "remote-panel remote-panel--hidden" : "remote-panel";
  return (
    <section id={tabPanelId(tab)} role="tabpanel" className={className} aria-hidden={hidden}>
      {children}
    </section>
  );
}
