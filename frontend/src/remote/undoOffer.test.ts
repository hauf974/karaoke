import { describe, expect, it } from "vitest";
import { NO_UNDO_OFFER, UNDO_WINDOW_MS, remainingMs, undoOfferReducer } from "./undoOffer";

const pins = [{ entry_id: 3, position: 0 }];

describe("undoOfferReducer", () => {
  it("propose l'annulation après un tri, pendant six secondes", () => {
    const offered = undoOfferReducer(NO_UNDO_OFFER, { type: "sorted", pins, now: 1000 });
    expect(offered).toEqual({ kind: "offered", pins, expiresAt: 1000 + UNDO_WINDOW_MS });
    expect(UNDO_WINDOW_MS).toBe(6000);

    expect(undoOfferReducer(offered, { type: "tick", now: 6999 })).toBe(offered);
    expect(undoOfferReducer(offered, { type: "tick", now: 7000 })).toEqual(NO_UNDO_OFFER);
  });

  it("relance le délai à chaque nouveau tri, avec les nouveaux épinglages", () => {
    const first = undoOfferReducer(NO_UNDO_OFFER, { type: "sorted", pins, now: 0 });
    const second = undoOfferReducer(first, { type: "sorted", pins: [], now: 5000 });
    expect(second).toEqual({ kind: "offered", pins: [], expiresAt: 5000 + UNDO_WINDOW_MS });
    expect(undoOfferReducer(second, { type: "tick", now: 6000 })).toBe(second);
  });

  it("retire l'offre dès qu'elle est utilisée", () => {
    const offered = undoOfferReducer(NO_UNDO_OFFER, { type: "sorted", pins, now: 0 });
    expect(undoOfferReducer(offered, { type: "dismissed" })).toEqual(NO_UNDO_OFFER);
  });

  it("garde l'offre après une annulation refusée, avec un nouveau délai", () => {
    const offered = undoOfferReducer(NO_UNDO_OFFER, { type: "sorted", pins, now: 0 });
    const failed = undoOfferReducer(offered, { type: "failed", now: 5000 });
    expect(failed).toEqual({ kind: "offered", pins, expiresAt: 5000 + UNDO_WINDOW_MS });
    expect(undoOfferReducer(NO_UNDO_OFFER, { type: "failed", now: 1 })).toBe(NO_UNDO_OFFER);
  });

  it("ignore un tick sans offre", () => {
    expect(undoOfferReducer(NO_UNDO_OFFER, { type: "tick", now: 1 })).toBe(NO_UNDO_OFFER);
  });
});

describe("remainingMs", () => {
  it("donne le temps restant, jamais négatif, ou rien sans offre", () => {
    const offered = undoOfferReducer(NO_UNDO_OFFER, { type: "sorted", pins, now: 0 });
    expect(remainingMs(offered, 2000)).toBe(4000);
    expect(remainingMs(offered, 9000)).toBe(0);
    expect(remainingMs(NO_UNDO_OFFER, 0)).toBeNull();
  });
});
