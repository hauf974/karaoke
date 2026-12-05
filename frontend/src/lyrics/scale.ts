/**
 * Nombre de caractères qu'une ligne affiche à pleine taille avant d'être
 * réduite, pour la ligne en cours et pour ses voisines (précédente, suivante).
 *
 * Calibré sur l'écran le plus étroit visé (4:3), à partir des tailles de
 * police de styles.css (7vh et 4.2vh) sur 90vw de large, en comptant environ
 * 0,62 em par caractère en graisse 800 : la ligne en cours tient alors
 * sur deux rangées, ses voisines aussi. Valeurs un peu en dessous de ce calcul
 * par prudence, la police réelle du PC du kiosque n'étant pas connue ici.
 */
export const CURRENT_LINE_COMFORTABLE_CHARS = 48;
export const SIDE_LINE_COMFORTABLE_CHARS = 72;

/**
 * Facteur de taille de police (entre 0 et 1) d'une ligne de paroles.
 *
 * Une ligne courte garde sa pleine taille. Au-delà de `comfortableChars`, la
 * taille décroît comme la racine carrée de l'excès de longueur : le nombre de
 * rangées après retour à la ligne croît alors comme la racine de la longueur,
 * pendant que la hauteur de chaque rangée décroît d'autant. La hauteur totale
 * de la ligne reste donc bornée quelle que soit sa longueur, ce qui garantit
 * que le bloc de paroles ne déborde jamais sur le bandeau ni sur le QR code.
 * Une réduction proportionnelle (1/longueur) bornerait aussi la hauteur, mais
 * rendrait les longues lignes illisibles bien plus vite.
 */
export function lyricScale(text: string | null, comfortableChars: number): number {
  const length = text?.trim().length ?? 0;
  return length <= comfortableChars ? 1 : Math.sqrt(comfortableChars / length);
}
