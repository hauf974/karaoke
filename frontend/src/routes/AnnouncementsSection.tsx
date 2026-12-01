import { FormEvent, useCallback, useEffect, useState } from "react";
import { Announcement, api } from "../api";

function formatDate(value: string): string {
  return new Date(value).toLocaleString("fr-FR", {
    day: "2-digit",
    month: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function AnnouncementsSection() {
  const [announcements, setAnnouncements] = useState<Announcement[]>([]);
  const [loadError, setLoadError] = useState(false);

  const refresh = useCallback(async () => {
    try {
      setAnnouncements(await api.listAnnouncements());
      setLoadError(false);
    } catch {
      setLoadError(true);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const toggleActive = async (announcement: Announcement) => {
    await api.updateAnnouncement(announcement.id, { active: !announcement.active });
    await refresh();
  };

  const remove = async (id: number) => {
    await api.deleteAnnouncement(id);
    await refresh();
  };

  return (
    <section className="announcements-section">
      <h2>Annonces</h2>
      <AnnouncementForm onCreated={refresh} />
      {loadError && <div className="error">Impossible de charger les annonces.</div>}
      {announcements.length === 0 ? (
        <p className="hint">Aucune annonce pour le moment.</p>
      ) : (
        <ul className="announcement-list">
          {announcements.map((announcement) => (
            <li key={announcement.id}>
              <span className={announcement.active ? "" : "announcement-inactive"}>
                {announcement.text}
              </span>
              {(announcement.starts_at || announcement.ends_at) && (
                <span className="hint">
                  {" "}
                  ({announcement.starts_at ? formatDate(announcement.starts_at) : "…"}
                  {" → "}
                  {announcement.ends_at ? formatDate(announcement.ends_at) : "…"})
                </span>
              )}
              <button type="button" onClick={() => toggleActive(announcement)}>
                {announcement.active ? "Désactiver" : "Activer"}
              </button>
              <button type="button" onClick={() => remove(announcement.id)}>
                Supprimer
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function AnnouncementForm({ onCreated }: { onCreated: () => Promise<void> }) {
  const [text, setText] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const trimmed = text.trim();
    if (!trimmed) {
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      await api.createAnnouncement({ text: trimmed });
      setText("");
      await onCreated();
    } catch {
      setError("Impossible de créer l'annonce (120 caractères maximum).");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={submit}>
      <label>
        Texte de l'annonce
        <input
          value={text}
          maxLength={120}
          onChange={(event) => setText(event.target.value)}
          disabled={submitting}
        />
      </label>
      <button type="submit" disabled={submitting}>
        Ajouter
      </button>
      {error && <div className="error">{error}</div>}
    </form>
  );
}
