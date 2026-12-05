import { describe, expect, it } from "vitest";
import { formatClock, fromClockValue, isTomorrow, toClockValue } from "./time";

const at = (day: number, hour: number, minute = 0) => new Date(2026, 11, day, hour, minute);

describe("toClockValue", () => {
  it("retourne une chaîne vide pour null", () => {
    expect(toClockValue(null)).toBe("");
  });

  it("donne l'heure locale sur 24 heures, sans date ni secondes", () => {
    expect(toClockValue(new Date(2026, 11, 1, 23, 5, 40).toISOString())).toBe("23:05");
    expect(toClockValue(at(2, 1, 30).toISOString())).toBe("01:30");
  });
});

describe("fromClockValue", () => {
  const evening = at(5, 21);

  it("retourne null pour une valeur vide ou hors bornes", () => {
    for (const value of ["", "23h", "24:00", "23:60", "7:30", "99:99"]) {
      expect(fromClockValue(value, evening)).toBeNull();
    }
    expect(fromClockValue("00:00", evening)).not.toBeNull();
    expect(fromClockValue("23:59", evening)).not.toBeNull();
  });

  it("aujourd'hui si l'heure est à venir dans la soirée", () => {
    expect(fromClockValue("23:30", evening)).toBe(at(5, 23, 30).toISOString());
  });

  it("demain pour une heure après minuit, jusqu'à 18 heures après maintenant", () => {
    expect(fromClockValue("01:30", evening)).toBe(at(6, 1, 30).toISOString());
    expect(fromClockValue("14:59", evening)).toBe(at(6, 14, 59).toISOString());
  });

  it("aujourd'hui pour une heure passée depuis moins de 6 heures", () => {
    expect(fromClockValue("21:00", evening)).toBe(at(5, 21).toISOString());
    expect(fromClockValue("15:00", evening)).toBe(at(5, 15).toISOString());
    expect(fromClockValue("14:59", evening)).not.toBe(at(5, 14, 59).toISOString());
  });

  it("après minuit, une heure de la veille au soir reste celle de la veille", () => {
    expect(fromClockValue("23:30", at(6, 1))).toBe(at(5, 23, 30).toISOString());
    expect(fromClockValue("02:00", at(6, 1))).toBe(at(6, 2).toISOString());
  });

  it("fait l'aller-retour avec toClockValue", () => {
    expect(toClockValue(fromClockValue("00:15", evening))).toBe("00:15");
  });
});

describe("isTomorrow", () => {
  it("vrai seulement pour le lendemain", () => {
    const evening = at(5, 21);
    expect(isTomorrow(fromClockValue("01:30", evening)!, evening)).toBe(true);
    expect(isTomorrow(fromClockValue("23:30", evening)!, evening)).toBe(false);
    expect(isTomorrow(fromClockValue("23:30", at(6, 1))!, at(6, 1))).toBe(false);
  });
});

describe("formatClock", () => {
  it("affiche en français sur 24 heures", () => {
    expect(formatClock(at(5, 15, 53).toISOString())).toBe("15:53");
  });
});
