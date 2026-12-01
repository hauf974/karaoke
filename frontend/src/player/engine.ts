import { quantizeSpeed } from "./pitch";
import { createTimebase, positionAt, rebase, type Timebase } from "./timebase";
import type { TrackBytes } from "./preload";

const FADE_SECONDS = 0.02;

/**
 * Moteur de lecture : mixe la voix et l'instrumental, applique le volume de la
 * voix et la vitesse. Pas de traitement de tonalité ici : c'est l'extension du
 * bloc H (bêta), qui s'insère entre `masterGain` et `ctx.destination` quand le
 * réglage d'administration l'active.
 *
 * Toute la logique de décision (bornes, arithmétique de position) vit dans
 * `pitch.ts` et `timebase.ts` : ce fichier ne fait qu'appeler l'API Web Audio.
 */
export class PlayerEngine {
  private readonly ctx: AudioContext;
  private readonly vocalGain: GainNode;
  private readonly instrumentalGain: GainNode;
  private readonly masterGain: GainNode;

  private vocalBuffer: AudioBuffer | null = null;
  private instrumentalBuffer: AudioBuffer | null = null;
  private vocalSource: AudioBufferSourceNode | null = null;
  private instrumentalSource: AudioBufferSourceNode | null = null;

  private timebase: Timebase;
  private speed = 1.0;
  private playing = false;

  constructor(audioContext: AudioContext) {
    this.ctx = audioContext;
    this.vocalGain = this.ctx.createGain();
    this.instrumentalGain = this.ctx.createGain();
    this.masterGain = this.ctx.createGain();

    this.vocalGain.connect(this.masterGain);
    this.instrumentalGain.connect(this.masterGain);
    this.masterGain.connect(this.ctx.destination);

    // Instrumental pur par défaut (section 8 du cahier des charges).
    this.vocalGain.gain.value = 0;
    this.timebase = createTimebase(0, this.ctx.currentTime, this.speed);

    this.ctx.addEventListener("statechange", () => {
      if (this.ctx.state === "suspended" && this.playing) {
        void this.ctx.resume();
      }
    });
  }

  get audioContext(): AudioContext {
    return this.ctx;
  }

  get isPlaying(): boolean {
    return this.playing;
  }

  /** Position de lecture courante, dans le domaine de la piste (secondes). */
  position(): number {
    return positionAt(this.timebase, this.ctx.currentTime);
  }

  async decode(bytes: TrackBytes): Promise<void> {
    // `decodeAudioData` détache le buffer qu'on lui passe : toujours une copie.
    const [vocal, instrumental] = await Promise.all([
      this.ctx.decodeAudioData(bytes.vocal.slice(0)),
      this.ctx.decodeAudioData(bytes.instrumental.slice(0)),
    ]);
    this.vocalBuffer = vocal;
    this.instrumentalBuffer = instrumental;
  }

  play(fromSeconds?: number): void {
    const offset = fromSeconds ?? this.position();
    this.startSources(offset);
    this.playing = true;
    if (this.ctx.state === "suspended") {
      void this.ctx.resume();
    }
  }

  async pause(): Promise<void> {
    if (!this.playing) {
      return;
    }
    const frozenPosition = this.position();
    await this.fadeTo(0);
    await this.ctx.suspend();
    this.playing = false;
    this.timebase = createTimebase(frozenPosition, this.ctx.currentTime, this.speed);
  }

  seek(offsetSeconds: number): void {
    const wasPlaying = this.playing;
    this.startSources(offsetSeconds);
    this.playing = wasPlaying;
  }

  setVocalVolume(volume: number): void {
    this.vocalGain.gain.setValueAtTime(volume, this.ctx.currentTime);
  }

  setSpeed(speed: number): void {
    const quantized = quantizeSpeed(speed);
    const at = this.ctx.currentTime + 0.03;
    this.timebase = rebase(this.timebase, this.ctx.currentTime, quantized);
    this.speed = quantized;
    for (const source of [this.vocalSource, this.instrumentalSource]) {
      if (!source) {
        continue;
      }
      source.playbackRate.cancelScheduledValues(at);
      source.playbackRate.setValueAtTime(quantized, at);
    }
  }

  dispose(): void {
    this.vocalSource?.disconnect();
    this.instrumentalSource?.disconnect();
  }

  private startSources(offsetSeconds: number): void {
    if (!this.vocalBuffer || !this.instrumentalBuffer) {
      throw new Error("Aucune piste décodée");
    }
    this.vocalSource?.disconnect();
    this.instrumentalSource?.disconnect();

    const vocalSource = this.ctx.createBufferSource();
    vocalSource.buffer = this.vocalBuffer;
    vocalSource.playbackRate.value = this.speed;
    vocalSource.connect(this.vocalGain);

    const instrumentalSource = this.ctx.createBufferSource();
    instrumentalSource.buffer = this.instrumentalBuffer;
    instrumentalSource.playbackRate.value = this.speed;
    instrumentalSource.connect(this.instrumentalGain);

    // Même instant de départ pour les deux sources : synchronisme garanti.
    const when = this.ctx.currentTime;
    vocalSource.start(when, offsetSeconds);
    instrumentalSource.start(when, offsetSeconds);

    this.vocalSource = vocalSource;
    this.instrumentalSource = instrumentalSource;
    this.timebase = createTimebase(offsetSeconds, when, this.speed);
  }

  private async fadeTo(value: number): Promise<void> {
    const t = this.ctx.currentTime;
    this.masterGain.gain.cancelScheduledValues(t);
    this.masterGain.gain.setValueAtTime(this.masterGain.gain.value, t);
    this.masterGain.gain.linearRampToValueAtTime(value, t + FADE_SECONDS);
    await new Promise((resolve) => setTimeout(resolve, FADE_SECONDS * 1000));
  }
}
