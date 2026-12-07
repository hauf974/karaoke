/**
 * Règles d'affichage des paroles, reprises de la fenêtre « Lecture » de
 * l'application de bureau « Karaoke LTN » (seul le comportement est repris,
 * pas l'aspect) :
 *
 * - la ligne en cours est la dernière dont le début est passé, à 50 ms près ;
 * - avec un minutage au mot, chaque mot se colore quand il COMMENCE (20 ms
 *   d'avance), sans remplissage progressif du mot, et reste coloré jusqu'à la
 *   ligne suivante ;
 * - sans minutage au mot, la ligne se remplit de gauche à droite sur une durée
 *   estimée à 0,5 s par mot (au moins 1,2 s), plafonnée à l'écart avec la
 *   ligne suivante, puis reste entièrement colorée jusqu'à la ligne suivante ;
 * - décompte « ● ● ● » pendant les 3 dernières secondes d'un passage
 *   instrumental d'au moins 4 s (mesuré de la fin estimée de la ligne en
 *   cours au début de la suivante).
 */
export interface LrcWord {
  text: string;
  /** Début du mot, en secondes. */
  start: number;
  end: number;
}

export interface LrcLine {
  time: number;
  /** Texte de la ligne ; vide pour une ligne de silence (passage instrumental). */
  text: string;
  /** Minutage au mot, absent ou vide quand il n'existe pas pour cette ligne. */
  words?: readonly LrcWord[] | null;
}

export interface ViewWord {
  text: string;
  sung: boolean;
}

/**
 * Pour chaque ligne : `null` s'il n'y a pas de ligne à cet endroit, une chaîne
 * vide pour une ligne de silence (affichée « ♪ ♪ ♪ »), le texte sinon.
 */
export interface LyricsView {
  previous: string | null;
  current: string | null;
  next: string | null;
  /** Rang de la ligne en cours dans les paroles, -1 avant la première. */
  index: number;
  /** Taux de remplissage de la ligne en cours, entre 0 et 1 (sans minutage au mot). */
  fill: number;
  /** Mots de la ligne en cours, avec leur état, quand elle a un minutage au mot. */
  words: ViewWord[] | null;
  /** Nombre de points du décompte (3, 2 ou 1) ; 0 quand il n'y en a pas. */
  countdown: number;
}

/** Tolérance sur le début d'une ligne : elle passe en cours un peu avant son heure. */
export const LINE_TOLERANCE_SECONDS = 0.05;
/** Tolérance sur le début d'un mot. */
export const WORD_TOLERANCE_SECONDS = 0.02;
/** Estimation du chant sans minutage au mot. */
export const SECONDS_PER_WORD = 0.5;
export const MIN_ESTIMATED_LINE_SECONDS = 1.2;
export const MIN_LINE_SECONDS = 0.4;
/** Durée supposée de la dernière ligne quand la durée de la piste est inconnue. */
export const UNKNOWN_END_LINE_SECONDS = 8;
/** Passage instrumental à partir duquel le décompte est affiché. */
export const LONG_GAP_SECONDS = 4;
/** Durée du décompte : un point par seconde restante. */
export const COUNTDOWN_SECONDS = 3;

export const EMPTY_VIEW: LyricsView = {
  previous: null,
  current: null,
  next: null,
  index: -1,
  fill: 0,
  words: null,
  countdown: 0,
};

function countWords(text: string): number {
  return text.match(/\S+/g)?.length ?? 0;
}

function hasWords(line: LrcLine | undefined): line is LrcLine & { words: readonly LrcWord[] } {
  return (line?.words?.length ?? 0) > 0;
}

/** Rang de la ligne en cours à la position `time` (-1 avant la première). */
export function lineIndexAt(lines: readonly LrcLine[], time: number): number {
  let index = -1;
  for (let i = 0; i < lines.length; i += 1) {
    if (lines[i].time <= time + LINE_TOLERANCE_SECONDS) {
      index = i;
    } else {
      break;
    }
  }
  return index;
}

/**
 * Durée pendant laquelle la ligne `index` est chantée. Avec un minutage au
 * mot : jusqu'à la fin de son dernier mot. Sinon : estimation à 0,5 s par mot
 * (au moins 1,2 s), sans dépasser l'écart avec la ligne suivante (ou la fin de
 * la piste).
 */
export function singingDuration(lines: readonly LrcLine[], index: number, duration: number): number {
  const line = lines[index];
  if (hasWords(line)) {
    return Math.max(MIN_LINE_SECONDS, line.words[line.words.length - 1].end - line.time);
  }
  const nextTime =
    index + 1 < lines.length
      ? lines[index + 1].time
      : duration > 0
        ? duration
        : line.time + UNKNOWN_END_LINE_SECONDS;
  const estimated = Math.max(MIN_ESTIMATED_LINE_SECONDS, countWords(line.text) * SECONDS_PER_WORD);
  return Math.max(MIN_LINE_SECONDS, Math.min(nextTime - line.time, estimated));
}

/**
 * Nombre de points du décompte avant une reprise après un long passage
 * instrumental : 0 hors décompte, sinon 3, 2 ou 1 selon les secondes restantes.
 */
export function countdownDots(
  lines: readonly LrcLine[],
  index: number,
  time: number,
  duration: number,
): number {
  const next = lines[index + 1];
  if (!next) {
    return 0;
  }
  const singingEnd = index >= 0 ? lines[index].time + singingDuration(lines, index, duration) : 0;
  const wait = next.time - time;
  const longGap = next.time - singingEnd >= LONG_GAP_SECONDS && time >= singingEnd;
  if (wait > 0 && wait <= COUNTDOWN_SECONDS && longGap) {
    return Math.ceil(wait);
  }
  return 0;
}

/**
 * Sélectionne les lignes précédente, en cours et suivante, l'état de la ligne
 * en cours (mots colorés ou taux de remplissage) et le décompte, à partir
 * d'une position de lecture.
 *
 * Fonction pure, sans état caché : la position peut sauter dans n'importe
 * quel sens (pause, changement de vitesse, déplacement) sans jamais produire
 * de résultat incohérent, puisque tout est recalculé à chaque appel. Les
 * lignes doivent être triées par temps (le serveur les trie).
 */
export function selectLyrics(
  lines: readonly LrcLine[],
  time: number,
  duration: number,
): LyricsView {
  if (lines.length === 0) {
    return EMPTY_VIEW;
  }

  const index = lineIndexAt(lines, time);
  const countdown = countdownDots(lines, index, time, duration);

  if (index === -1) {
    return { ...EMPTY_VIEW, next: lines[0].text, countdown };
  }

  const current = lines[index];
  const previous = index > 0 ? lines[index - 1] : undefined;
  const next = lines[index + 1];

  if (hasWords(current)) {
    return {
      previous: previous?.text ?? null,
      current: current.text,
      next: next?.text ?? null,
      index,
      fill: 0,
      words: current.words.map((word) => ({
        text: word.text,
        sung: time >= word.start - WORD_TOLERANCE_SECONDS,
      })),
      countdown,
    };
  }

  const fill = Math.min(
    1,
    Math.max(0, (time - current.time) / singingDuration(lines, index, duration)),
  );
  return {
    previous: previous?.text ?? null,
    current: current.text,
    next: next?.text ?? null,
    index,
    fill,
    words: null,
    countdown,
  };
}

/**
 * Deux vues identiques pour l'affichage ? Sert à ne pas redessiner l'écran à
 * chaque image quand rien ne change (pause, passage instrumental).
 */
export function sameView(a: LyricsView, b: LyricsView): boolean {
  if (
    a.previous !== b.previous ||
    a.current !== b.current ||
    a.next !== b.next ||
    a.index !== b.index ||
    a.fill !== b.fill ||
    a.countdown !== b.countdown
  ) {
    return false;
  }
  if (a.words === null || b.words === null) {
    return a.words === b.words;
  }
  return (
    a.words.length === b.words.length &&
    a.words.every((word, i) => word.text === b.words![i].text && word.sung === b.words![i].sung)
  );
}
