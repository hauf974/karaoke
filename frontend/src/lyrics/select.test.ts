import { describe, expect, it } from "vitest";
import { selectLyrics, type LrcLine } from "./select";

describe("selectLyrics", () => {
  it("renvoie une vue vide pour une liste vide", () => {
    expect(selectLyrics([], 10, 60)).toEqual({ previous: null, current: null, next: null, fill: 0 });
  });

  it("n'affiche que la ligne suivante avant la première ligne", () => {
    const lines: LrcLine[] = [{ time: 10, text: "Premier couplet" }];
    const view = selectLyrics(lines, 2, 60);
    expect(view).toEqual({ previous: null, current: null, next: "Premier couplet", fill: 0 });
  });

  it("sélectionne la ligne courante entre son horodatage et le suivant", () => {
    const lines: LrcLine[] = [
      { time: 10, text: "Premier couplet" },
      { time: 20, text: "Deuxième couplet" },
    ];
    const view = selectLyrics(lines, 15, 60);
    expect(view.previous).toBeNull();
    expect(view.current).toBe("Premier couplet");
    expect(view.next).toBe("Deuxième couplet");
  });

  it("remplit progressivement entre le début de la ligne et la suivante", () => {
    const lines: LrcLine[] = [
      { time: 10, text: "Ligne" },
      { time: 14, text: "Suite" },
    ];
    // Plafonds désactivés (valeurs larges) pour isoler le seul mécanisme testé
    // ici : la progression linéaire entre l'horodatage et la ligne suivante.
    const options = { maxFillSeconds: 100, charSeconds: 100 };
    expect(selectLyrics(lines, 10, 60, options).fill).toBeCloseTo(0);
    expect(selectLyrics(lines, 12, 60, options).fill).toBeCloseTo(0.5);
    // Juste avant l'horodatage de la ligne suivante : presque pleine. À 14 s
    // exactement, la ligne suivante devient la ligne courante (voir le test
    // de sélection de la ligne courante entre deux horodatages).
    expect(selectLyrics(lines, 13.999, 60, options).fill).toBeCloseTo(1, 2);
  });

  it("ne dépasse jamais un remplissage de 1", () => {
    const lines: LrcLine[] = [{ time: 10, text: "Ligne" }];
    expect(selectLyrics(lines, 1000, 2000).fill).toBe(1);
  });

  it("plafonne le remplissage sur un grand intervalle entre deux lignes", () => {
    const lines: LrcLine[] = [
      { time: 10, text: "Avant le silence" },
      { time: 50, text: "Après le silence" },
    ];
    // Sans plafond, le remplissage s'étalerait sur 40 s. À 16 s (6 s après le
    // début de la ligne, le plafond par défaut), elle doit déjà être pleine.
    expect(selectLyrics(lines, 16, 100).fill).toBe(1);
  });

  it("traite une ligne vide comme un silence, sans texte courant", () => {
    const lines: LrcLine[] = [
      { time: 2, text: "Premier couplet" },
      { time: 12, text: "" },
      { time: 25, text: "Deuxième couplet" },
    ];
    const view = selectLyrics(lines, 15, 60);
    expect(view.current).toBeNull();
    expect(view.previous).toBe("Premier couplet");
    expect(view.next).toBe("Deuxième couplet");
  });

  it("utilise la durée de la piste comme borne de la dernière ligne", () => {
    const lines: LrcLine[] = [{ time: 10, text: "Dernière ligne" }];
    // Avec une très longue piste, le remplissage doit rester plafonné et ne
    // jamais dépendre de la durée totale.
    const view = selectLyrics(lines, 12, 600);
    expect(view.fill).toBe(1);
  });

  it("trie les lignes non ordonnées avant de les traiter", () => {
    const lines: LrcLine[] = [
      { time: 20, text: "Deuxième couplet" },
      { time: 10, text: "Premier couplet" },
    ];
    const view = selectLyrics(lines, 15, 60);
    expect(view.current).toBe("Premier couplet");
    expect(view.next).toBe("Deuxième couplet");
  });

  it("reste correct après un déplacement en arrière (aucun état caché)", () => {
    const lines: LrcLine[] = [
      { time: 10, text: "Premier couplet" },
      { time: 20, text: "Deuxième couplet" },
    ];
    const forward = selectLyrics(lines, 22, 60);
    const backward = selectLyrics(lines, 5, 60);
    expect(forward.current).toBe("Deuxième couplet");
    expect(backward.current).toBeNull();
    expect(backward.next).toBe("Premier couplet");
  });

  it("affiche la dernière ligne pendant un long silence final", () => {
    const lines: LrcLine[] = [{ time: 27, text: "Si la fin approche" }];
    const view = selectLyrics(lines, 35, 40);
    expect(view.current).toBe("Si la fin approche");
    expect(view.next).toBeNull();
    expect(view.fill).toBe(1);
  });
});
