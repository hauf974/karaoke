import { useState } from "react";
import { actionErrorMessage } from "./messages";

/** Action de la télécommande : bouton désactivé pendant l'appel, message
 * lisible en cas de refus. `run` renvoie vrai si l'action a réussi. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const run = async (action: () => Promise<unknown>): Promise<boolean> => {
    setBusy(true);
    setError(null);
    try {
      await action();
      return true;
    } catch (err) {
      setError(actionErrorMessage(err));
      return false;
    } finally {
      setBusy(false);
    }
  };

  return { busy, error, run };
}
