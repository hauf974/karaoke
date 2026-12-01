export interface LrcLine {
  time: number;
  text: string;
}

export interface LyricsView {
  previous: string | null;
  current: string | null;
  next: string | null;
  /** Taux de remplissage de la ligne en cours, entre 0 et 1. */
  fill: number;
}

export interface SelectLyricsOptions {
  /** Plafond du temps de remplissage, pour ne pas étaler une ligne sur un long silence. */
  maxFillSeconds?: number;
  /** Secondes de remplissage estimées par caractère, borne haute à défaut d'indice meilleur. */
  charSeconds?: number;
}

const DEFAULT_MAX_FILL_SECONDS = 6;
const DEFAULT_CHAR_SECONDS = 0.09;

const EMPTY_VIEW: LyricsView = { previous: null, current: null, next: null, fill: 0 };

function textOrNull(text: string): string | null {
  return text.length > 0 ? text : null;
}

/**
 * Sélectionne les lignes précédente, en cours et suivante, et le taux de
 * remplissage de la ligne en cours, à partir d'une position de lecture.
 *
 * Fonction pure, sans état caché : la position peut sauter dans n'importe
 * quel sens (pause, changement de vitesse, déplacement) sans jamais produire
 * de résultat incohérent, puisque tout est recalculé à chaque appel.
 */
export function selectLyrics(
  lines: readonly LrcLine[],
  time: number,
  duration: number,
  options: SelectLyricsOptions = {},
): LyricsView {
  if (lines.length === 0) {
    return EMPTY_VIEW;
  }

  const maxFillSeconds = options.maxFillSeconds ?? DEFAULT_MAX_FILL_SECONDS;
  const charSeconds = options.charSeconds ?? DEFAULT_CHAR_SECONDS;
  const sorted = [...lines].sort((a, b) => a.time - b.time);

  let index = -1;
  for (let i = 0; i < sorted.length; i += 1) {
    if (sorted[i].time <= time) {
      index = i;
    } else {
      break;
    }
  }

  if (index === -1) {
    return { previous: null, current: null, next: textOrNull(sorted[0].text), fill: 0 };
  }

  const currentLine = sorted[index];
  const previousLine = index > 0 ? sorted[index - 1] : undefined;
  const nextLine = sorted[index + 1];
  const lineEnd = nextLine ? nextLine.time : duration;

  const estimatedByText = currentLine.text.length * charSeconds;
  const fillDuration = Math.min(
    Math.max(lineEnd - currentLine.time, 0),
    maxFillSeconds,
    estimatedByText > 0 ? estimatedByText : maxFillSeconds,
  );
  const fill = fillDuration > 0 ? Math.min(1, Math.max(0, (time - currentLine.time) / fillDuration)) : 1;

  return {
    previous: previousLine ? textOrNull(previousLine.text) : null,
    current: textOrNull(currentLine.text),
    next: nextLine ? textOrNull(nextLine.text) : null,
    fill,
  };
}
