import { SettingToggle } from "./SettingToggle";

/** Réglage d'administration de l'étage de tonalité et de vitesse (bloc H),
 * désactivé par défaut et marqué bêta : un traitement du signal dans le
 * navigateur, à essayer hors soirée avant de s'en servir en public. */
export function AudioEffectsSection() {
  return (
    <section className="import-section">
      <h2>Réglages audio</h2>
      <p className="hint">
        Bêta : la tonalité et la vitesse reposent sur un traitement du signal dans le
        navigateur. À essayer hors soirée avant de s'en servir en public.
      </p>
      <SettingToggle
        setting="audio_effects_enabled"
        label="Activer la tonalité et la vitesse dans la télécommande"
      />
    </section>
  );
}
