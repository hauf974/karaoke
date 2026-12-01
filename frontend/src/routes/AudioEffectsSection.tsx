import { useEffect, useState } from "react";
import { api } from "../api";

/** Réglage d'administration de l'étage de tonalité et de vitesse (bloc H),
 * désactivé par défaut et marqué bêta : un traitement du signal dans le
 * navigateur, à essayer hors soirée avant de s'en servir en public. */
export function AudioEffectsSection() {
  const [enabled, setEnabled] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.getSettings().then((settings) => setEnabled(settings.audio_effects_enabled));
  }, []);

  const toggle = async () => {
    setBusy(true);
    try {
      const settings = await api.updateSettings({ audio_effects_enabled: !enabled });
      setEnabled(settings.audio_effects_enabled);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="import-section">
      <h2>Réglages audio</h2>
      <p className="hint">
        Bêta : la tonalité et la vitesse reposent sur un traitement du signal dans le
        navigateur. À essayer hors soirée avant de s'en servir en public.
      </p>
      <label>
        <input type="checkbox" checked={enabled} onChange={toggle} disabled={busy} />
        {" "}
        Activer la tonalité et la vitesse dans la télécommande
      </label>
    </section>
  );
}
