import { describe, expect, it } from "vitest";
import { splitSung } from "./sung";

describe("splitSung", () => {
  it("renvoie deux parties vides sans ligne en cours", () => {
    expect(splitSung(null, 0.5)).toEqual(["", ""]);
    expect(splitSung("", 0.5)).toEqual(["", ""]);
  });

  it("ne colore rien au début et tout à la fin", () => {
    expect(splitSung("Do ré mi", 0)).toEqual(["", "Do ré mi"]);
    expect(splitSung("Do ré mi", 1)).toEqual(["Do ré mi", ""]);
  });

  it("coupe au caractère le plus proche du taux de remplissage", () => {
    expect(splitSung("abcdefghij", 0.34)).toEqual(["abc", "defghij"]);
    expect(splitSung("abcdefghij", 0.36)).toEqual(["abcd", "efghij"]);
  });

  it("borne un taux hors de [0, 1]", () => {
    expect(splitSung("abc", -0.5)).toEqual(["", "abc"]);
    expect(splitSung("abc", 1.5)).toEqual(["abc", ""]);
  });

  it("la partie chantée suivie du reste redonne toujours la ligne", () => {
    const text = "Et voici la ligne la plus longue de toute la soirée";
    for (let fill = 0; fill <= 1; fill += 0.05) {
      expect(splitSung(text, fill).join("")).toBe(text);
    }
  });
});
