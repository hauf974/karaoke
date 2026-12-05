import { describe, expect, it } from "vitest";
import { IDLE_SEARCH, LiveSearchState, liveSearchReducer } from "./useLiveSearch";

const LOADED: LiveSearchState<string[]> = { result: ["a"], loading: false, error: false };

describe("liveSearchReducer", () => {
  it("garde le dernier résultat affiché pendant la requête suivante", () => {
    expect(liveSearchReducer(LOADED, { type: "start" })).toEqual({ ...LOADED, loading: true });
  });

  it("remplace le résultat et efface une erreur précédente", () => {
    const failed = { result: null, loading: true, error: true };
    expect(liveSearchReducer<string[]>(failed, { type: "result", result: ["b"] })).toEqual({
      result: ["b"],
      loading: false,
      error: false,
    });
  });

  it("efface les résultats périmés en cas d'erreur", () => {
    expect(liveSearchReducer(LOADED, { type: "error" })).toEqual({
      result: null,
      loading: false,
      error: true,
    });
  });

  it("revient à l'état vide quand la recherche est désactivée", () => {
    expect(liveSearchReducer({ result: ["a"], loading: true, error: true }, { type: "disable" })).toEqual(
      IDLE_SEARCH,
    );
  });
});
