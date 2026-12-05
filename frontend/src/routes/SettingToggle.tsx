import { useEffect, useState } from "react";
import { AdminSettings, api } from "../api";

// Réglages d'administration de type oui ou non.
type BooleanSetting = {
  [K in keyof AdminSettings]: AdminSettings[K] extends boolean ? K : never;
}[keyof AdminSettings];

interface Props {
  setting: BooleanSetting;
  label: string;
}

/** Case à cocher liée à un réglage booléen de /admin, enregistrée à chaque
 * changement. */
export function SettingToggle({ setting, label }: Props) {
  const [checked, setChecked] = useState(false);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.getSettings().then((settings) => setChecked(settings[setting]));
  }, [setting]);

  const toggle = async () => {
    setBusy(true);
    try {
      const settings = await api.updateSettings({ [setting]: !checked });
      setChecked(settings[setting]);
    } finally {
      setBusy(false);
    }
  };

  return (
    <label>
      <input type="checkbox" checked={checked} onChange={toggle} disabled={busy} />
      {" "}
      {label}
    </label>
  );
}
