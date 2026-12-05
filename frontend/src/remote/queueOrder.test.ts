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

  it("réépingle les tuiles épinglées décalées d'un rang", () => {
    const entries = [entry(1), entry(2, true), entry(3), entry(4)];
    const plan = planMove(entries, 4, 1)!;
    expect(ids(plan.order)).toEqual([4, 1, 2, 3]);
    expect(plan.pins).toEqual([
      { entry_id: 4, position: 0 },
      { entry_id: 2, position: 2 },
    ]);
  });

  it("ne touche pas aux épinglages hors de la plage parcourue", () => {
    const entries = [entry(1, true), entry(2), entry(3), entry(4, true)];
    expect(planMove(entries, 3, 2)!.pins).toEqual([{ entry_id: 3, position: 1 }]);
  });

  it("ne fait rien sur place ou pour une tuile inconnue", () => {
    const entries = [entry(1), entry(2)];
    expect(planMove(entries, 1, 1)).toBeNull();
    expect(planMove(entries, 9, 1)).toBeNull();
    expect(planMove(entries, 1, 9)).toBeNull();
  });
});
