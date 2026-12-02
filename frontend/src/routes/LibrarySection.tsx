import { ChangeEvent, Fragment, useCallback, useEffect, useRef, useState } from "react";
import { AdminTrack, ApiError, TrackStatus, api } from "../api";

const STATUS_LABELS: Record<TrackStatus, string> = {
  ready: "Prête",
  lyrics_missing: "Paroles manquantes",
  to_check: "À vérifier",
};

const STATUS_OPTIONS: TrackStatus[] = ["ready", "lyrics_missing", "to_check"];

function formatDuration(seconds: number): string {
  const minutes = Math.floor(seconds / 60);
  const rest = Math.round(seconds % 60);
  return `${minutes}:${String(rest).padStart(2, "0")}`;
}

export function LibrarySection() {
  const [tracks, setTracks] = useState<AdminTrack[]>([]);
  const [loadError, setLoadError] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [lyricsEditingId, setLyricsEditingId] = useState<number | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setTracks(await api.listAdminTracks());
      setLoadError(false);
    } catch {
      setLoadError(true);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const remove = async (track: AdminTrack) => {
    if (!window.confirm(`Supprimer « ${track.artist} — ${track.title} » ?`)) {
      return;
    }
    setActionError(null);
    try {
      await api.deleteTrack(track.id);
      await refresh();
    } catch (err) {
      setActionError(
        err instanceof ApiError && err.status === 409
          ? "Cette piste est dans la file de la soirée en cours."
          : "Impossible de supprimer cette piste.",
      );
    }
  };

  const replace = async (track: AdminTrack, file: File) => {
    setActionError(null);
    try {
      await api.replaceTrack(track.id, file);
      await refresh();
    } catch (err) {
      setActionError(
        err instanceof ApiError
          ? `Remplacement refusé : ${err.message}`
          : "Impossible de remplacer cette piste.",
      );
    }
  };

  return (
    <section className="import-section">
      <h2>Bibliothèque</h2>
      {loadError && <div className="error">Impossible de charger la bibliothèque.</div>}
      {actionError && <div className="error">{actionError}</div>}
      {tracks.length === 0 ? (
        <p className="hint">Aucune piste pour le moment.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Artiste</th>
                <th>Titre</th>
                <th>Durée</th>
                <th>Statut</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {tracks.map((track) => (
                <Fragment key={track.id}>
                  {editingId === track.id ? (
                    <TrackEditRow
                      key={track.id}
                      track={track}
                      onCancel={() => setEditingId(null)}
                      onSaved={async () => {
                        setEditingId(null);
                        await refresh();
                      }}
                    />
                  ) : (
                    <TrackRow
                      key={`${track.id}-row`}
                      track={track}
                      onEdit={() => setEditingId(track.id)}
                      onDelete={() => remove(track)}
                      onReplace={(file) => replace(track, file)}
                      onToggleLyrics={() =>
                        setLyricsEditingId(lyricsEditingId === track.id ? null : track.id)
                      }
                      lyricsOpen={lyricsEditingId === track.id}
                    />
                  )}
                  {lyricsEditingId === track.id && (
                    <TrackLyricsRow
                      track={track}
                      onSaved={refresh}
                      onClose={() => setLyricsEditingId(null)}
                    />
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function TrackRow({
  track,
  onEdit,
  onDelete,
  onReplace,
  onToggleLyrics,
  lyricsOpen,
}: {
  track: AdminTrack;
  onEdit: () => void;
  onDelete: () => void;
  onReplace: (file: File) => void;
  onToggleLyrics: () => void;
  lyricsOpen: boolean;
}) {
  const fileInput = useRef<HTMLInputElement>(null);

  const pickFile = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (file) {
      onReplace(file);
    }
  };

  return (
    <tr>
      <td>{track.artist}</td>
      <td>{track.title}</td>
      <td>{formatDuration(track.duration_seconds)}</td>
      <td>
        <span className={`status status-${track.status}`}>{STATUS_LABELS[track.status]}</span>
      </td>
      <td>
        <button type="button" onClick={onEdit}>
          Éditer
        </button>
        <button type="button" onClick={onToggleLyrics}>
          {lyricsOpen ? "Fermer les paroles" : "Paroles"}
        </button>
        <button type="button" onClick={() => fileInput.current?.click()}>
          Remplacer
        </button>
        <input
          ref={fileInput}
          type="file"
          accept=".zip"
          hidden
          onChange={pickFile}
        />
        <button type="button" onClick={onDelete}>
          Supprimer
        </button>
      </td>
    </tr>
  );
}

function TrackLyricsRow({
  track,
  onSaved,
  onClose,
}: {
  track: AdminTrack;
  onSaved: () => Promise<void>;
  onClose: () => void;
}) {
  const [content, setContent] = useState("");
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .getLyricsContent(track.id)
      .then((value) => {
        if (!cancelled) {
          setContent(value.content);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoading(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [track.id]);

  const save = async () => {
    setBusy(true);
    setError(null);
    try {
      await api.updateLyricsContent(track.id, content);
      await onSaved();
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 422
          ? "Aucune ligne horodatée reconnue (format [mm:ss.cc]texte attendu)."
          : "Impossible d'enregistrer les paroles.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <tr>
      <td colSpan={5}>
        {loading ? (
          "Chargement…"
        ) : (
          <>
            <label>
              Paroles au format LRC
              <textarea
                className="textarea-field"
                rows={10}
                value={content}
                onChange={(event) => setContent(event.target.value)}
                disabled={busy}
              />
            </label>
            <button type="button" onClick={save} disabled={busy}>
              Enregistrer les paroles
            </button>
            <button type="button" onClick={onClose} disabled={busy}>
              Fermer
            </button>
            {error && <div className="error">{error}</div>}
          </>
        )}
      </td>
    </tr>
  );
}

function TrackEditRow({
  track,
  onCancel,
  onSaved,
}: {
  track: AdminTrack;
  onCancel: () => void;
  onSaved: () => Promise<void>;
}) {
  const [artist, setArtist] = useState(track.artist);
  const [title, setTitle] = useState(track.title);
  const [status, setStatus] = useState<TrackStatus>(track.status);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const save = async () => {
    if (!artist.trim() || !title.trim()) {
      setError("L'artiste et le titre ne peuvent pas être vides.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.updateTrack(track.id, { artist: artist.trim(), title: title.trim(), status });
      await onSaved();
    } catch {
      setError("Impossible d'enregistrer ces modifications.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <tr>
      <td>
        <input value={artist} onChange={(event) => setArtist(event.target.value)} />
      </td>
      <td>
        <input value={title} onChange={(event) => setTitle(event.target.value)} />
      </td>
      <td>{formatDuration(track.duration_seconds)}</td>
      <td>
        <select value={status} onChange={(event) => setStatus(event.target.value as TrackStatus)}>
          {STATUS_OPTIONS.map((option) => (
            <option key={option} value={option}>
              {STATUS_LABELS[option]}
            </option>
          ))}
        </select>
      </td>
      <td>
        <button type="button" onClick={save} disabled={busy}>
          Enregistrer
        </button>
        <button type="button" onClick={onCancel} disabled={busy}>
          Annuler
        </button>
        {error && <div className="error">{error}</div>}
      </td>
    </tr>
  );
}
