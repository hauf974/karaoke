import { useEffect, useState } from "react";
import { AlertChannel, api } from "../api";

/** Canal d'alerte (section 6.4, section 9) : un seul actif à la fois. Les

 * secrets propres à chaque canal (jetons, SMTP) viennent de l'environnement
 * du serveur, jamais de ce réglage. Mise en forme minimale, affinée au
 * jalon 6 comme les autres sections d'administration. */
export function AlertSection() {
  const [channel, setChannel] = useState<AlertChannel>("none");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.getSettings().then((settings) => setChannel(settings.alert_channel));
  }, []);

  const change = async (value: AlertChannel) => {
    setBusy(true);
    try {
      const settings = await api.updateSettings({ alert_channel: value });
      setChannel(settings.alert_channel);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="import-section">
      <h2>Canal d'alerte</h2>
      <p className="hint">
        Prévient d'une demande en erreur ou à vérifier, ou de l'absence d'agent de
        traitement connecté. Les identifiants (jeton Telegram, paramètres de
        messagerie) se configurent dans le fichier d'environnement du serveur.
      </p>
      <label>
        Canal actif
        <select
          value={channel}
          onChange={(event) => change(event.target.value as AlertChannel)}
          disabled={busy}
        >
          <option value="none">Aucun</option>
          <option value="email">Messagerie</option>
          <option value="telegram">Telegram</option>
        </select>
      </label>
    </section>
  );
}
