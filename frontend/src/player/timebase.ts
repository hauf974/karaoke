/**
 * Base de temps d'une piste : permet de calculer la position de lecture (en
 * secondes dans la piste) à partir de l'horloge du contexte audio, sans jamais
 * utiliser `performance.now()` ni un compteur d'images. `ctx.currentTime` gèle
 * pendant une suspension du contexte (pause), ce qui rend cette arithmétique
 * valable sans accumulateur de pause séparé.
 */
export interface Timebase {
  readonly offsetAtStart: number;
  readonly startedAtContextTime: number;
  readonly speed: number;
}

export function createTimebase(
  offsetSeconds: number,
  contextTime: number,
  speed: number,
): Timebase {
  return { offsetAtStart: offsetSeconds, startedAtContextTime: contextTime, speed };
}

export function positionAt(timebase: Timebase, contextTime: number): number {
  return timebase.offsetAtStart + (contextTime - timebase.startedAtContextTime) * timebase.speed;
}

/** Change de vitesse sans discontinuité : fige la position courante puis repart avec la nouvelle vitesse. */
export function rebase(timebase: Timebase, contextTime: number, newSpeed: number): Timebase {
  return createTimebase(positionAt(timebase, contextTime), contextTime, newSpeed);
}

/**
 * Position réellement entendue par le chanteur, pour caler les paroles :
 * retire le retard introduit par l'étage de tonalité (bloc H, nul tant qu'il
 * est désactivé ou contourné) et par la sortie audio, puis applique la
 * correction manuelle de synchronisation de la piste (`lyrics_offset_ms`,
 * positive si les paroles doivent être retardées par rapport au son).
 */
export function audiblePosition(
  rawPosition: number,
  latenciesSeconds: number,
  lyricsOffsetSeconds: number,
): number {
  return Math.max(0, rawPosition - latenciesSeconds - lyricsOffsetSeconds);
}
