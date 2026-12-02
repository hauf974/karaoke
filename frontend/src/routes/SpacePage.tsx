import { useEffect, useState } from "react";
import { EveningState, QueueEntry, Space, TrackSummary, api } from "../api";
import { AddToQueueForm } from "../components/AddToQueueForm";
import { EveningPanel } from "../components/EveningPanel";
import { LibrarySearch } from "../components/LibrarySearch";
import { LoginGate } from "../components/LoginGate";
import { PlaybackControls } from "../components/PlaybackControls";
import { QueueList } from "../components/QueueList";
import { usePlayback } from "../player/usePlayback";
import { AgentsSection } from "./AgentsSection";
import { AlertSection } from "./AlertSection";
import { AnnouncementsSection } from "./AnnouncementsSection";
import { AudioEffectsSection } from "./AudioEffectsSection";
import { LibrarySection } from "./LibrarySection";
import { ModeSection } from "./ModeSection";
import { RequestsSection } from "./RequestsSection";

interface Props {
  space: Space;
  title: string;
}

export function SpacePage({ space, title }: Props) {
  return (
    <LoginGate space={space} title={title}>
      {(_me, logout) => <Connected space={space} title={title} onLogout={logout} />}
    </LoginGate>
  );
}

function Connected({
  space,
  title,
  onLogout,
}: {
  space: Space;
  title: string;
  onLogout: () => void;
}) {
  const [busy, setBusy] = useState(false);

  const logout = async () => {
    setBusy(true);
    try {
      await api.logout(space);
      onLogout();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={space === "admin" ? "card wide" : "card"}>
      <h1>{title}</h1>
      <p>Session {space} ouverte.</p>
      {space === "admin" ? (
        <>
          <ModeSection />
          <RequestsSection />
          <LibrarySection />
          <AgentsSection />
          <AnnouncementsSection />
          <AlertSection />
          <AudioEffectsSection />
        </>
      ) : (
        <RemoteConsole />
      )}
      <button type="button" onClick={logout} disabled={busy}>
        {busy ? "Déconnexion…" : "Se déconnecter"}
      </button>
    </div>
  );
}

function RemoteConsole() {
  const { state, send } = usePlayback();
  const [track, setTrack] = useState<TrackSummary | null>(null);
  const [evening, setEvening] = useState<EveningState | null>(null);
  const [queue, setQueue] = useState<QueueEntry[]>([]);
  const [pendingTrack, setPendingTrack] = useState<TrackSummary | null>(null);
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [advancing, setAdvancing] = useState(false);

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
    <>
      <EveningPanel evening={evening} onChange={setEvening} refreshSignal={refreshSignal} />
      {evening && (
        <>
          {pendingTrack ? (
            <AddToQueueForm
              track={pendingTrack}
              onAdded={() => {
                setPendingTrack(null);
                refresh();
              }}
              onCancel={() => setPendingTrack(null)}
            />
          ) : (
            <LibrarySearch onSelect={setPendingTrack} />
          )}
          <section className="queue-section">
            <h2>File d'attente</h2>
            <QueueList entries={queue} onChange={refresh} />
            <button type="button" disabled={advancing} onClick={advance}>
              Chanson suivante
            </button>
          </section>
        </>
      )}
      <PlaybackControls state={state} send={send} track={track} />
    </>
  );
}
