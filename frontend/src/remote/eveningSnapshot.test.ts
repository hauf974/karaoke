import { describe, expect, it } from "vitest";
import { ApiError, EveningState, QueueEntry } from "../api";
import { NO_EVENING, loadEveningSnapshot } from "./eveningSnapshot";

const evening = { id: 1 } as EveningState;
const queue = [{ id: 2 }] as QueueEntry[];
const current = { id: 3 } as QueueEntry;

const notFound = () => Promise.reject(new ApiError(404, "Aucune soirée ouverte"));

describe("loadEveningSnapshot", () => {
  it("rassemble soirée, file et chanson en cours", async () => {
    const snapshot = await loadEveningSnapshot({
      getEvening: async () => evening,
      getQueue: async () => queue,
      getCurrentEntry: async () => current,
    });
    expect(snapshot).toEqual({ evening, queue, current });
  });

  it("donne un état vide sans soirée, même fermée entre deux requêtes", async () => {
    const closed = { getEvening: notFound, getQueue: notFound, getCurrentEntry: notFound };
    expect(await loadEveningSnapshot(closed)).toBe(NO_EVENING);
    const closing = { ...closed, getEvening: async () => evening };
    expect(await loadEveningSnapshot(closing)).toBe(NO_EVENING);
  });

  it("propage une autre erreur, pour garder le dernier état connu", async () => {
    const offline = new TypeError("Failed to fetch");
    await expect(
      loadEveningSnapshot({
        getEvening: () => Promise.reject(offline),
        getQueue: async () => queue,
        getCurrentEntry: async () => current,
      }),
    ).rejects.toBe(offline);
  });
});
