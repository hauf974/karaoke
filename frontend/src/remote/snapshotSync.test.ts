import { describe, expect, it } from "vitest";
import { INITIAL_SYNC, acceptsReload, pollingAllowed, snapshotSyncReducer } from "./snapshotSync";

describe("snapshotSyncReducer et acceptsReload", () => {
  it("applique une relecture partie dans la génération courante", () => {
    expect(acceptsReload(INITIAL_SYNC, 0)).toBe(true);
  });

  it("ignore une relecture partie avant un ordre affiché localement", () => {
    const shown = snapshotSyncReducer(INITIAL_SYNC, "shown");
    expect(shown).toEqual({ generation: 1, sending: false });
    expect(acceptsReload(shown, 0)).toBe(false);
    expect(acceptsReload(shown, 1)).toBe(true);
  });

  it("ignore toute relecture pendant un envoi, et celles parties pendant l'envoi", () => {
    const sending = snapshotSyncReducer(INITIAL_SYNC, "sendStart");
    expect(acceptsReload(sending, sending.generation)).toBe(false);
    const done = snapshotSyncReducer(sending, "sendEnd");
    expect(done.sending).toBe(false);
    expect(acceptsReload(done, sending.generation)).toBe(false);
    expect(acceptsReload(done, done.generation)).toBe(true);
  });
});

describe("pollingAllowed", () => {
  it("suspend la relecture périodique pendant un envoi", () => {
    expect(pollingAllowed(INITIAL_SYNC)).toBe(true);
    expect(pollingAllowed(snapshotSyncReducer(INITIAL_SYNC, "sendStart"))).toBe(false);
  });
});
