export const SEMITONES_MIN = -10;
export const SEMITONES_MAX = 10;
export const SPEED_MIN = 0.7;
export const SPEED_MAX = 1.3;
export const SPEED_STEP = 0.05;

export function clampSemitones(value: number): number {
  return Math.min(SEMITONES_MAX, Math.max(SEMITONES_MIN, Math.round(value)));
}

/** Arrondit au pas de 5 % le plus proche, dans les bornes acceptées. */
export function quantizeSpeed(value: number): number {
  const steps = Math.round((value - 1) / SPEED_STEP);
  const quantized = 1 + steps * SPEED_STEP;
  const bounded = Math.min(SPEED_MAX, Math.max(SPEED_MIN, quantized));
  return Math.round(bounded * 100) / 100;
}

/** Nombre de pas de 5 % par rapport à la vitesse normale, pour l'affichage. */
export function speedSteps(speed: number): number {
  return Math.round((speed - 1) / SPEED_STEP);
}

/**
 * Rapport de hauteur à appliquer dans l'étage de tonalité (bloc H) pour obtenir
 * `semitones` demi-tons perçus, compte tenu du décalage parasite introduit par
 * `playbackRate = speed` sur les sources audio.
 */
export function pitchRatio(semitones: number, speed: number): number {
  return 2 ** (semitones / 12) / speed;
}

export function isNeutral(semitones: number, speed: number, tolerance = 1e-4): boolean {
  return semitones === 0 && Math.abs(speed - 1) < tolerance;
}
