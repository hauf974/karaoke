import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { createLiveSearch } from "./liveSearch";

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (error: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("createLiveSearch", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("ne lance qu'une requête pour une rafale de lettres, avec la dernière saisie", async () => {
    const run = vi.fn(async (query: string) => query.toUpperCase());
    const onResult = vi.fn();
    const search = createLiveSearch({ delayMs: 200, run, onResult });

    search.update("m");
    vi.advanceTimersByTime(100);
    search.update("mo");
    vi.advanceTimersByTime(100);
    search.update("mou");
    expect(run).not.toHaveBeenCalled();

    await vi.advanceTimersByTimeAsync(200);
    expect(run).toHaveBeenCalledTimes(1);
    expect(run).toHaveBeenCalledWith("mou");
    expect(onResult).toHaveBeenCalledWith("MOU");
  });

  it("ignore une réponse arrivée après une saisie plus récente", async () => {
    const slow = deferred<string>();
    const fast = deferred<string>();
    const run = vi.fn().mockReturnValueOnce(slow.promise).mockReturnValueOnce(fast.promise);
    const onResult = vi.fn();
    const search = createLiveSearch({ delayMs: 50, run, onResult });

    search.update("ca");
    await vi.advanceTimersByTimeAsync(50);
    search.update("cab");
    await vi.advanceTimersByTimeAsync(50);

    fast.resolve("cab");
    await vi.advanceTimersByTimeAsync(0);
    slow.resolve("ca");
    await vi.advanceTimersByTimeAsync(0);

    expect(onResult).toHaveBeenCalledTimes(1);
    expect(onResult).toHaveBeenCalledWith("cab");
  });

  it("signale le départ de chaque requête et ses erreurs récentes seulement", async () => {
    const failing = deferred<string>();
    const onStart = vi.fn();
    const onError = vi.fn();
    const search = createLiveSearch({
      delayMs: 10,
      run: () => failing.promise,
      onStart,
      onResult: vi.fn(),
      onError,
    });

    search.update("x");
    await vi.advanceTimersByTimeAsync(10);
    expect(onStart).toHaveBeenCalledTimes(1);
    failing.reject(new Error("réseau"));
    await vi.advanceTimersByTimeAsync(0);
    expect(onError).toHaveBeenCalledTimes(1);
  });

  it("annule la requête programmée et ignore celle en vol", async () => {
    const pending = deferred<string>();
    const run = vi.fn().mockReturnValueOnce(pending.promise);
    const onResult = vi.fn();
    const onError = vi.fn();
    const search = createLiveSearch({ delayMs: 10, run, onResult, onError });

    search.update("a");
    await vi.advanceTimersByTimeAsync(10);
    search.cancel();
    pending.resolve("a");
    search.update("b");
    search.cancel();
    await vi.advanceTimersByTimeAsync(50);

    expect(run).toHaveBeenCalledTimes(1);
    expect(onResult).not.toHaveBeenCalled();
    expect(onError).not.toHaveBeenCalled();
  });
});
