import { afterEach, describe, expect, it, vi } from "vitest";
import { api, parseErrorBody } from "./api";

describe("routes de la file ajoutées au sprint 4", () => {
  afterEach(() => vi.unstubAllGlobals());

  // Chaque appel : méthode, chemin et corps JSON envoyés au serveur.
  async function sent(call: () => Promise<unknown>) {
    const fetchMock = vi.fn(async () => new Response("null", { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    await call();
    const [path, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    return { method: init.method, path, body: init.body ? JSON.parse(init.body as string) : undefined };
  }

  it("Attendre transmet l'entrée attendue", async () => {
    expect(await sent(() => api.waitCurrent(4))).toEqual({
      method: "POST",
      path: "/api/remote/queue/wait",
      body: { expected_entry_id: 4 },
    });
  });

  it("chanson en cours, chanteur, tri automatique et annulation", async () => {
    expect(await sent(() => api.getCurrentEntry())).toEqual({
      method: "GET",
      path: "/api/remote/queue/current",
      body: undefined,
    });
    expect(await sent(() => api.changeEntrySinger(3, "Julie"))).toEqual({
      method: "PUT",
      path: "/api/remote/queue/3/singer",
      body: { singer_name: "Julie" },
    });
    expect(await sent(() => api.autoSortQueue())).toEqual({
      method: "POST",
      path: "/api/remote/queue/auto-sort",
      body: undefined,
    });
    const pins = [{ entry_id: 3, position: 1 }];
    expect(await sent(() => api.reorderQueue([3, 4], pins))).toEqual({
      method: "PUT",
      path: "/api/remote/queue/order",
      body: { expected_ids: [3, 4], pins },
    });
    expect(await sent(() => api.advanceQueue({ expect_idle: true }))).toEqual({
      method: "POST",
      path: "/api/remote/queue/advance",
      body: { expect_idle: true },
    });
    expect(await sent(() => api.undoAutoSort(pins))).toEqual({
      method: "POST",
      path: "/api/remote/queue/auto-sort/undo",
      body: { pins },
    });
  });
});

describe("parseErrorBody", () => {
  it("affiche le texte d'un détail FastAPI plutôt que le JSON brut", () => {
    const body = JSON.stringify({ detail: "Ce titre est déjà chanté ou déjà en attente ce soir" });
    expect(parseErrorBody(body, "Conflict")).toEqual({
      message: "Ce titre est déjà chanté ou déjà en attente ce soir",
    });
  });

  it("garde le détail structuré des routes à code d'erreur", () => {
    const body = JSON.stringify({ detail: { code: "track_exists", track_id: 4 } });
    expect(parseErrorBody(body, "Conflict")).toEqual({
      message: body,
      detail: { code: "track_exists", track_id: 4 },
    });
  });

  it("résume une erreur de validation (422) en « Saisie invalide. »", () => {
    const body = JSON.stringify({
      detail: [{ type: "string_too_short", loc: ["body", "artist"], msg: "String should have at least 1 character" }],
    });
    expect(parseErrorBody(body, "Unprocessable Entity")).toEqual({ message: "Saisie invalide." });
  });

  it("rend le texte brut d'un corps non JSON, ou le statut s'il est vide", () => {
    expect(parseErrorBody("Bad Gateway", "x")).toEqual({ message: "Bad Gateway" });
    expect(parseErrorBody("", "Internal Server Error")).toEqual({
      message: "Internal Server Error",
    });
  });
});
