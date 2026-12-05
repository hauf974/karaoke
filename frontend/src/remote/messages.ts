import { ApiError } from "../api";
import { clientErrorMessage } from "../client/messages";

/** Rappel affiché partout où la télécommande a besoin d'une soirée ouverte. */
export const NO_EVENING_HINT = "Aucune soirée en cours : ouvrez-la dans l'onglet Options.";

/** Message d'un refus de demande d'ajout : le texte du cahier pour un code
 * connu (même route et mêmes codes que le client), sinon le message lisible
 * de l'API (« Saisie invalide. », par exemple). */
export function requestErrorMessage(err: unknown): string {
  if (!(err instanceof ApiError)) {
    return "Erreur inattendue.";
  }
  return err.code ? clientErrorMessage(err.detail) : err.message;
}

/** Message d'un refus d'action de la télécommande : le texte de l'API
 * (« Ce chanteur a déjà 3 chansons en attente », par exemple), sinon un
 * message générique (coupure réseau). */
export function actionErrorMessage(err: unknown): string {
  return err instanceof ApiError ? err.message : "Action impossible, réessayez.";
}
