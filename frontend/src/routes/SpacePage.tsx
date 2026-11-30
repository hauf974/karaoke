import { FormEvent, useEffect, useState } from "react";
import { ApiError, Me, Space, api } from "../api";

interface Props {
  space: Space;
  title: string;
}

export function SpacePage({ space, title }: Props) {
  const [me, setMe] = useState<Me | null>(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    api
      .me(space)
      .then((value) => setMe(value))
      .catch(() => setMe(null))
      .finally(() => setChecking(false));
  }, [space]);

  if (checking) {
    return <div className="card">Chargement…</div>;
  }

  if (!me) {
    return <LoginForm space={space} title={title} onLogin={setMe} />;
  }

  return <Connected space={space} title={title} me={me} onLogout={() => setMe(null)} />;
}

function LoginForm({
  space,
  title,
  onLogin,
}: {
  space: Space;
  title: string;
  onLogin: (me: Me) => void;
}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const value = await api.login(space, username, password);
      onLogin(value);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setError("Identifiant ou mot de passe incorrect.");
      } else {
        setError("Erreur de connexion.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form className="card" onSubmit={submit}>
      <h1>{title}</h1>
      <label>
        Identifiant
        <input
          type="text"
          autoComplete="username"
          value={username}
          onChange={(event) => setUsername(event.target.value)}
          required
        />
      </label>
      <label>
        Mot de passe
        <input
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          required
        />
      </label>
      <button type="submit" disabled={submitting}>
        {submitting ? "Connexion…" : "Se connecter"}
      </button>
      {error && <div className="error">{error}</div>}
    </form>
  );
}

function Connected({
  space,
  title,
  me,
  onLogout,
}: {
  space: Space;
  title: string;
  me: Me;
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
    <div className="card">
      <h1>{title}</h1>
      <p>
        Connecté en tant que <strong>{me.user}</strong>.
      </p>
      <p>Jalon 0 : espace protégé. Les fonctionnalités viennent dans les jalons suivants.</p>
      <button type="button" onClick={logout} disabled={busy}>
        {busy ? "Déconnexion…" : "Se déconnecter"}
      </button>
    </div>
  );
}
