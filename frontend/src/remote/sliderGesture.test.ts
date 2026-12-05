import { describe, expect, it } from "vitest";
import {
  IDLE_GESTURE,
  SLIDER_SEND_INTERVAL_MS,
  displayedValue,
  gestureInput,
  gestureRelease,
} from "./sliderGesture";

describe("gestureInput", () => {
  it("envoie la première valeur tout de suite, puis au plus une toutes les 100 ms", () => {
    expect(SLIDER_SEND_INTERVAL_MS).toBe(100);
    const first = gestureInput(IDLE_GESTURE, 10, 1000);
    expect(first).toEqual({ state: { active: true, value: 10, lastSentAt: 1000 }, send: 10 });

    const tooSoon = gestureInput(first.state, 20, 1050);
    expect(tooSoon).toEqual({ state: { active: true, value: 20, lastSentAt: 1000 }, send: null });

    const due = gestureInput(tooSoon.state, 30, 1100);
    expect(due).toEqual({ state: { active: true, value: 30, lastSentAt: 1100 }, send: 30 });
  });
});

describe("gestureRelease", () => {
  it("envoie toujours la valeur finale et termine le geste", () => {
    const moving = gestureInput(gestureInput(IDLE_GESTURE, 10, 0).state, 42, 20).state;
    expect(gestureRelease(moving)).toEqual({ state: IDLE_GESTURE, send: 42 });
  });

  it("n'envoie rien sans geste en cours", () => {
    expect(gestureRelease(IDLE_GESTURE)).toEqual({ state: IDLE_GESTURE, send: null });
  });
});

describe("displayedValue", () => {
  it("valeur locale pendant le geste, partagée en dehors", () => {
    const moving = gestureInput(IDLE_GESTURE, 70, 0).state;
    expect(displayedValue(moving, 0)).toBe(70);
    expect(displayedValue(IDLE_GESTURE, 0)).toBe(0);
  });
});
