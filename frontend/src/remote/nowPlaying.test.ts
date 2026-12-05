import { describe, expect, it } from "vitest";
import { QueueEntry, TrackSummary } from "../api";
import { PlaybackState } from "../player/usePlayback";
import { canAdvance, canWait, effectsVisible, formatRemaining, nowPlaying } from "./nowPlaying";

const track: TrackSummary = {
  id: 7,
  artist: "Dalida",
  title: "Mourir sur scène",
  duration_seconds: 200,
  status: "ready",
  has_lyrics: true,
};

function entry(overrides: Partial<QueueEntry> = {}): QueueEntry {
  return {
    id: 1,
    status: "waiting",
    pinned: false,
    requested_at: "2026-12-05T20:00:00Z",
    singer_id: 1,
    singer_name: "Julie",
    track_id: 7,
    artist: "Dalida",
    title: "Mourir sur scène",
    duration_seconds: 200,
    ...overrides,
  };
}

const state = (audio_effects_enabled: boolean): PlaybackState => ({
  track_id: 7,
  playing: true,
  position_seconds: 0,
  vocal_volume: 0,
  semitones: 0,
  speed: 1,
  audio_effects_enabled,
  revision: 1,
});

describe("nowPlaying", () => {
  it("rien sans piste chargée", () => {
    expect(nowPlaying(null, entry({ status: "playing" }))).toBeNull();
  });

  it("titre, artiste et chanteur de l'entrée en cours", () => {
    expect(nowPlaying(track, entry({ status: "playing" }))).toEqual({
      title: "Mourir sur scène",
      artist: "Dalida",
      singer: "Julie",
    });
  });

  it("pas de chanteur si l'entrée en cours porte une autre piste ou s'il n'y en a pas", () => {
    expect(nowPlaying(track, entry({ track_id: 8 }))?.singer).toBeNull();
    expect(nowPlaying(track, null)?.singer).toBeNull();
  });
});

describe("formatRemaining", () => {
  it("minutes et secondes restantes, arrondies, jamais négatives", () => {
    expect(formatRemaining(200, 15.2)).toBe("reste 3:05");
    expect(formatRemaining(200, 0)).toBe("reste 3:20");
    expect(formatRemaining(30, 29.6)).toBe("reste 0:00");
    expect(formatRemaining(30, 45)).toBe("reste 0:00");
  });
});

describe("effectsVisible", () => {
  it("suit le réglage bêta, masqué tant que l'état est inconnu", () => {
    expect(effectsVisible(state(true))).toBe(true);
    expect(effectsVisible(state(false))).toBe(false);
    expect(effectsVisible(null)).toBe(false);
  });
});

describe("canAdvance et canWait", () => {
  const playing = entry({ id: 1, status: "playing" });
  const waiting = entry({ id: 2 });
  const onHold = entry({ id: 3, status: "on_hold" });

  it("Suivant : une chanson en cours ou une chanson à lancer", () => {
    expect(canAdvance(playing, [])).toBe(true);
    expect(canAdvance(null, [waiting])).toBe(true);
    expect(canAdvance(null, [onHold])).toBe(false);
    expect(canAdvance(null, [])).toBe(false);
  });

  it("Attendre : une chanson en cours et une suivante en attente", () => {
    expect(canWait(playing, [waiting])).toBe(true);
    expect(canWait(playing, [onHold])).toBe(false);
    expect(canWait(null, [waiting])).toBe(false);
  });
});
