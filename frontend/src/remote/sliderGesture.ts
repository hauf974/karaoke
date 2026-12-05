/** Geste sur un curseur de la carte « En cours » (voix, tonalité, vitesse).
 *
 * Pendant le geste, la valeur affichée est locale : la valeur partagée, qui
 * revient du serveur avec un temps de retard, ferait sauter le curseur sous
 * le doigt. Au plus une commande part toutes les `SLIDER_SEND_INTERVAL_MS`,
 * pour ne pas inonder la liaison temps réel. Au relâchement, la valeur
 * finale part si elle diffère de la dernière envoyée, et la valeur locale
 * reste affichée jusqu'à ce que la valeur partagée l'ait rejointe, au plus
 * `SLIDER_SETTLE_MS` : sans cela, le curseur reviendrait un instant en
 * arrière, le temps que l'état partagé revienne.
 */
export const SLIDER_SEND_INTERVAL_MS = 100;
export const SLIDER_SETTLE_MS = 500;

export interface SliderGesture {
  phase: "idle" | "active" | "settling";
  value: number;
  lastSent: number | null;
  lastSentAt: number | null;
  releasedAt: number | null;
}

export const IDLE_GESTURE: SliderGesture = {
  phase: "idle",
  value: 0,
  lastSent: null,
  lastSentAt: null,
  releasedAt: null,
};

export interface GestureStep {
  state: SliderGesture;
  // Valeur à envoyer maintenant, ou rien.
  send: number | null;
}

export function gestureInput(state: SliderGesture, value: number, now: number): GestureStep {
  const fresh = state.phase === "active" ? state : IDLE_GESTURE;
  const due = fresh.lastSentAt === null || now - fresh.lastSentAt >= SLIDER_SEND_INTERVAL_MS;
  return {
    state: {
      phase: "active",
      value,
      lastSent: due ? value : fresh.lastSent,
      lastSentAt: due ? now : fresh.lastSentAt,
      releasedAt: null,
    },
    send: due ? value : null,
  };
}

/** Fin du geste, quel que soit l'événement qui l'annonce (`change`,
 * `pointerup`, `pointercancel`, `blur`, `keyup`, désactivation) ; sans
 * effet hors d'un geste, donc sans risque d'être appelée plusieurs fois. */
export function gestureRelease(state: SliderGesture, now: number): GestureStep {
  if (state.phase !== "active") {
    return { state, send: null };
  }
  return {
    state: { ...state, phase: "settling", releasedAt: now },
    send: state.value !== state.lastSent ? state.value : null,
  };
}

/** Après le relâchement : vrai quand la valeur partagée a rejoint la valeur
 * locale ou que le délai est écoulé ; le curseur peut alors la reprendre. */
export function gestureSettled(state: SliderGesture, shared: number, now: number): boolean {
  return (
    state.phase === "settling" &&
    (shared === state.value || now - (state.releasedAt ?? now) >= SLIDER_SETTLE_MS)
  );
}

export function displayedValue(state: SliderGesture, shared: number, now: number): number {
  if (state.phase === "idle" || gestureSettled(state, shared, now)) {
    return shared;
  }
  return state.value;
}
