import { describe, expect, it } from "vitest";
import type { AnnouncementPublic, DisplaySettings, NextUp } from "../api";
import { selectBannerText } from "./banner";

const SETTINGS: DisplaySettings = {
  inter_song_wait_seconds: 5,
  banner_enabled: true,
  announcement_display_seconds: 10,
  announcement_pause_seconds: 20,
  next_singer_lead_seconds: 30,
  waiting_screen_enabled: true,
  autonomous_mode: false,
  session_code: null,
};

const NEXT_UP: NextUp = {
  queue_entry_id: 1,
  track_id: 7,
  artist: "Artiste",
  title: "Un titre",
  singer_name: "Kevin",
};

const ANNOUNCEMENTS: AnnouncementPublic[] = [
  { id: 1, text: "Première annonce" },
  { id: 2, text: "Seconde annonce" },
];

describe("selectBannerText", () => {
  it("n'affiche rien quand le bandeau est désactivé", () => {
    expect(
      selectBannerText({
        announcements: ANNOUNCEMENTS,
        nextUp: NEXT_UP,
        remainingSeconds: 5, // dans la fenêtre « à suivre »
        elapsedMs: 0,
        settings: { ...SETTINGS, banner_enabled: false },
      }),
    ).toBeNull();
  });

  it("n'affiche rien sans annonce et hors fenêtre de fin", () => {
    expect(
      selectBannerText({
        announcements: [],
        nextUp: null,
        remainingSeconds: 120,
        elapsedMs: 0,
        settings: SETTINGS,
      }),
    ).toBeNull();
  });

  it("affiche la première annonce en début de cycle", () => {
    expect(
      selectBannerText({
        announcements: ANNOUNCEMENTS,
        nextUp: null,
        remainingSeconds: 120,
        elapsedMs: 0,
        settings: SETTINGS,
      }),
    ).toBe("Première annonce");
  });

  it("n'affiche rien pendant la pause entre deux annonces", () => {
    // slot = 10 + 20 = 30 s ; à 15 s, on est dans la pause de la première annonce.
    expect(
      selectBannerText({
        announcements: ANNOUNCEMENTS,
        nextUp: null,
        remainingSeconds: 120,
        elapsedMs: 15000,
        settings: SETTINGS,
      }),
    ).toBeNull();
  });

  it("passe à l'annonce suivante au cycle suivant", () => {
    // slot = 30 s ; à 30 s, on entre dans le créneau de la seconde annonce.
    expect(
      selectBannerText({
        announcements: ANNOUNCEMENTS,
        nextUp: null,
        remainingSeconds: 120,
        elapsedMs: 30000,
        settings: SETTINGS,
      }),
    ).toBe("Seconde annonce");
  });

  it("reboucle après la dernière annonce", () => {
    // cycle complet = 2 * 30 s = 60 s.
    expect(
      selectBannerText({
        announcements: ANNOUNCEMENTS,
        nextUp: null,
        remainingSeconds: 120,
        elapsedMs: 60000,
        settings: SETTINGS,
      }),
    ).toBe("Première annonce");
  });

  it("annonce le chanteur suivant dans la fenêtre finale, à la place de la rotation", () => {
    expect(
      selectBannerText({
        announcements: ANNOUNCEMENTS,
        nextUp: NEXT_UP,
        remainingSeconds: 10,
        elapsedMs: 0,
        settings: SETTINGS,
      }),
    ).toBe("À suivre : Kevin avec Un titre");
  });

  it("ne bascule pas sur « à suivre » sans piste suivante connue", () => {
    expect(
      selectBannerText({
        announcements: ANNOUNCEMENTS,
        nextUp: null,
        remainingSeconds: 5,
        elapsedMs: 0,
        settings: SETTINGS,
      }),
    ).toBe("Première annonce");
  });

  it("ne bascule pas sur « à suivre » si le temps restant est inconnu", () => {
    expect(
      selectBannerText({
        announcements: ANNOUNCEMENTS,
        nextUp: NEXT_UP,
        remainingSeconds: null,
        elapsedMs: 0,
        settings: SETTINGS,
      }),
    ).toBe("Première annonce");
  });

  it("reste sur la rotation hors de la fenêtre finale", () => {
    expect(
      selectBannerText({
        announcements: ANNOUNCEMENTS,
        nextUp: NEXT_UP,
        remainingSeconds: 31,
        elapsedMs: 0,
        settings: SETTINGS,
      }),
    ).toBe("Première annonce");
  });
});
