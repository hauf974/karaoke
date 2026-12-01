import { describe, expect, it } from "vitest";
import {
  SPEED_MAX,
  SPEED_MIN,
  clampSemitones,
  isNeutral,
  pitchRatio,
  quantizeSpeed,
  speedSteps,
} from "./pitch";

describe("clampSemitones", () => {
  it("laisse les valeurs dans les bornes inchangées", () => {
    expect(clampSemitones(3)).toBe(3);
  });

  it("arrondit à l'entier", () => {
    expect(clampSemitones(2.6)).toBe(3);
  });

  it("plafonne aux bornes plus ou moins 10", () => {
    expect(clampSemitones(42)).toBe(10);
    expect(clampSemitones(-42)).toBe(-10);
  });
});

describe("quantizeSpeed", () => {
  it("laisse une vitesse déjà sur le pas inchangée", () => {
    expect(quantizeSpeed(1.0)).toBe(1.0);
  });

  it("arrondit au pas de 5 % le plus proche", () => {
    expect(quantizeSpeed(1.07)).toBe(1.05);
    expect(quantizeSpeed(1.02)).toBe(1.0);
  });

  it("plafonne aux bornes 70 % et 130 %", () => {
    expect(quantizeSpeed(0.5)).toBe(SPEED_MIN);
    expect(quantizeSpeed(2.0)).toBe(SPEED_MAX);
  });
});

describe("speedSteps", () => {
  it("compte les pas de 5 % autour de la vitesse normale", () => {
    expect(speedSteps(1.0)).toBe(0);
    expect(speedSteps(1.15)).toBe(3);
    expect(speedSteps(0.85)).toBe(-3);
  });
});

describe("pitchRatio", () => {
  it("vaut 1 à vitesse et tonalité neutres", () => {
    expect(pitchRatio(0, 1)).toBeCloseTo(1);
  });

  it("double pour un octave (12 demi-tons) à vitesse normale", () => {
    expect(pitchRatio(12, 1)).toBeCloseTo(2);
  });

  it("compense le décalage de tonalité introduit par la vitesse", () => {
    // playbackRate = 2 décale déjà de 12 demi-tons : à demi-tons demandés nuls,
    // le rapport doit annuler exactement ce décalage.
    expect(pitchRatio(0, 2)).toBeCloseTo(0.5);
  });

  it("reste dans une plage raisonnable sur toute la matrice de réglages", () => {
    for (let semitones = -10; semitones <= 10; semitones += 1) {
      for (let steps = -6; steps <= 6; steps += 1) {
        const speed = 1 + steps * 0.05;
        const ratio = pitchRatio(semitones, speed);
        expect(ratio).toBeGreaterThan(0.1);
        expect(ratio).toBeLessThan(8);
      }
    }
  });
});

describe("isNeutral", () => {
  it("est vrai à zéro demi-ton et vitesse normale", () => {
    expect(isNeutral(0, 1)).toBe(true);
  });

  it("est faux dès qu'un des deux réglages s'écarte du neutre", () => {
    expect(isNeutral(1, 1)).toBe(false);
    expect(isNeutral(0, 1.05)).toBe(false);
  });

  it("tolère une imprécision flottante négligeable sur la vitesse", () => {
    expect(isNeutral(0, 1 + 1e-9)).toBe(true);
  });
});
