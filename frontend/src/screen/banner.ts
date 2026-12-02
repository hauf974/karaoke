import type { AnnouncementPublic, DisplaySettings, NextUp } from "../api";

/**
 * Choisit le texte à afficher dans le bandeau du haut (section 7 du cahier
 * des charges), ou `null` quand rien ne doit s'afficher (bandeau désactivé,
 * pause entre deux annonces, aucune annonce éligible). Logique pure, sans
 * minuterie ni accès réseau, pour rester testable sans navigateur : le
 * composant appelant lui fournit le temps écoulé et le temps restant.
 */
export interface SelectBannerArgs {
  announcements: readonly AnnouncementPublic[];
  nextUp: NextUp | null;
  remainingSeconds: number | null;
  elapsedMs: number;
  settings: DisplaySettings;
}

export function selectBannerText(args: SelectBannerArgs): string | null {
  const { announcements, nextUp, remainingSeconds, elapsedMs, settings } = args;
  if (!settings.banner_enabled) {
    return null;
  }

  // Sur les dernières secondes (fenêtre réglable), l'annonce du chanteur
  // suivant remplace tout le reste, sans conditionner la rotation des
  // annonces à cet instant.
  if (
    nextUp &&
    remainingSeconds !== null &&
    remainingSeconds <= settings.next_singer_lead_seconds
  ) {
    return `À suivre : ${nextUp.singer_name} avec ${nextUp.title}`;
  }

  if (announcements.length === 0) {
    return null;
  }

  const slotSeconds = settings.announcement_display_seconds + settings.announcement_pause_seconds;
  if (slotSeconds <= 0) {
    return null;
  }
  const cycleSeconds = slotSeconds * announcements.length;
  const elapsedSeconds = (elapsedMs / 1000) % cycleSeconds;
  const index = Math.floor(elapsedSeconds / slotSeconds);
  const positionInSlot = elapsedSeconds - index * slotSeconds;

  if (positionInSlot >= settings.announcement_display_seconds) {
    return null; // pause entre deux annonces
  }
  return announcements[index].text;
}
