import type { ApiErrorDetail, ClientState } from "../api";

const NOT_AUTONOMOUS_MESSAGE = "Mode non disponible actuellement.";
const NO_EVENING_MESSAGE = "Aucune soirée en cours.";

/** Page de statu quo (section 2, décision du jalon 5) : pas de formulaire tant

 * que le mode autonome n'est pas actif et qu'une soirée n'est pas ouverte. */
export function clientStatusMessage(
  state: Pick<ClientState, "autonomous_mode" | "evening_open">,
): string | null {
  if (!state.autonomous_mode) {
    return NOT_AUTONOMOUS_MESSAGE;
  }
  if (!state.evening_open) {
    return NO_EVENING_MESSAGE;
  }
  return null;
}

/** Message volontairement vague (section 5) : pas de délai annoncé. */
export const REQUEST_CREATED_MESSAGE =
  "Demande prise en compte : le titre sera prochainement disponible.";

const DEFAULT_LIMIT = 3;

/** Traduit le code d'erreur renvoyé par `/api/client/*` dans le texte exact du

 * cahier des charges. */
export function clientErrorMessage(detail: ApiErrorDetail | undefined): string {
  switch (detail?.code) {
    case "queue_limit": {
      const limit = typeof detail.limit === "number" ? detail.limit : DEFAULT_LIMIT;
      return `Vous avez déjà ${limit} chansons en attente !`;
    }
    case "duplicate_track":
      return "Ce titre est déjà chanté ou déjà en attente ce soir.";
    case "evening_full":
      return "Dernière chanson passée, merci !";
    case "wrong_code":
      return "Code invalide. Rescannez le QR code affiché à l'écran.";
    case "not_autonomous":
      return NOT_AUTONOMOUS_MESSAGE;
    case "no_evening":
      return NO_EVENING_MESSAGE;
    case "not_registered":
      return "Votre inscription a expiré. Rescannez le QR code pour vous réinscrire.";
    case "track_exists":
      return "Ce titre est déjà dans la bibliothèque : cherchez-le pour l'ajouter directement.";
    default:
      return "Une erreur est survenue. Réessayez.";
  }
}
