import { describe, expect, it } from "vitest";
import { planMove } from "./queueOrder";

const entry = (id: number, pinned = false) => ({ id, pinned });
const ids = (entries: { id: number }[]) => entries.map((item) => item.id);

describe("planMove", () => {
  it("épingle la tuile déposée à sa nouvelle place, vers le haut comme vers le bas", () => {
    const entries = [entry(1), entry(2), entry(3), entry(4)];

    const up = planMove(entries, 4, 2)!;
    expect(ids(up.order)).toEqual([1, 4, 2, 3]);
    expect(up.order[1]).toEqual({ id: 4, pinned: true });
    expect(up.pins).toEqual([{ entry_id: 4, position: 1 }]);

    const down = planMove(entries, 1, 3)!;
    expect(ids(down.order)).toEqual([2, 3, 1, 4]);
    expect(down.pins).toEqual([{ entry_id: 1, position: 2 }]);
  });

  it("renvoie chaque épinglage à son rang affiché, même hors de la plage parcourue", () => {
    const entries = [entry(1, true), entry(2), entry(3), entry(4, true)];
    expect(planMove(entries, 3, 2)!.pins).toEqual([
      { entry_id: 1, position: 0 },
      { entry_id: 3, position: 1 },
      { entry_id: 4, position: 3 },
    ]);
  });

  it("épinglages périmés : tri à l'ajout désactivé, deux chansons passées, E déposée sur D", () => {
    // A à E épinglées de 0 à 4 ; A et B sont passées, C, D et E gardent des
    // rangs stockés 2, 3 et 4 mais sont affichées aux rangs 0, 1 et 2.
    const [c, d, e] = [entry(3, true), entry(4, true), entry(5, true)];
    const plan = planMove([c, d, e], 5, 4)!;
    expect(ids(plan.order)).toEqual([3, 5, 4]);
    expect(plan.expectedIds).toEqual([3, 4, 5]);
    expect(plan.pins).toEqual([
      { entry_id: 3, position: 0 },
      { entry_id: 5, position: 1 },
      { entry_id: 4, position: 2 },
    ]);
  });

  it("ne fait rien sur place ou pour une tuile inconnue", () => {
    const entries = [entry(1), entry(2)];
    expect(planMove(entries, 1, 1)).toBeNull();
    expect(planMove(entries, 9, 1)).toBeNull();
    expect(planMove(entries, 1, 9)).toBeNull();
  });
});
