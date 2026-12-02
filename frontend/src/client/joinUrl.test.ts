import { describe, expect, it } from "vitest";
import { buildJoinUrl, readJoinCode } from "./joinUrl";

describe("buildJoinUrl", () => {
  it("encode le code de session dans le paramètre code", () => {
    expect(buildJoinUrl("https://karaoke.ltn.re", "ABCD1234")).toBe(
      "https://karaoke.ltn.re/join?code=ABCD1234",
    );
  });
});

describe("readJoinCode", () => {
  it("lit le code présent dans l'adresse", () => {
    expect(readJoinCode("?code=ABCD1234")).toBe("ABCD1234");
  });

  it("retire les espaces superflus", () => {
    expect(readJoinCode("?code=%20ABCD1234%20")).toBe("ABCD1234");
  });

  it("renvoie null si le paramètre est absent", () => {
    expect(readJoinCode("")).toBeNull();
  });

  it("renvoie null si le paramètre est vide", () => {
    expect(readJoinCode("?code=")).toBeNull();
  });
});
