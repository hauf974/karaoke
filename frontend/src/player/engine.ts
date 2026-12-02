// Import de type seul : erasé à la compilation, ne charge rien au moment de
// l'exécution. La classe réelle est chargée par un `import()` dynamique dans
// `insertToneNode`, uniquement quand l'étage de tonalité est activé. C'est
// indispensable : `SoundTouchNode extends AudioWorkletNode`, et la classe
// `AudioWorkletNode` n'existe pas dans un contexte non sécurisé (HTTP sur une
// adresse qui n'est pas localhost). Un import statique en tête de ce fichier
// ferait planter l'application entière au chargement, sur toutes les routes,
// puisque `engine.ts` est importé par l'écran dès le premier rendu.
import type { SoundTouchNode } from "@soundtouchjs/audio-worklet";
import { clampSemitones, quantizeSpeed } from "./pitch";
import { createTimebase, positionAt, rebase, type Timebase } from "./timebase";
import type { TrackBytes } from "./preload";

const FADE_SECONDS = 0.02;

/**
 * Moteur de lecture : mixe la voix et l'instrumental, applique le volume de la
 * voix et la vitesse. L'étage de tonalité (bêta, bloc H) est optionnel : il ne
 * se charge que si `enableEffects` est appelé, et reste alors branché en
 * permanence tant que l'option est active, sans contournement automatique en
 * réglage neutre. C'est une simplification assumée par rapport au plan
 * initial (le contournement dynamique, pour éviter le coût processeur du
 * traitement même à zéro demi-ton, demanderait une bascule de graphe en
 * direct avec fondus des deux côtés) : acceptable puisque l'option est
 * désactivée par défaut et que l'administrateur qui l'active a déjà accepté
 * le compromis.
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

  private toneNode: SoundTouchNode | null = null;
  private enablingEffects: Promise<void> | null = null;

  private timebase: Timebase;
  private speed = 1.0;
  private semitones = 0;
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

    // Le contexte est créé dans un geste utilisateur (politique de lecture
    // automatique) et démarre donc déjà « running » : sans cette suspension,
    // `ctx.currentTime` avance dès la construction, avant le premier `play()`,
    // et `position()` dérive alors que rien ne joue. `play()` le réveille déjà
    // (`if suspended, resume`) : la première lecture n'est donc pas affectée,
    // le geste initial suffit aussi à autoriser les reprises programmatiques
    // ultérieures (déclenchées par une commande de la télécommande, sans geste).
    void this.ctx.suspend();

    this.ctx.addEventListener("statechange", () => {
      if (this.ctx.state === "suspended" && this.playing) {
        void this.ctx.resume();
      }
    });
  }

  /** Charge et insère l'étage de tonalité (bêta). Sans effet si déjà actif ;
   * les appels concurrents partagent le même chargement. */
  async enableEffects(processorUrl: string): Promise<void> {
    if (this.toneNode) {
      return;
    }
    if (!this.enablingEffects) {
      this.enablingEffects = this.insertToneNode(processorUrl);
    }
    return this.enablingEffects;
  }

  private async insertToneNode(processorUrl: string): Promise<void> {
    if (typeof AudioWorkletNode === "undefined") {
      throw new Error(
        "AudioWorkletNode indisponible : il faut HTTPS ou localhost pour l'étage de tonalité.",
      );
    }
    const { SoundTouchNode } = await import("@soundtouchjs/audio-worklet");
    await SoundTouchNode.register(this.ctx, processorUrl);
    const node = new SoundTouchNode({ context: this.ctx });
    const at = this.ctx.currentTime;
    node.playbackRate.setValueAtTime(this.speed, at);
    node.pitchSemitones.setValueAtTime(this.semitones, at);
    this.masterGain.disconnect();
    this.masterGain.connect(node);
    node.connect(this.ctx.destination);
    this.toneNode = node;
  }

  /** Dernières métriques du processeur de tonalité (sous-alimentation, etc.),
   * pour le panneau de diagnostic. `null` si l'étage n'est pas actif. */
  get toneMetrics() {
    return this.toneNode?.metrics ?? null;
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

  /** Durée de la piste décodée (secondes), 0 si rien n'est encore décodé. */
  get duration(): number {
    if (!this.vocalBuffer || !this.instrumentalBuffer) {
      return 0;
    }
    return Math.min(this.vocalBuffer.duration, this.instrumentalBuffer.duration);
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
    if (quantized === this.speed) {
      return;
    }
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
    // Même vitesse côté étage de tonalité : c'est lui qui compense le
    // décalage de hauteur parasite introduit par `playbackRate`.
    this.toneNode?.playbackRate.cancelScheduledValues(at);
    this.toneNode?.playbackRate.setValueAtTime(quantized, at);
  }

  /** Tonalité en demi-tons (bêta). Sans effet si l'étage n'est pas chargé. */
  setSemitones(semitones: number): void {
    const clamped = clampSemitones(semitones);
    if (clamped === this.semitones) {
      return;
    }
    this.semitones = clamped;
    this.toneNode?.pitchSemitones.setValueAtTime(clamped, this.ctx.currentTime);
  }

  dispose(): void {
    this.vocalSource?.disconnect();
    this.instrumentalSource?.disconnect();
    this.toneNode?.disconnect();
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
