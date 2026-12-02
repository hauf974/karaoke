import { useEffect, useState } from "react";
import { api } from "../api";

/** Réglage du mode de fonctionnement (section 9) : animateur par défaut, ou
 * autonome supervisé où les clients s'inscrivent via le QR code affiché sur
 * /screen. Mise en forme minimale, affinée au jalon 6 comme les autres
 * sections d'administration. */
export function ModeSection() {
  const [autonomous, setAutonomous] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.getSettings().then((settings) => setAutonomous(settings.autonomous_mode));
  }, []);

  const toggle = async () => {
    setBusy(true);
    try {
      const settings = await api.updateSettings({ autonomous_mode: !autonomous });
      setAutonomous(settings.autonomous_mode);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="import-section">
      <h2>Mode de fonctionnement</h2>
      <p className="hint">
        En mode autonome, le QR code apparaît sur l'écran et les clients ajoutent
        eux-mêmes leurs titres, sans intervention de l'animateur.
      </p>
      <label>
        <input type="checkbox" checked={autonomous} onChange={toggle} disabled={busy} />
        {" "}
        Activer le mode autonome supervisé
      </label>
    </section>
  );
}
