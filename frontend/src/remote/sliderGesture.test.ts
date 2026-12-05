import { describe, expect, it } from "vitest";
import {
  IDLE_GESTURE,
  SLIDER_SEND_INTERVAL_MS,
  SLIDER_SETTLE_MS,
  displayedValue,
  gestureInput,
  gestureRelease,
  gestureSettled,
} from "./sliderGesture";

/** Suite de positions du doigt, chacune à l'instant donné. */
function drag(moves: [number, number][]) {
  let state = IDLE_GESTURE;
  const sent: number[] = [];
  for (const [value, now] of moves) {
    const step = gestureInput(state, value, now);
    state = step.state;
    if (step.send !== null) {
      sent.push(step.send);
    }
  }
  return { state, sent };
}

describe("gestureInput", () => {
  it("envoie la première valeur tout de suite, puis au plus une toutes les 100 ms", () => {
    expect(SLIDER_SEND_INTERVAL_MS).toBe(100);
    const { state, sent } = drag([
      [10, 1000],
      [20, 1050],
      [30, 1100],
      [35, 1150],
    ]);
    expect(sent).toEqual([10, 30]);
    expect(state).toMatchObject({ phase: "active", value: 35, lastSent: 30, lastSentAt: 1100 });
  });

  it("un nouveau geste repart de zéro, même pendant la stabilisation", () => {
    const { state } = drag([[40, 0]]);
    const settling = gestureRelease(state, 10).state;
    expect(gestureInput(settling, 45, 20)).toEqual({
      state: { phase: "active", value: 45, lastSent: 45, lastSentAt: 20, releasedAt: null },
      send: 45,
    });
  });
});

describe("gestureRelease", () => {
  it("relâché sans `change` (pointerup, blur…) : la valeur finale part si elle n'est pas déjà partie", () => {
    const { state } = drag([
      [10, 0],
      [42, 20],
    ]);
    expect(gestureRelease(state, 30)).toEqual({
      state: { ...state, phase: "settling", releasedAt: 30 },
      send: 42,
    });
  });

  it("n'envoie rien de plus si la valeur finale est déjà partie", () => {
    const { state } = drag([[42, 0]]);
    expect(gestureRelease(state, 10).send).toBeNull();
  });

  it("sans effet hors d'un geste : plusieurs événements de fin ne renvoient rien", () => {
    expect(gestureRelease(IDLE_GESTURE, 0)).toEqual({ state: IDLE_GESTURE, send: null });
    const settling = gestureRelease(drag([[10, 0], [12, 20]]).state, 30).state;
    expect(gestureRelease(settling, 40)).toEqual({ state: settling, send: null });
  });
});

describe("displayedValue et gestureSettled", () => {
  const moving = drag([[70, 0]]).state;
  const settling = gestureRelease(moving, 1000).state;

  it("valeur locale pendant le geste, partagée hors geste", () => {
    expect(displayedValue(moving, 0, 0)).toBe(70);
    expect(displayedValue(IDLE_GESTURE, 12, 0)).toBe(12);
  });

  it("après le relâchement, garde la valeur locale tant que la partagée ne l'a pas rejointe", () => {
    expect(gestureSettled(settling, 0, 1200)).toBe(false);
    expect(displayedValue(settling, 0, 1200)).toBe(70);
    expect(gestureSettled(settling, 70, 1200)).toBe(true);
    expect(displayedValue(settling, 70, 1200)).toBe(70);
  });

  it("au plus 500 ms : ensuite, la valeur partagée l'emporte", () => {
    expect(SLIDER_SETTLE_MS).toBe(500);
    expect(gestureSettled(settling, 0, 1500)).toBe(true);
    expect(displayedValue(settling, 0, 1500)).toBe(0);
  });

  it("jamais stabilisé pendant ni hors d'un geste", () => {
    expect(gestureSettled(moving, 70, 0)).toBe(false);
    expect(gestureSettled(IDLE_GESTURE, 0, 0)).toBe(false);
  });
});
