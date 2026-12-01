export interface Fetcher {
  (url: string): Promise<ArrayBuffer>;
}

export interface TrackBytes {
  vocal: ArrayBuffer;
  instrumental: ArrayBuffer;
}

/**
 * Cache des octets compressés des pistes (pas des `AudioBuffer` décodés : un
 * `AudioBuffer` PCM de 4 minutes en stéréo fait environ 90 Mo, les octets
 * Opus en font quelques méga-octets). Le décodage se fait ailleurs, au
 * moment de jouer.
 *
 * Important : `AudioContext.decodeAudioData` détache l'`ArrayBuffer` qu'on
 * lui passe (il devient inutilisable). L'appelant doit toujours décoder une
 * copie (`bytes.slice(0)`), jamais le buffer renvoyé par ce cache directement.
 */
export class TrackBytesCache {
  private readonly entries = new Map<number, TrackBytes>();
  private readonly order: number[] = [];
  private readonly pending = new Map<number, Promise<TrackBytes>>();

  constructor(
    private readonly fetcher: Fetcher,
    private readonly capacity = 3,
  ) {}

  has(trackId: number): boolean {
    return this.entries.has(trackId);
  }

  async ensure(trackId: number): Promise<TrackBytes> {
    const cached = this.entries.get(trackId);
    if (cached) {
      this.touch(trackId);
      return cached;
    }

    const inFlight = this.pending.get(trackId);
    if (inFlight) {
      return inFlight;
    }

    const promise = this.fetchAndStore(trackId);
    this.pending.set(trackId, promise);
    try {
      return await promise;
    } finally {
      this.pending.delete(trackId);
    }
  }

  evictExcept(keep: readonly number[]): void {
    const keepSet = new Set(keep);
    for (const trackId of [...this.entries.keys()]) {
      if (!keepSet.has(trackId)) {
        this.evict(trackId);
      }
    }
  }

  private async fetchAndStore(trackId: number): Promise<TrackBytes> {
    const [vocal, instrumental] = await Promise.all([
      this.fetcher(`/api/library/tracks/${trackId}/audio/vocal`),
      this.fetcher(`/api/library/tracks/${trackId}/audio/instrumental`),
    ]);
    const bytes: TrackBytes = { vocal, instrumental };
    this.entries.set(trackId, bytes);
    this.touch(trackId);
    this.evictOverCapacity();
    return bytes;
  }

  private touch(trackId: number): void {
    const index = this.order.indexOf(trackId);
    if (index !== -1) {
      this.order.splice(index, 1);
    }
    this.order.push(trackId);
  }

  private evict(trackId: number): void {
    this.entries.delete(trackId);
    const index = this.order.indexOf(trackId);
    if (index !== -1) {
      this.order.splice(index, 1);
    }
  }

  private evictOverCapacity(): void {
    while (this.order.length > this.capacity) {
      const oldest = this.order.shift();
      if (oldest !== undefined) {
        this.entries.delete(oldest);
      }
    }
  }
}
