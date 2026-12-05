import { describe, expect, it, vi } from "vitest";
import type { TrackSummary } from "../api";
import { isBlankQuery, keepLyricsOpen, makeTrackListLoader, trackListSource } from "./trackList";

const TRACK: TrackSummary = {
  id: 1,
  artist: "Francis Cabrel",
  title: "Je l'aime à mourir",
  duration_seconds: 200,
  status: "ready",
  has_lyrics: true,
};

describe("trackListSource", () => {
  it("affiche les plus chantées pour une saisie vide ou blanche", () => {
    expect(isBlankQuery("")).toBe(true);
    expect(trackListSource("")).toBe("most-played");
    expect(trackListSource("   ")).toBe("most-played");
  });

  it("cherche dès la première lettre", () => {
    expect(isBlankQuery(" c ")).toBe(false);
    expect(trackListSource("c")).toBe("search");
  });
});

describe("makeTrackListLoader", () => {
  it("n'appelle jamais la recherche avec une saisie vide", async () => {
    const mostPlayed = vi.fn(async () => [TRACK]);
    const search = vi.fn(async () => []);
    const load = makeTrackListLoader({ mostPlayed, search });

    expect(await load("  ")).toEqual({ source: "most-played", tracks: [TRACK] });
    expect(search).not.toHaveBeenCalled();
  });

  it("transmet la saisie débarrassée des espaces autour", async () => {
    const mostPlayed = vi.fn(async () => []);
    const search = vi.fn(async () => [TRACK]);
    const load = makeTrackListLoader({ mostPlayed, search });

    expect(await load(" cabrel mourir ")).toEqual({ source: "search", tracks: [TRACK] });
    expect(search).toHaveBeenCalledWith("cabrel mourir");
    expect(mostPlayed).not.toHaveBeenCalled();
  });
});

describe("keepLyricsOpen", () => {
  it("reste fermée tant que le bouton n'a pas été pressé", () => {
    expect(keepLyricsOpen(false, "mourir")).toBe(false);
  });

  it("reste ouverte tant que la saisie n'est pas vidée", () => {
    expect(keepLyricsOpen(true, "mouri")).toBe(true);
    expect(keepLyricsOpen(true, "")).toBe(false);
    expect(keepLyricsOpen(true, "  ")).toBe(false);
  });
});
