import { FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, ImportJob, ImportStatus, api } from "../api";

const POLL_INTERVAL_MS = 5000;

const STATUS_LABELS: Record<ImportStatus, string> = {
  pending: "En attente",
  running: "En cours",
  done: "Terminé",
  error: "Erreur",
  lyrics_missing: "Paroles manquantes",
};

function reference(job: ImportJob): string {
  if (job.youtube_url) {
    return job.youtube_url;
  }
  return `${job.artist ?? ""} : ${job.title ?? ""}`;
}

function formatDate(value: string): string {
  return new Date(value).toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function ImportSection() {
  const [jobs, setJobs] = useState<ImportJob[]>([]);
  const [loadError, setLoadError] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setJobs(await api.listImports());
      setLoadError(false);
    } catch {
      setLoadError(true);
    }
  }, []);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  return (
    <section className="import-section">
      <h2>Import</h2>
      <ImportForm onCreated={refresh} />
      {loadError && <div className="error">Impossible de charger la liste des imports.</div>}
      <JobList jobs={jobs} />
    </section>
  );
}

function ImportForm({ onCreated }: { onCreated: () => Promise<void> }) {
  const [url, setUrl] = useState("");
  const [artist, setArtist] = useState("");
  const [title, setTitle] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const hasUrl = url.trim() !== "";
  const hasPair = artist.trim() !== "" && title.trim() !== "";

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!hasUrl && !hasPair) {
      setError("Indiquer une URL, ou à la fois l'artiste et le titre.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await api.createImport(
        hasUrl
          ? { youtube_url: url.trim() }
          : { artist: artist.trim(), title: title.trim() },
      );
      setUrl("");
      setArtist("");
      setTitle("");
      await onCreated();
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 422
          ? "Demande refusée : vérifier l'adresse (http ou https) ou l'artiste et le titre."
          : "Impossible de créer l'import.",
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={submit}>
      <label>
        Adresse de la vidéo
        <input
          type="url"
          placeholder="https://www.youtube.com/watch?v=…"
          value={url}
          onChange={(event) => setUrl(event.target.value)}
          disabled={submitting}
        />
      </label>
      <p className="hint">ou bien, à défaut d'adresse :</p>
      <div className="row">
        <label>
          Artiste
          <input
            value={artist}
            onChange={(event) => setArtist(event.target.value)}
            disabled={submitting || hasUrl}
          />
        </label>
        <label>
          Titre
          <input
            value={title}
            onChange={(event) => setTitle(event.target.value)}
            disabled={submitting || hasUrl}
          />
        </label>
      </div>
      <button type="submit" disabled={submitting}>
        {submitting ? "Envoi…" : "Lancer l'import"}
      </button>
      {error && <div className="error">{error}</div>}
    </form>
  );
}

function JobList({ jobs }: { jobs: ImportJob[] }) {
  if (jobs.length === 0) {
    return <p className="hint">Aucun import pour le moment.</p>;
  }
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Date</th>
            <th>Référence</th>
            <th>Statut</th>
            <th>Piste</th>
          </tr>
        </thead>
        <tbody>
          {jobs.map((job) => (
            <tr key={job.id}>
              <td>{formatDate(job.created_at)}</td>
              <td className="reference">{reference(job)}</td>
              <td>
                <span className={`status status-${job.status}`}>{STATUS_LABELS[job.status]}</span>
                {job.error_message && <div className="job-error">{job.error_message}</div>}
              </td>
              <td>{job.track_id !== null ? `n° ${job.track_id}` : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
