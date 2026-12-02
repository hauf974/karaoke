import { FormEvent, useCallback, useEffect, useState } from "react";
import { ApiError, ImportJob, ImportStatus, LocalAgent, SongRequestChannel, api } from "../api";
import { parseBatchImportText } from "./batchImportParse";

const POLL_INTERVAL_MS = 5000;

const STATUS_LABELS: Record<ImportStatus, string> = {
  pending: "En attente",
  running: "En cours",
  done: "Terminé",
  error: "Erreur",
  lyrics_missing: "Paroles manquantes",
  to_check: "À vérifier",
  blocked: "Bloquée",
};

const RETRYABLE: ImportStatus[] = ["error", "to_check"];
const BLOCKABLE: ImportStatus[] = ["pending", "error", "to_check"];

const CHANNEL_LABELS: Record<SongRequestChannel, string> = {
  admin: "Administration",
  animator: "Animateur",
  client: "Client",
  batch: "Lot",
};

function agentLabel(job: ImportJob, agents: LocalAgent[]): string {
  if (!job.assigned_agent_id) {
    return "";
  }
  const agent = agents.find((candidate) => candidate.id === job.assigned_agent_id);
  return agent ? agent.name : job.assigned_agent_id.slice(0, 8);
}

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

export function RequestsSection() {
  const [jobs, setJobs] = useState<ImportJob[]>([]);
  const [agents, setAgents] = useState<LocalAgent[]>([]);
  const [loadError, setLoadError] = useState(false);
  const [statusFilter, setStatusFilter] = useState<ImportStatus | "">("");
  const [channelFilter, setChannelFilter] = useState<SongRequestChannel | "">("");
  const [actionError, setActionError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [loadedJobs, loadedAgents] = await Promise.all([
        api.listImports({
          status: statusFilter || undefined,
          channel: channelFilter || undefined,
        }),
        api.listAgents(),
      ]);
      setJobs(loadedJobs);
      setAgents(loadedAgents);
      setLoadError(false);
    } catch {
      setLoadError(true);
    }
  }, [statusFilter, channelFilter]);

  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), POLL_INTERVAL_MS);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const runAction = async (action: () => Promise<unknown>) => {
    setActionError(null);
    try {
      await action();
      await refresh();
    } catch {
      setActionError("Action impossible dans l'état actuel de cette demande.");
    }
  };

  return (
    <section className="import-section">
      <h2>Demandes</h2>
      <RequestForm onCreated={refresh} />
      <BatchImportForm onCreated={refresh} />
      <div className="row">
        <label>
          Statut
          <select
            value={statusFilter}
            onChange={(event) => setStatusFilter(event.target.value as ImportStatus | "")}
          >
            <option value="">Tous</option>
            {Object.entries(STATUS_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Canal
          <select
            value={channelFilter}
            onChange={(event) => setChannelFilter(event.target.value as SongRequestChannel | "")}
          >
            <option value="">Tous</option>
            {Object.entries(CHANNEL_LABELS).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {loadError && <div className="error">Impossible de charger la liste des demandes.</div>}
      {actionError && <div className="error">{actionError}</div>}
      <JobList jobs={jobs} agents={agents} onAction={runAction} />
    </section>
  );
}

function RequestForm({ onCreated }: { onCreated: () => Promise<void> }) {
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
          : "Impossible de créer la demande.",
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
        {submitting ? "Envoi…" : "Ajouter la demande"}
      </button>
      {error && <div className="error">{error}</div>}
    </form>
  );
}

function BatchImportForm({ onCreated }: { onCreated: () => Promise<void> }) {
  const [text, setText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [parseErrors, setParseErrors] = useState<string[]>([]);
  const [result, setResult] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const { items, errors } = parseBatchImportText(text);
    setParseErrors(errors);
    setResult(null);
    if (items.length === 0) {
      return;
    }
    setSubmitting(true);
    try {
      const created = await api.createImportBatch(items);
      setResult(`${created.length} demande(s) créée(s).`);
      setText("");
      await onCreated();
    } catch {
      setResult("Impossible de créer ce lot de demandes.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={submit}>
      <label>
        Lot de demandes (une par ligne, hors soirée)
        <textarea
          className="textarea-field"
          rows={4}
          placeholder={"Une adresse par ligne, ou « Artiste - Titre »…"}
          value={text}
          onChange={(event) => setText(event.target.value)}
          disabled={submitting}
        />
      </label>
      <button type="submit" disabled={submitting || !text.trim()}>
        {submitting ? "Envoi…" : "Créer le lot"}
      </button>
      {parseErrors.map((message) => (
        <div className="error" key={message}>
          {message}
        </div>
      ))}
      {result && <p className="hint">{result}</p>}
    </form>
  );
}

function JobList({
  jobs,
  agents,
  onAction,
}: {
  jobs: ImportJob[];
  agents: LocalAgent[];
  onAction: (action: () => Promise<unknown>) => Promise<void>;
}) {
  if (jobs.length === 0) {
    return <p className="hint">Aucune demande pour le moment.</p>;
  }
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Date</th>
            <th>Référence</th>
            <th>Canal</th>
            <th>Statut</th>
            <th>Agent</th>
            <th>Piste</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {jobs.map((job) => (
            <tr key={job.id}>
              <td>{formatDate(job.created_at)}</td>
              <td className="reference">{reference(job)}</td>
              <td>{CHANNEL_LABELS[job.channel]}</td>
              <td>
                <span className={`status status-${job.status}`}>{STATUS_LABELS[job.status]}</span>
                {job.error_message && <div className="job-error">{job.error_message}</div>}
              </td>
              <td>{agentLabel(job, agents)}</td>
              <td>{job.track_id !== null ? `n° ${job.track_id}` : ""}</td>
              <td>
                {RETRYABLE.includes(job.status) && (
                  <button type="button" onClick={() => onAction(() => api.retryImport(job.id))}>
                    Relancer
                  </button>
                )}
                {BLOCKABLE.includes(job.status) && (
                  <button type="button" onClick={() => onAction(() => api.blockImport(job.id))}>
                    Bloquer
                  </button>
                )}
                {job.status === "blocked" && (
                  <button type="button" onClick={() => onAction(() => api.unblockImport(job.id))}>
                    Débloquer
                  </button>
                )}
                <button
                  type="button"
                  onClick={() => {
                    if (window.confirm("Retirer définitivement cette demande ?")) {
                      void onAction(() => api.deleteImport(job.id));
                    }
                  }}
                >
                  Retirer
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
