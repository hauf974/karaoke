import { FormEvent, useState } from "react";
import { ApiError, api } from "../api";
import { REQUEST_CREATED_MESSAGE, clientErrorMessage } from "../client/messages";

/** « Faire une demande d'ajout » (section 5) : deux champs et « Envoyer ».
 * Même route côté serveur que le client (règles et codes d'erreur
 * identiques), d'où les mêmes messages. */
export function RequestForm({ onSent }: { onSent: (message: string) => void }) {
  const [artist, setArtist] = useState("");
  const [title, setTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const ready = artist.trim() !== "" && title.trim() !== "";

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!ready) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.createRemoteRequest(artist.trim(), title.trim());
      onSent(REQUEST_CREATED_MESSAGE);
    } catch (err) {
      setError(err instanceof ApiError ? clientErrorMessage(err.detail) : "Erreur inattendue.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form className="request-form" onSubmit={submit}>
      <label>
        Artiste
        <input value={artist} onChange={(event) => setArtist(event.target.value)} enterKeyHint="next" />
      </label>
      <label>
        Titre
        <input value={title} onChange={(event) => setTitle(event.target.value)} enterKeyHint="send" />
      </label>
      {error && <p className="error">{error}</p>}
      <button type="submit" className="sheet__action" disabled={busy || !ready}>
        Envoyer
      </button>
    </form>
  );
}
