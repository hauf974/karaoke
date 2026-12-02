import { describe, expect, it } from "vitest";
import { clientErrorMessage, clientStatusMessage } from "./messages";

describe("clientStatusMessage", () => {
  it("affiche la page de statu quo si le mode n'est pas autonome", () => {
    expect(clientStatusMessage({ autonomous_mode: false, evening_open: true })).toBe(
      "Mode non disponible actuellement.",
    );
  });

  it("affiche la page de statu quo si aucune soirée n'est ouverte", () => {
    expect(clientStatusMessage({ autonomous_mode: true, evening_open: false })).toBe(
      "Aucune soirée en cours.",
    );
  });

  it("ne renvoie rien si le mode autonome est actif avec une soirée ouverte", () => {
    expect(clientStatusMessage({ autonomous_mode: true, evening_open: true })).toBeNull();
  });
});

describe("clientErrorMessage", () => {
  it("reprend la limite exacte pour queue_limit", () => {
    expect(clientErrorMessage({ code: "queue_limit", limit: 3 })).toBe(
      "Vous avez déjà 3 chansons en attente !",
    );
  });

  it("retombe sur la limite par défaut si elle est absente", () => {
    expect(clientErrorMessage({ code: "queue_limit" })).toBe(
      "Vous avez déjà 3 chansons en attente !",
    );
  });

  it("traduit evening_full avec le texte exact du cahier des charges", () => {
    expect(clientErrorMessage({ code: "evening_full" })).toBe("Dernière chanson passée, merci !");
  });

  it("traduit duplicate_track", () => {
    expect(clientErrorMessage({ code: "duplicate_track" })).toBe(
      "Ce titre est déjà chanté ou déjà en attente ce soir.",
    );
  });

  it("traduit wrong_code", () => {
    expect(clientErrorMessage({ code: "wrong_code" })).toContain("Code invalide");
  });

  it("traduit track_exists", () => {
    expect(clientErrorMessage({ code: "track_exists", track_id: 7 })).toContain("déjà");
  });

  it("retombe sur un message générique pour un code inconnu ou absent", () => {
    expect(clientErrorMessage(undefined)).toBe("Une erreur est survenue. Réessayez.");
    expect(clientErrorMessage({ code: "mystere" })).toBe("Une erreur est survenue. Réessayez.");
  });
});
