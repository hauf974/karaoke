import { CSSProperties, useEffect, useRef, useState } from "react";
import { TrackSummary, api } from "../api";
import { LoginGate } from "../components/LoginGate";
import { LrcLine, LyricsView, selectLyrics } from "../lyrics/select";
import { PlayerEngine } from "../player/engine";
import { TrackBytesCache } from "../player/preload";
import { audiblePosition } from "../player/timebase";
import { usePlayback } from "../player/usePlayback";

const EMPTY_VIEW: LyricsView = { previous: null, current: null, next: null, fill: 0 };
const TONE_PROCESSOR_URL = "/assets/soundtouch-processor.js?v=2.1.1";

export function ScreenPage() {
  return (
    <LoginGate space="remote" title="Écran">
      {() => <Screen />}
    </LoginGate>
  );
}

const PROGRESS_REPORT_MS = 1000;

function Screen() {
  const { state, connected, send } = usePlayback();
  const engineRef = useRef<PlayerEngine | null>(null);
  const cacheRef = useRef<TrackBytesCache | null>(null);
  const loadedTrackId = useRef<number | null>(null);

  const [started, setStarted] = useState(false);
  const [trackMeta, setTrackMeta] = useState<TrackSummary | null>(null);
  const [lyricsLines, setLyricsLines] = useState<LrcLine[]>([]);
  const [lyricsOffsetMs, setLyricsOffsetMs] = useState(0);
  const [view, setView] = useState<LyricsView>(EMPTY_VIEW);

  useEffect(() => {
    document.body.classList.add("screen-mode");
    return () => document.body.classList.remove("screen-mode");
  }, []);

  const start = () => {
    if (started) {
      return;
    }
    const ctx = new AudioContext();
    engineRef.current = new PlayerEngine(ctx);
    cacheRef.current = new TrackBytesCache((url) => fetch(url).then((r) => r.arrayBuffer()));
    setStarted(true);
  };

  // Piste à charger : préchargement, décodage, paroles.
  useEffect(() => {
    const trackId = state?.track_id ?? null;
    if (!started || !trackId || !engineRef.current || !cacheRef.current) {
      return;
    }
    if (loadedTrackId.current === trackId) {
      return;
    }
    loadedTrackId.current = trackId;

    let cancelled = false;
    (async () => {
      const [summary, lyrics, bytes] = await Promise.all([
        api.getTrack(trackId),
        api.getLyrics(trackId).catch(() => ({ lines: [], offset_ms: 0 })),
        cacheRef.current!.ensure(trackId),
      ]);
      if (cancelled) {
        return;
      }
      await engineRef.current!.decode(bytes);
      setTrackMeta(summary);
      setLyricsLines(lyrics.lines);
      setLyricsOffsetMs(lyrics.offset_ms);
    })();

    return () => {
      cancelled = true;
    };
  }, [started, state?.track_id]);

  // File vide : remet l'écran à zéro.
  useEffect(() => {
    if (!state?.track_id) {
      loadedTrackId.current = null;
      setTrackMeta(null);
      setLyricsLines([]);
      setView(EMPTY_VIEW);
    }
  }, [state?.track_id]);

  // Charge l'étage de tonalité (bêta) seulement si l'administration l'active.
  useEffect(() => {
    const engine = engineRef.current;
    if (!engine || !state?.audio_effects_enabled) {
      return;
    }
    engine.enableEffects(TONE_PROCESSOR_URL).catch((error: unknown) => {
      console.error("Étage de tonalité indisponible, lecture sans effet", error);
    });
  }, [started, state?.audio_effects_enabled]);

  // Lecture, pause, volume de la voix, tonalité et vitesse suivent l'état partagé.
  useEffect(() => {
    const engine = engineRef.current;
    if (!engine || !state || !trackMeta) {
      return;
    }
    engine.setVocalVolume(state.vocal_volume);
    engine.setSpeed(state.speed);
    engine.setSemitones(state.semitones);
    if (state.playing && !engine.isPlaying) {
      engine.play();
    } else if (!state.playing && engine.isPlaying) {
      void engine.pause();
    }
  }, [state?.playing, state?.vocal_volume, state?.speed, state?.semitones, trackMeta]);

  // Reprise depuis le début, chargement d'un nouveau titre : seuls ces deux
  // cas font bouger `position_seconds` côté serveur (les signes de vie que
  // l'écran envoie lui-même ne lui reviennent jamais, cf. PlaybackHub), donc
  // tout écart réel signale une position à rejoindre, jamais un simple écho.
  useEffect(() => {
    const engine = engineRef.current;
    const target = state?.position_seconds;
    if (!engine || !trackMeta || target === undefined || state?.track_id !== loadedTrackId.current) {
      return;
    }
    if (Math.abs(engine.position() - target) > 0.5) {
      engine.seek(target);
    }
  }, [state?.position_seconds, state?.track_id, trackMeta]);

  // Signale la position à la télécommande (titre en cours, temps restant).
  // Peu fréquent par rapport à la boucle de paroles : ce n'est qu'un
  // indicateur, pas la source de vérité de la lecture elle-même.
  useEffect(() => {
    if (!started || !state?.playing) {
      return;
    }
    const interval = setInterval(() => {
      const engine = engineRef.current;
      if (engine) {
        send({ type: "progress", position_seconds: engine.position() });
      }
    }, PROGRESS_REPORT_MS);
    return () => clearInterval(interval);
    // `send` lit une référence mutable (le socket courant) à chaque appel :
    // volontairement absent des dépendances, sa recréation à chaque rendu ne
    // doit pas réarmer l'intervalle.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [started, state?.playing]);

  // Boucle d'affichage des paroles : jamais sur performance.now(), toujours
  // sur l'horloge du contexte audio (seule source de vérité de la position).
  useEffect(() => {
    if (!started || !trackMeta) {
      return;
    }
    let frame: number;
    const tick = () => {
      const engine = engineRef.current;
      if (engine) {
        const position = audiblePosition(engine.position(), 0, lyricsOffsetMs / 1000);
        setView(selectLyrics(lyricsLines, position, trackMeta.duration_seconds));
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [started, trackMeta, lyricsLines, lyricsOffsetMs]);

  if (!started) {
    return (
      <div className="screen">
        <AnimatedBackground />
        <button type="button" className="screen-start" onClick={start}>
          Activer le son de cet écran
        </button>
      </div>
    );
  }

  return (
    <div className="screen">
      <AnimatedBackground />
      {!connected && <div className="screen-banner">Connexion perdue</div>}
      {!trackMeta ? (
        <p className="screen-empty">Plus de chansons en attente</p>
      ) : (
        <div className="lyrics">
          <p className="lyric lyric--previous">{view.previous}</p>
          <p
            className="lyric lyric--current"
            style={{ "--fill": view.fill } as CSSProperties}
          >
            <span className="lyric__base">{view.current}</span>
            <span className="lyric__fill" aria-hidden="true">
              {view.current}
            </span>
          </p>
          <p className="lyric lyric--next">{view.next}</p>
        </div>
      )}
    </div>
  );
}

function AnimatedBackground() {
  return (
    <div className="screen-stage" aria-hidden="true">
      <div className="screen-stage__blob screen-stage__blob--1" />
      <div className="screen-stage__blob screen-stage__blob--2" />
      <div className="screen-stage__blob screen-stage__blob--3" />
    </div>
  );
}
