import { describe, expect, it, vi } from "vitest";
import { TrackBytesCache } from "./preload";

function buffer(byte: number): ArrayBuffer {
  return new Uint8Array([byte]).buffer;
}

describe("TrackBytesCache", () => {
  it("récupère la voix et l'instrumental de la piste demandée", async () => {
    const fetcher = vi.fn(async (url: string) => buffer(url.includes("vocal") ? 1 : 2));
    const cache = new TrackBytesCache(fetcher);

    const bytes = await cache.ensure(7);

    expect(new Uint8Array(bytes.vocal)).toEqual(new Uint8Array([1]));
    expect(new Uint8Array(bytes.instrumental)).toEqual(new Uint8Array([2]));
    expect(fetcher).toHaveBeenCalledWith("/api/library/tracks/7/audio/vocal");
    expect(fetcher).toHaveBeenCalledWith("/api/library/tracks/7/audio/instrumental");
  });

  it("ne refait pas la requête pour une piste déjà en cache", async () => {
    const fetcher = vi.fn(async () => buffer(0));
    const cache = new TrackBytesCache(fetcher);

    await cache.ensure(1);
    await cache.ensure(1);

    expect(fetcher).toHaveBeenCalledTimes(2); // vocal + instrumental, une seule fois
    expect(cache.has(1)).toBe(true);
  });

  it("déduplique deux demandes concurrentes sur la même piste", async () => {
    // Chaque appel (voix, instrumental) a son propre résolveur : une seule
    // variable partagée écraserait le premier résolveur avec le second.
    const resolvers: Array<() => void> = [];
    const fetcher = vi.fn(
      () =>
        new Promise<ArrayBuffer>((resolve) => {
          resolvers.push(() => resolve(buffer(0)));
        }),
    );
    const cache = new TrackBytesCache(fetcher);

    const first = cache.ensure(1);
    const second = cache.ensure(1);

    resolvers.forEach((resolve) => resolve());
    await Promise.all([first, second]);

    expect(fetcher).toHaveBeenCalledTimes(2); // pas 4 : la seconde demande attend la première
  });

  it("évince la piste la moins récemment utilisée au-delà de la capacité", async () => {
    const fetcher = vi.fn(async () => buffer(0));
    const cache = new TrackBytesCache(fetcher, 2);

    await cache.ensure(1);
    await cache.ensure(2);
    await cache.ensure(3); // capacité 2 : la piste 1 doit être évincée

    expect(cache.has(1)).toBe(false);
    expect(cache.has(2)).toBe(true);
    expect(cache.has(3)).toBe(true);
  });

  it("une piste réutilisée n'est pas évincée avant les autres", async () => {
    const fetcher = vi.fn(async () => buffer(0));
    const cache = new TrackBytesCache(fetcher, 2);

    await cache.ensure(1);
    await cache.ensure(2);
    await cache.ensure(1); // réutilisée : redevient la plus récente
    await cache.ensure(3); // doit évincer 2, pas 1

    expect(cache.has(1)).toBe(true);
    expect(cache.has(2)).toBe(false);
    expect(cache.has(3)).toBe(true);
  });

  it("ne laisse pas d'entrée corrompue après un échec réseau", async () => {
    const fetcher = vi.fn(async () => {
      throw new Error("coupure réseau");
    });
    const cache = new TrackBytesCache(fetcher);

    await expect(cache.ensure(1)).rejects.toThrow("coupure réseau");
    expect(cache.has(1)).toBe(false);
  });

  it("permet de réessayer après un échec", async () => {
    let attempt = 0;
    const fetcher = vi.fn(async () => {
      attempt += 1;
      if (attempt <= 2) {
        throw new Error("coupure réseau");
      }
      return buffer(0);
    });
    const cache = new TrackBytesCache(fetcher);

    await expect(cache.ensure(1)).rejects.toThrow();
    await cache.ensure(1);

    expect(cache.has(1)).toBe(true);
  });

  it("evictExcept retire tout sauf les pistes indiquées", async () => {
    const fetcher = vi.fn(async () => buffer(0));
    const cache = new TrackBytesCache(fetcher, 10);

    await cache.ensure(1);
    await cache.ensure(2);
    await cache.ensure(3);

    cache.evictExcept([2]);

    expect(cache.has(1)).toBe(false);
    expect(cache.has(2)).toBe(true);
    expect(cache.has(3)).toBe(false);
  });

  it("evictExcept garde la piste en cours et la piste préchargée (bloc E)", async () => {
    const fetcher = vi.fn(async () => buffer(0));
    const cache = new TrackBytesCache(fetcher, 10);

    await cache.ensure(1); // ancienne piste
    await cache.ensure(2); // piste en cours
    await cache.ensure(3); // piste suivante préchargée

    cache.evictExcept([2, 3]);

    expect(cache.has(1)).toBe(false);
    expect(cache.has(2)).toBe(true);
    expect(cache.has(3)).toBe(true);
  });
});
