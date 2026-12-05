import { SettingToggle } from "./SettingToggle";

/** Réglages du déroulement de la soirée : mode de fonctionnement (section 9),
 * animateur par défaut ou autonome supervisé où les clients s'inscrivent via
 * le QR code affiché sur /screen, et tri automatique à l'ajout (section 3). */
export function ModeSection() {
  return (
    <section className="import-section">
      <h2>Mode de fonctionnement</h2>
      <p className="hint">
        En mode autonome, le QR code apparaît sur l'écran et les clients ajoutent
        eux-mêmes leurs titres, sans intervention de l'animateur.
      </p>
      <SettingToggle setting="autonomous_mode" label="Activer le mode autonome supervisé" />
      <p className="hint">
        Tri automatique à l'ajout : chaque nouvelle chanson prend sa place selon la règle
        d'équité. Désactivé, elle s'ajoute en fin de file.
      </p>
      <SettingToggle setting="queue_auto_sort_on_add" label="Tri automatique à l'ajout" />
    </section>
  );
}
