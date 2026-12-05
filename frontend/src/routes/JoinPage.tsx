import { FormEvent, useEffect, useState } from "react";
import { ApiError, ClientMine, ClientState, TrackSummary, api } from "../api";
import { LibrarySearch } from "../components/LibrarySearch";
import { clientErrorMessage, clientStatusMessage, REQUEST_CREATED_MESSAGE } from "../client/messages";
import { readJoinCode } from "../client/joinUrl";
import { makeTrackListLoader } from "../search/trackList";

// Section 5 : « Les plus chantées » si le champ est vide, comme la télécommande.
const loadClientTrackList = makeTrackListLoader({
  mostPlayed: api.clientMostPlayed,
  search: api.searchClientTracks,
});

/** Interface client du mode autonome (section 2, section 5) : pas de mot de

 * passe, pas de file visible, une action par écran. Jamais enveloppée dans
 * `LoginGate` : l'identité du client est le cookie d'appareil posé par le
 * serveur, pas une session animateur ou administrateur. */
export function JoinPage() {
  const [state, setState] = useState<ClientState | null>(null);
  const [loading, setLoading] = useState(true);

  const refresh = () => api.getClientState().then(setState);

  useEffect(() => {
    refresh().finally(() => setLoading(false));
  }, []);

  if (loading) {
    return <div className="card">Chargement…</div>;
  }
  if (!state) {
    return <div className="card">Connexion impossible. Réessayez.</div>;
  }

  const statusMessage = clientStatusMessage(state);
  if (statusMessage) {
    return (
      <div className="card join-card">
        <h1>Karaoké LTN</h1>
        <p>{statusMessage}</p>
      </div>
    );
  }

  if (!state.registered) {
    return <JoinForm onJoined={setState} />;
  }

  return <ClientConsole state={state} onStateChange={setState} />;
}

function JoinForm({ onJoined }: { onJoined: (state: ClientState) => void }) {
  const [code] = useState(() => readJoinCode(window.location.search) ?? "");
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim()) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const state = await api.joinClient(code, name.trim());
      onJoined(state);
    } catch (err) {
      setError(err instanceof ApiError ? clientErrorMessage(err.detail) : "Erreur de connexion.");
    } finally {
      setBusy(false);
    }
  };

  if (!code) {
    return (
      <div className="card join-card">
        <h1>Karaoké LTN</h1>
        <p>Lien invalide. Scannez le QR code affiché à l'écran.</p>
      </div>
    );
  }

  return (
    <form className="card join-card" onSubmit={submit}>
      <h1>Karaoké LTN</h1>
      <label>
        Votre prénom
        <input
          autoFocus
          value={name}
          onChange={(event) => setName(event.target.value)}
          placeholder="Prénom…"
          required
        />
      </label>
      {error && <p className="error">{error}</p>}
      <button type="submit" disabled={busy}>
        {busy ? "Connexion…" : "Continuer"}
      </button>
    </form>
  );
}

function ClientConsole({
  state,
  onStateChange,
}: {
  state: ClientState;
  onStateChange: (state: ClientState) => void;
}) {
  const [mine, setMine] = useState<ClientMine | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [requestDraft, setRequestDraft] = useState<{ artist: string; title: string } | null>(
    null,
  );

  const refreshMine = () => api.getClientMine().then(setMine).catch(() => undefined);

  useEffect(() => {
    refreshMine();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const addTrack = async (track: TrackSummary) => {
    setFeedback(null);
    try {
      await api.addToClientQueue(track.id);
      setFeedback(`« ${track.title} » a été ajouté.`);
      refreshMine();
      // L'ajout peut faire basculer « accepting » (heure de fin, section 3) :
      // on relit l'état partagé plutôt que de le présumer.
      api.getClientState().then(onStateChange).catch(() => undefined);
    } catch (err) {
      setFeedback(err instanceof ApiError ? clientErrorMessage(err.detail) : "Erreur inattendue.");
    }
  };

  const createRequest = async (artist: string, title: string) => {
    setFeedback(null);
    try {
      await api.createClientRequest(artist, title);
      setFeedback(REQUEST_CREATED_MESSAGE);
      setRequestDraft(null);
      refreshMine();
    } catch (err) {
      setFeedback(err instanceof ApiError ? clientErrorMessage(err.detail) : "Erreur inattendue.");
    }
  };

  return (
    <div className="card join-card">
      <h1>Bonjour {state.singer_name}</h1>
      {!state.accepting && (
        <p className="hint">Dernière chanson passée, merci !</p>
      )}
      {feedback && <p className="hint">{feedback}</p>}
      <LibrarySearch load={loadClientTrackList} onSelect={addTrack} />
      <AbsentTrackPrompt onRequest={(artist, title) => setRequestDraft({ artist, title })} />
      {requestDraft && (
        <RequestConfirm
          artist={requestDraft.artist}
          title={requestDraft.title}
          onConfirm={() => createRequest(requestDraft.artist, requestDraft.title)}
          onCancel={() => setRequestDraft(null)}
        />
      )}
      {mine && mine.queue.length > 0 && (
        <section>
          <h2>Mes titres en attente</h2>
          <ul>
            {mine.queue.map((entry) => (
              <li key={entry.id}>
                {entry.artist} — {entry.title}
              </li>
            ))}
          </ul>
        </section>
      )}
      {mine && mine.requests.length > 0 && (
        <section>
          <h2>Mes demandes en cours</h2>
          <ul>
            {mine.requests.map((request) => (
              <li key={request.id}>
                {request.artist} — {request.title}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}

function AbsentTrackPrompt({
  onRequest,
}: {
  onRequest: (artist: string, title: string) => void;
}) {
  const [artist, setArtist] = useState("");
  const [title, setTitle] = useState("");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (!artist.trim() || !title.trim()) {
      return;
    }
    onRequest(artist.trim(), title.trim());
    setArtist("");
    setTitle("");
  };

  return (
    <form className="join-request-form" onSubmit={submit}>
      <p className="hint">Votre titre n'est pas dans la liste ?</p>
      <label>
        Artiste
        <input value={artist} onChange={(event) => setArtist(event.target.value)} />
      </label>
      <label>
        Titre
        <input value={title} onChange={(event) => setTitle(event.target.value)} />
      </label>
      <button type="submit">Demander ce titre</button>
    </form>
  );
}

function RequestConfirm({
  artist,
  title,
  onConfirm,
  onCancel,
}: {
  artist: string;
  title: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div className="join-request-confirm">
      <p>
        Demander <strong>{artist}</strong> — {title} ?
      </p>
      <button type="button" onClick={onConfirm}>
        Confirmer
      </button>
      <button type="button" onClick={onCancel}>
        Annuler
      </button>
    </div>
  );
}
