/**
 * Détection de la fin naturelle d'une piste et politique de déclenchement de
 * l'enchaînement automatique (bloc E). Le moteur audio n'émet aucun
 * évènement de fin (sources `AudioBufferSourceNode`, voir `engine.ts`) : la
 * seule source fiable est la comparaison entre la position et la durée
 * décodée. Logique pure, sans minuterie ni accès réseau, pour rester
 * testable sans navigateur.
 */

/** `duration` à 0 signifie qu'aucune piste n'est décodée : jamais « finie ». */
export function isTrackFinished(
  position: number,
  duration: number,
  graceSeconds = 0.25,
): boolean {
  return duration > 0 && position >= duration - graceSeconds;
}

export interface AdvanceDecisionArgs {
  finished: boolean;
  playing: boolean;
  inFlight: boolean;
  lastAttemptAt: number | null;
  now: number;
  retryAfterMs?: number;
}

/**
 * Un seul appel `advance` en vol à la fois, et une nouvelle tentative au bout
 * de `retryAfterMs` tant que la piste reste finie et que l'état partagé
 * demande toujours la lecture. C'est ce qui rend une micro-coupure réseau
 * inoffensive : la lecture en cours n'est jamais suspendue à la réussite de
 * l'appel, on retente simplement plus tard.
 */
export function shouldRequestAdvance(args: AdvanceDecisionArgs): boolean {
  const retryAfterMs = args.retryAfterMs ?? 3000;
  if (!args.finished || !args.playing || args.inFlight) {
    return false;
  }
  if (args.lastAttemptAt === null) {
    return true;
  }
  return args.now - args.lastAttemptAt >= retryAfterMs;
}
