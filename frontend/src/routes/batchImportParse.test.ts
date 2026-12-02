import { describe, expect, it } from "vitest";
import { parseBatchImportText } from "./batchImportParse";

describe("parseBatchImportText", () => {
  it("reconnaît une adresse par ligne", () => {
    const result = parseBatchImportText("https://www.youtube.com/watch?v=abc");
    expect(result.items).toEqual([{ youtube_url: "https://www.youtube.com/watch?v=abc" }]);
    expect(result.errors).toEqual([]);
  });

  it("reconnaît « Artiste - Titre »", () => {
    const result = parseBatchImportText("Kevin MacLeod - Impact Moderato");
    expect(result.items).toEqual([{ artist: "Kevin MacLeod", title: "Impact Moderato" }]);
  });

  it("ignore les lignes vides", () => {
    const result = parseBatchImportText("\n\nA - B\n\n");
    expect(result.items).toEqual([{ artist: "A", title: "B" }]);
  });

  it("traite plusieurs lignes indépendamment", () => {
    const result = parseBatchImportText(
      "A - B\nhttps://exemple.org/v\nC - D",
    );
    expect(result.items).toEqual([
      { artist: "A", title: "B" },
      { youtube_url: "https://exemple.org/v" },
      { artist: "C", title: "D" },
    ]);
  });

  it("rapporte une ligne sans séparateur sans bloquer les autres", () => {
    const result = parseBatchImportText("ligne invalide\nA - B");
    expect(result.items).toEqual([{ artist: "A", title: "B" }]);
    expect(result.errors).toEqual(["Ligne 1 : indiquer une adresse, ou « Artiste - Titre »."]);
  });

  it("retire les espaces superflus autour du titre", () => {
    const result = parseBatchImportText("A -   Titre avec espaces  ");
    expect(result.items).toEqual([{ artist: "A", title: "Titre avec espaces" }]);
  });

  it("renvoie des listes vides pour un texte vide", () => {
    expect(parseBatchImportText("")).toEqual({ items: [], errors: [] });
  });
});
