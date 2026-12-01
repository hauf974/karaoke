import { useEffect, useState } from "react";
import { Space, TrackSummary, api } from "../api";
import { LibrarySearch } from "../components/LibrarySearch";
import { LoginGate } from "../components/LoginGate";
import { PlaybackControls } from "../components/PlaybackControls";
import { usePlayback } from "../player/usePlayback";
import { AgentsSection } from "./AgentsSection";
import { AudioEffectsSection } from "./AudioEffectsSection";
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
          <RequestsSection />
          <AgentsSection />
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

  const select = (selected: TrackSummary) => {
    send({ type: "load", track_id: selected.id });
  };

  return (
    <>
      <LibrarySearch onSelect={select} />
      <PlaybackControls state={state} send={send} track={track} />
    </>
  );
}
