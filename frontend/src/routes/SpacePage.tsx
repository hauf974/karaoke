import { useState } from "react";
import { Space, api } from "../api";
import { LoginGate } from "../components/LoginGate";
import { AgentsSection } from "./AgentsSection";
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
        </>
      ) : (
        <p>Les fonctionnalités de la télécommande viennent dans les jalons suivants.</p>
      )}
      <button type="button" onClick={logout} disabled={busy}>
        {busy ? "Déconnexion…" : "Se déconnecter"}
      </button>
    </div>
  );
}
