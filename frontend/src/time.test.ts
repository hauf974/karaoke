import { describe, expect, it } from "vitest";
import { fromDatetimeLocalValue, toDatetimeLocalValue } from "./time";

describe("toDatetimeLocalValue", () => {
  it("retourne une chaîne vide pour null", () => {
    expect(toDatetimeLocalValue(null)).toBe("");
  });

  it("formate une date locale sans secondes", () => {
    const iso = new Date(2026, 11, 1, 23, 30, 0).toISOString();
    expect(toDatetimeLocalValue(iso)).toBe("2026-12-01T23:30");
  });
});

describe("fromDatetimeLocalValue", () => {
  it("retourne null pour une valeur vide", () => {
    expect(fromDatetimeLocalValue("")).toBeNull();
  });

  it("fait l'aller-retour avec toDatetimeLocalValue", () => {
    const iso = new Date(2026, 11, 1, 23, 30, 0).toISOString();
    expect(fromDatetimeLocalValue(toDatetimeLocalValue(iso))).toBe(iso);
  });
});
