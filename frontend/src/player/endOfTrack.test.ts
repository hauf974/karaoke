import { describe, expect, it } from "vitest";
import { isTrackFinished, shouldRequestAdvance } from "./endOfTrack";

describe("isTrackFinished", () => {
  it("n'est jamais finie si rien n'est décodé (durée nulle)", () => {
    expect(isTrackFinished(0, 0)).toBe(false);
    expect(isTrackFinished(500, 0)).toBe(false);
  });

  it("n'est pas finie avant le seuil de grâce", () => {
    expect(isTrackFinished(179, 180)).toBe(false);
  });

  it("est finie dans la marge de grâce avant la fin exacte", () => {
    expect(isTrackFinished(179.9, 180)).toBe(true);
  });

  it("est finie au-delà de la durée", () => {
    expect(isTrackFinished(181, 180)).toBe(true);
  });

  it("respecte une marge de grâce personnalisée", () => {
    expect(isTrackFinished(179, 180, 2)).toBe(true);
  });
});

describe("shouldRequestAdvance", () => {
  const base = {
    finished: true,
    playing: true,
    inFlight: false,
    lastAttemptAt: null,
    now: 1000,
  };

  it("déclenche un premier appel quand la piste est finie et joue", () => {
    expect(shouldRequestAdvance(base)).toBe(true);
  });

  it("ne déclenche rien si la piste n'est pas finie", () => {
    expect(shouldRequestAdvance({ ...base, finished: false })).toBe(false);
  });

  it("ne déclenche rien si la lecture est en pause", () => {
    expect(shouldRequestAdvance({ ...base, playing: false })).toBe(false);
  });

  it("ne déclenche pas un second appel tant que le premier est en vol", () => {
    expect(shouldRequestAdvance({ ...base, inFlight: true })).toBe(false);
  });

  it("ne réessaie pas avant le délai", () => {
    expect(
      shouldRequestAdvance({ ...base, lastAttemptAt: 500, now: 1000, retryAfterMs: 3000 }),
    ).toBe(false);
  });

  it("réessaie une fois le délai écoulé", () => {
    expect(
      shouldRequestAdvance({ ...base, lastAttemptAt: 500, now: 3500, retryAfterMs: 3000 }),
    ).toBe(true);
  });
});
