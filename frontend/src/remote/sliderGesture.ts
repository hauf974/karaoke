/** Geste sur un curseur de la carte « En cours » (voix, tonalité, vitesse).
 *
 * Pendant le geste, la valeur affichée est locale : la valeur partagée, qui
 * revient du serveur avec un temps de retard, ferait sauter le curseur sous
 * le doigt. Au plus une commande part toutes les `SLIDER_SEND_INTERVAL_MS`,
 * pour ne pas inonder la liaison temps réel ; la valeur finale part toujours
 * au relâchement. Hors du geste, le curseur reprend la valeur partagée.
 */
export const SLIDER_SEND_INTERVAL_MS = 100;

export interface SliderGesture {
  active: boolean;
  value: number;
  lastSentAt: number | null;
}

export const IDLE_GESTURE: SliderGesture = { active: false, value: 0, lastSentAt: null };

export interface GestureStep {
  state: SliderGesture;
  // Valeur à envoyer maintenant, ou rien.
  send: number | null;
}

export function gestureInput(state: SliderGesture, value: number, now: number): GestureStep {
  const due = state.lastSentAt === null || now - state.lastSentAt >= SLIDER_SEND_INTERVAL_MS;
  return {
    state: { active: true, value, lastSentAt: due ? now : state.lastSentAt },
    send: due ? value : null,
  };
}

export function gestureRelease(state: SliderGesture): GestureStep {
  return { state: IDLE_GESTURE, send: state.active ? state.value : null };
}

export function displayedValue(state: SliderGesture, shared: number): number {
  return state.active ? state.value : shared;
}
