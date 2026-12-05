import { describe, expect, it } from "vitest";
import { ApiError } from "../api";
import {
  QUEUE_CHANGED_NOTICE,
  actionErrorMessage,
  dropFailureMessage,
  requestErrorMessage,
} from "./messages";

describe("dropFailureMessage", () => {
  it("file changée ailleurs (409) : message discret, pas le texte de l'API", () => {
    expect(dropFailureMessage(new ApiError(409, "La file a changé entre-temps"))).toBe(
      QUEUE_CHANGED_NOTICE,
    );
  });

  it("autre refus ou coupure : le message d'action habituel", () => {
    expect(dropFailureMessage(new ApiError(422, "Saisie invalide."))).toBe("Saisie invalide.");
    expect(dropFailureMessage(new TypeError("Failed to fetch"))).toBe("Action impossible, réessayez.");
  });
});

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
