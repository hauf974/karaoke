import { useState } from "react";
import { Space, api } from "../api";
import { LoginGate } from "../components/LoginGate";
import { RemoteConsole } from "../remote/RemoteConsole";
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

  if (space === "remote") {
    return <RemoteConsole onLogout={logout} loggingOut={busy} />;
  }

  return (
    <div className="card wide">
      <h1>{title}</h1>
      <p>Session {space} ouverte.</p>
      <ModeSection />
      <RequestsSection />
      <LibrarySection />
      <AgentsSection />
      <AnnouncementsSection />
      <AlertSection />
      <AudioEffectsSection />
      <button type="button" onClick={logout} disabled={busy}>
        {busy ? "Déconnexion…" : "Se déconnecter"}
      </button>
    </div>
  );
}
