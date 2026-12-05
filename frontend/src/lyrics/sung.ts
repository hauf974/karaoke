/**
 * Découpe la ligne en cours en partie déjà chantée et partie restante, selon
 * le taux de remplissage (entre 0 et 1) calculé par `selectLyrics`.
 *
 * Les deux parties sont rendues dans un seul flux de texte : une ligne qui
 * passe sur plusieurs rangées se colore donc dans l'ordre de lecture, rangée
 * par rangée, ce qu'une découpe géométrique de la ligne entière (`clip-path`)
 * ne permet pas. Le remplissage avance d'un caractère à la fois.
 */
export function splitSung(text: string | null, fill: number): [string, string] {
  if (!text) {
    return ["", ""];
  }
  const clamped = Math.min(1, Math.max(0, fill));
  const k = Math.round(clamped * text.length);
  return [text.slice(0, k), text.slice(k)];
}
