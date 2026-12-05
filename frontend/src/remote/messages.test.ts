import { describe, expect, it } from "vitest";
import { ApiError } from "../api";
import { actionErrorMessage, requestErrorMessage } from "./messages";

describe("requestErrorMessage", () => {
  it("traduit un code connu dans le texte du cahier", () => {
    const error = new ApiError(409, "{}", { code: "track_exists", track_id: 3 });
    expect(requestErrorMessage(error)).toBe(
      "Ce titre est déjà dans la bibliothèque : cherchez-le pour l'ajouter directement.",
    );
  });

  it("rend le message lisible de l'API sans code", () => {
    expect(requestErrorMessage(new ApiError(422, "Saisie invalide."))).toBe("Saisie invalide.");
  });

  it("reste vague pour une erreur hors API (réseau)", () => {
    expect(requestErrorMessage(new TypeError("Failed to fetch"))).toBe("Erreur inattendue.");
  });
});

describe("actionErrorMessage", () => {
  it("rend le message lisible de l'API", () => {
    const error = new ApiError(409, "Ce chanteur a déjà 3 chansons en attente");
    expect(actionErrorMessage(error)).toBe("Ce chanteur a déjà 3 chansons en attente");
  });

  it("reste générique pour une erreur hors API (réseau)", () => {
    expect(actionErrorMessage(new TypeError("Failed to fetch"))).toBe("Action impossible, réessayez.");
  });
});
