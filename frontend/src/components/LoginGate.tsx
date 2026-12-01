import { FormEvent, ReactNode, useEffect, useState } from "react";
import { ApiError, Me, Space, api } from "../api";

interface Props {
  space: Space;
  title: string;
  children: (me: Me, logout: () => void) => ReactNode;
}

/** Affiche le formulaire de mot de passe tant que la session n'est pas ouverte,
 * puis délègue l'affichage à `children`. Partagé par /admin, /remote et /screen. */
export function LoginGate({ space, title, children }: Props) {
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

  return <>{children(me, () => setMe(null))}</>;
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
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const value = await api.login(space, password);
      onLogin(value);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setError("Mot de passe incorrect.");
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
        Mot de passe
        <input
          type="password"
          autoComplete="current-password"
          autoFocus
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
