import { describe, expect, it } from "vitest";
import { parseErrorBody } from "./api";

describe("parseErrorBody", () => {
  it("affiche le texte d'un détail FastAPI plutôt que le JSON brut", () => {
    const body = JSON.stringify({ detail: "Ce titre est déjà chanté ou déjà en attente ce soir" });
    expect(parseErrorBody(body, "Conflict")).toEqual({
      message: "Ce titre est déjà chanté ou déjà en attente ce soir",
    });
  });

  it("garde le détail structuré des routes à code d'erreur", () => {
    const body = JSON.stringify({ detail: { code: "track_exists", track_id: 4 } });
    expect(parseErrorBody(body, "Conflict")).toEqual({
      message: body,
      detail: { code: "track_exists", track_id: 4 },
    });
  });

  it("résume une erreur de validation (422) en « Saisie invalide. »", () => {
    const body = JSON.stringify({
      detail: [{ type: "string_too_short", loc: ["body", "artist"], msg: "String should have at least 1 character" }],
    });
    expect(parseErrorBody(body, "Unprocessable Entity")).toEqual({ message: "Saisie invalide." });
  });

  it("rend le texte brut d'un corps non JSON, ou le statut s'il est vide", () => {
    expect(parseErrorBody("Bad Gateway", "x")).toEqual({ message: "Bad Gateway" });
    expect(parseErrorBody("", "Internal Server Error")).toEqual({
      message: "Internal Server Error",
    });
  });
});
