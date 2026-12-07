import { describe, expect, it } from "vitest";
import {
  EMPTY_VIEW,
  LrcLine,
  countdownDots,
  lineIndexAt,
  sameView,
  selectLyrics,
  singingDuration,
} from "./select";

const DURATION = 200;

const LINES: LrcLine[] = [
  { time: 10, text: "Bonjour tout le monde" },
  { time: 20, text: "Au revoir" },
  { time: 40, text: "" },
  { time: 50, text: "Et on recommence ensemble" },
];

describe("lineIndexAt", () => {
  it("renvoie -1 avant la première ligne", () => {
    expect(lineIndexAt(LINES, 5)).toBe(-1);
  });

  it("passe à la ligne 50 ms avant son heure", () => {
    expect(lineIndexAt(LINES, 19.94)).toBe(0);
    expect(lineIndexAt(LINES, 19.96)).toBe(1);
  });

  it("reste sur la dernière ligne après elle", () => {
    expect(lineIndexAt(LINES, 190)).toBe(3);
  });
});

describe("singingDuration", () => {
  it("estime 0,5 s par mot, au moins 1,2 s", () => {
    expect(singingDuration(LINES, 0, DURATION)).toBe(2); // 4 mots
    const short: LrcLine[] = [{ time: 0, text: "Oh" }, { time: 30, text: "Suite" }];
    expect(singingDuration(short, 0, DURATION)).toBe(1.2);
  });

  it("ne dépasse pas l'écart avec la ligne suivante, ni ne descend sous 0,4 s", () => {
    const tight: LrcLine[] = [{ time: 0, text: "un deux trois quatre cinq six" }, { time: 1, text: "x" }];
    expect(singingDuration(tight, 0, DURATION)).toBe(1);
    const tiny: LrcLine[] = [{ time: 0, text: "un" }, { time: 0.1, text: "x" }];
    expect(singingDuration(tiny, 0, DURATION)).toBe(0.4);
  });

  it("utilise la durée de la piste pour la dernière ligne, 8 s à défaut", () => {
    const last: LrcLine[] = [{ time: 10, text: "un deux trois quatre cinq six sept huit neuf dix onze douze" }];
    expect(singingDuration(last, 0, 12)).toBe(2);
    expect(singingDuration(last, 0, 0)).toBe(6); // 12 mots, estimation 6 s < 8 s
    const longest: LrcLine[] = [{ time: 10, text: Array(30).fill("mot").join(" ") }];
    expect(singingDuration(longest, 0, 0)).toBe(8);
  });

  it("s'arrête à la fin du dernier mot quand le minutage au mot existe", () => {
    const timed: LrcLine[] = [
      { time: 10, text: "Un deux", words: [{ text: "Un", start: 10.2, end: 10.5 }, { text: "deux", start: 10.6, end: 11.5 }] },
      { time: 30, text: "Suite" },
    ];
    expect(singingDuration(timed, 0, DURATION)).toBeCloseTo(1.5);
  });
});

describe("countdownDots", () => {
  it("n'affiche rien sans ligne suivante", () => {
    expect(countdownDots(LINES, 3, 195, DURATION)).toBe(0);
  });

  it("compte les 3 dernières secondes d'un long passage instrumental", () => {
    // Ligne 1 « Au revoir » : fin estimée 21,2 s, suivante à 40 s.
    expect(countdownDots(LINES, 1, 36.5, DURATION)).toBe(0); // reste 3,5 s
    expect(countdownDots(LINES, 1, 37.5, DURATION)).toBe(3); // reste 2,5 s
    expect(countdownDots(LINES, 1, 38.5, DURATION)).toBe(2);
    expect(countdownDots(LINES, 1, 39.5, DURATION)).toBe(1);
    expect(countdownDots(LINES, 1, 40, DURATION)).toBe(0);
  });

  it("ignore un passage plus court que 4 s", () => {
    const close: LrcLine[] = [{ time: 0, text: "Oh" }, { time: 4.9, text: "Suite" }]; // fin 1,2 s, trou 3,7 s
    expect(countdownDots(close, 0, 3, DURATION)).toBe(0);
    const far: LrcLine[] = [{ time: 0, text: "Oh" }, { time: 5.3, text: "Suite" }]; // trou 4,1 s
    expect(countdownDots(far, 0, 3, DURATION)).toBe(3);
  });

  it("n'affiche rien tant que la ligne en cours est chantée", () => {
    const lines: LrcLine[] = [{ time: 0, text: Array(8).fill("mot").join(" ") }, { time: 40, text: "Suite" }];
    // chant estimé jusqu'à 4 s ; décompte seulement dans les 3 dernières secondes
    expect(countdownDots(lines, 0, 2, DURATION)).toBe(0);
    expect(countdownDots(lines, 0, 38, DURATION)).toBe(2);
  });

  it("compte aussi avant la première ligne si elle arrive tard", () => {
    expect(countdownDots(LINES, -1, 6, DURATION)).toBe(0);
    expect(countdownDots(LINES, -1, 7.5, DURATION)).toBe(3);
    expect(countdownDots(LINES, -1, 9.2, DURATION)).toBe(1);
    const early: LrcLine[] = [{ time: 2, text: "Vite" }];
    expect(countdownDots(early, -1, 0, DURATION)).toBe(0);
  });

  it("fonctionne sur une ligne de silence", () => {
    // Ligne vide à 40 s : chant estimé 1,2 s ; suivante à 50 s.
    expect(countdownDots(LINES, 2, 47.5, DURATION)).toBe(3);
  });
});

describe("selectLyrics", () => {
  it("ne renvoie rien sans paroles", () => {
    expect(selectLyrics([], 12, DURATION)).toBe(EMPTY_VIEW);
  });

  it("montre la première ligne comme suivante avant qu'elle ne commence", () => {
    expect(selectLyrics(LINES, 2, DURATION)).toEqual({
      previous: null,
      current: null,
      next: "Bonjour tout le monde",
      index: -1,
      fill: 0,
      words: null,
      countdown: 0,
    });
  });

  it("donne précédente, en cours et suivante", () => {
    const view = selectLyrics(LINES, 21, DURATION);
    expect(view.previous).toBe("Bonjour tout le monde");
    expect(view.current).toBe("Au revoir");
    expect(view.next).toBe("");
    expect(view.index).toBe(1);
  });

  it("remplit la ligne sur 0,5 s par mot puis la laisse remplie", () => {
    // « Bonjour tout le monde » : 4 mots, 2 s.
    expect(selectLyrics(LINES, 10, DURATION).fill).toBe(0);
    expect(selectLyrics(LINES, 11, DURATION).fill).toBeCloseTo(0.5);
    expect(selectLyrics(LINES, 12, DURATION).fill).toBe(1);
    expect(selectLyrics(LINES, 18, DURATION).fill).toBe(1);
  });

  it("garde une ligne de silence comme ligne en cours (texte vide)", () => {
    const view = selectLyrics(LINES, 45, DURATION);
    expect(view.current).toBe("");
    expect(view.previous).toBe("Au revoir");
    expect(view.next).toBe("Et on recommence ensemble");
  });

  it("n'a plus de ligne suivante après la dernière", () => {
    const view = selectLyrics(LINES, 100, DURATION);
    expect(view.current).toBe("Et on recommence ensemble");
    expect(view.next).toBeNull();
  });

  it("donne le décompte avant la reprise", () => {
    expect(selectLyrics(LINES, 38.5, DURATION).countdown).toBe(2);
  });

  it("colore chaque mot quand il commence, 20 ms plus tôt, et seulement alors", () => {
    const timed: LrcLine[] = [
      {
        time: 10,
        text: "Un deux trois",
        words: [
          { text: "Un", start: 10.1, end: 10.4 },
          { text: "deux", start: 11, end: 11.4 },
          { text: "trois", start: 12, end: 12.5 },
        ],
      },
      { time: 30, text: "Suite" },
    ];
    const sung = (time: number) => selectLyrics(timed, time, DURATION).words?.map((w) => w.sung);
    expect(sung(10.05)).toEqual([false, false, false]);
    expect(sung(10.09)).toEqual([true, false, false]);
    expect(sung(10.9)).toEqual([true, false, false]); // pas de remplissage progressif
    expect(sung(10.99)).toEqual([true, true, false]);
    expect(sung(25)).toEqual([true, true, true]); // reste coloré jusqu'à la ligne suivante
    expect(selectLyrics(timed, 11, DURATION).words?.map((w) => w.text)).toEqual(["Un", "deux", "trois"]);
    expect(selectLyrics(timed, 11, DURATION).fill).toBe(0);
  });

  it("revient au remplissage de ligne pour une ligne sans mots", () => {
    const mixed: LrcLine[] = [
      { time: 0, text: "Oh oh", words: [] },
      { time: 20, text: "Suite" },
    ];
    const view = selectLyrics(mixed, 0.6, DURATION);
    expect(view.words).toBeNull();
    expect(view.fill).toBeCloseTo(0.5);
  });

  it("recalcule tout à chaque appel : reculer redonne l'état d'avant", () => {
    const forward = selectLyrics(LINES, 21, DURATION);
    selectLyrics(LINES, 100, DURATION);
    expect(selectLyrics(LINES, 21, DURATION)).toEqual(forward);
  });
});

describe("sameView", () => {
  it("reconnaît deux vues identiques et distingue la moindre différence", () => {
    const a = selectLyrics(LINES, 21, DURATION);
    expect(sameView(a, selectLyrics(LINES, 21, DURATION))).toBe(true);
    expect(sameView(a, selectLyrics(LINES, 21.5, DURATION))).toBe(false);
    expect(sameView(a, selectLyrics(LINES, 45, DURATION))).toBe(false);
  });

  it("compare les mots colorés", () => {
    const timed: LrcLine[] = [
      { time: 0, text: "Un deux", words: [{ text: "Un", start: 0.1, end: 0.4 }, { text: "deux", start: 1, end: 1.4 }] },
      { time: 30, text: "Suite" },
    ];
    expect(sameView(selectLyrics(timed, 0.5, DURATION), selectLyrics(timed, 0.6, DURATION))).toBe(true);
    expect(sameView(selectLyrics(timed, 0.5, DURATION), selectLyrics(timed, 1.5, DURATION))).toBe(false);
    expect(sameView(selectLyrics(timed, 0.5, DURATION), selectLyrics(LINES, 21, DURATION))).toBe(false);
  });
});
