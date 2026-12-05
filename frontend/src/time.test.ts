import { describe, expect, it } from "vitest";
import { formatClock, fromClockValue, toClockValue } from "./time";

describe("toClockValue", () => {
  it("retourne une chaîne vide pour null", () => {
    expect(toClockValue(null)).toBe("");
  });

  it("donne l'heure locale sur 24 heures, sans date ni secondes", () => {
    expect(toClockValue(new Date(2026, 11, 1, 23, 5, 40).toISOString())).toBe("23:05");
    expect(toClockValue(new Date(2026, 11, 2, 1, 30).toISOString())).toBe("01:30");
  });
});

describe("fromClockValue", () => {
  const evening = new Date(2026, 11, 5, 21, 0);

  it("retourne null pour une valeur vide ou invalide", () => {
    expect(fromClockValue("", evening)).toBeNull();
    expect(fromClockValue("23h", evening)).toBeNull();
  });

  it("aujourd'hui si l'heure est encore à venir", () => {
    expect(fromClockValue("23:30", evening)).toBe(new Date(2026, 11, 5, 23, 30).toISOString());
  });

  it("demain si l'heure est déjà passée, ou maintenant même", () => {
    expect(fromClockValue("01:30", evening)).toBe(new Date(2026, 11, 6, 1, 30).toISOString());
    expect(fromClockValue("21:00", evening)).toBe(new Date(2026, 11, 6, 21, 0).toISOString());
  });

  it("fait l'aller-retour avec toClockValue", () => {
    expect(toClockValue(fromClockValue("00:15", evening))).toBe("00:15");
  });
});

describe("formatClock", () => {
  it("affiche en français sur 24 heures", () => {
    expect(formatClock(new Date(2026, 11, 5, 15, 53).toISOString())).toBe("15:53");
  });
});
