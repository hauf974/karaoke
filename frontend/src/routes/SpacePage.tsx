import { useState } from "react";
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
  const [selected, setSelected] = useState<TrackSummary | null>(null);

  const select = (track: TrackSummary) => {
    setSelected(track);
    send({ type: "load", track_id: track.id });
  };

  return (
    <>
      <LibrarySearch onSelect={select} />
      {selected && (
        <p className="hint">
          En cours : {selected.artist} — {selected.title}
        </p>
      )}
      <PlaybackControls state={state} send={send} trackId={state?.track_id ?? selected?.id ?? null} />
    </>
  );
}
