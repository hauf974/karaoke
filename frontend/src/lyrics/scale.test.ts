import { describe, expect, it } from "vitest";
import { lyricScale } from "./scale";

describe("lyricScale", () => {
  it("garde la pleine taille pour une ligne vide, absente ou courte", () => {
    expect(lyricScale(null, 48)).toBe(1);
    expect(lyricScale("", 48)).toBe(1);
    expect(lyricScale("Do ré mi fa sol", 48)).toBe(1);
    expect(lyricScale("x".repeat(48), 48)).toBe(1);
  });

  it("ignore les espaces de début et de fin", () => {
    expect(lyricScale(`  ${"x".repeat(48)}  `, 48)).toBe(1);
  });

  it("réduit une ligne longue selon la racine de l'excès de longueur", () => {
    expect(lyricScale("x".repeat(192), 48)).toBeCloseTo(0.5);
    expect(lyricScale("x".repeat(432), 48)).toBeCloseTo(1 / 3);
  });

  it("borne la hauteur estimée quelle que soit la longueur", () => {
    // Hauteur relative = rangées (longueur × échelle / capacité d'une
    // rangée) × hauteur d'une rangée (échelle) : constante au-delà du seuil.
    const height = (length: number) => length * lyricScale("x".repeat(length), 48) ** 2;
    expect(height(100)).toBeCloseTo(48);
    expect(height(1000)).toBeCloseTo(48);
  });
});
