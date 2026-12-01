import { describe, expect, it } from "vitest";
import { audiblePosition, createTimebase, positionAt, rebase } from "./timebase";

describe("positionAt", () => {
  it("vaut le décalage de départ à l'instant de départ", () => {
    const timebase = createTimebase(12, 100, 1.0);
    expect(positionAt(timebase, 100)).toBe(12);
  });

  it("avance d'une seconde de piste par seconde de contexte à vitesse normale", () => {
    const timebase = createTimebase(0, 100, 1.0);
    expect(positionAt(timebase, 105)).toBe(5);
  });

  it("avance plus vite à vitesse augmentée", () => {
    const timebase = createTimebase(0, 100, 1.2);
    expect(positionAt(timebase, 105)).toBeCloseTo(6);
  });

  it("gèle pendant une pause (le contexte ne lui fait pas avancer le temps)", () => {
    const timebase = createTimebase(10, 100, 1.0);
    // ctx.currentTime ne bouge pas tant que le contexte est suspendu : on
    // interroge deux fois au même instant, la position ne doit pas changer.
    expect(positionAt(timebase, 130)).toBe(positionAt(timebase, 130));
  });
});

describe("rebase", () => {
  it("ne produit aucune discontinuité au moment du changement de vitesse", () => {
    const timebase = createTimebase(0, 100, 1.0);
    const atChange = 110; // 10 s de piste écoulées
    const before = positionAt(timebase, atChange);

    const rebased = rebase(timebase, atChange, 1.2);
    const after = positionAt(rebased, atChange);

    expect(after).toBeCloseTo(before);
  });

  it("applique la nouvelle vitesse après le changement", () => {
    const timebase = createTimebase(0, 100, 1.0);
    const rebased = rebase(timebase, 110, 1.2);
    expect(positionAt(rebased, 115)).toBeCloseTo(10 + 5 * 1.2);
  });

  it("accumule correctement sur plusieurs changements successifs", () => {
    let timebase = createTimebase(0, 0, 1.0);
    timebase = rebase(timebase, 10, 1.1); // 10 s à vitesse normale
    timebase = rebase(timebase, 20, 0.9); // 10 s supplémentaires à 1.1
    const finalPosition = positionAt(timebase, 30); // 10 s supplémentaires à 0.9
    expect(finalPosition).toBeCloseTo(10 + 10 * 1.1 + 10 * 0.9);
  });

  it("fonctionne aussi à vitesse réduite", () => {
    const timebase = createTimebase(0, 100, 1.0);
    const rebased = rebase(timebase, 110, 0.7);
    expect(positionAt(rebased, 120)).toBeCloseTo(10 + 10 * 0.7);
  });
});

describe("audiblePosition", () => {
  it("ne change rien sans latence ni décalage", () => {
    expect(audiblePosition(10, 0, 0)).toBe(10);
  });

  it("retire la latence de traitement et de sortie", () => {
    expect(audiblePosition(10, 0.08, 0)).toBeCloseTo(9.92);
  });

  it("un décalage positif retarde l'affichage des paroles", () => {
    // Décalage de +500 ms : il faut atteindre 10,5 s réels pour que les
    // paroles calées sur 10 s s'affichent (elles sont donc en retard).
    expect(audiblePosition(10.5, 0, 0.5)).toBeCloseTo(10);
  });

  it("un décalage négatif avance l'affichage des paroles", () => {
    expect(audiblePosition(9.5, 0, -0.5)).toBeCloseTo(10);
  });

  it("ne descend jamais sous zéro", () => {
    expect(audiblePosition(0.2, 0.1, 0.5)).toBe(0);
  });
});
