import { CSSProperties, useEffect, useRef, useState } from "react";
import { NextUp, TrackSummary, api } from "../api";
import { LoginGate } from "../components/LoginGate";
import { LrcLine, LyricsView, selectLyrics } from "../lyrics/select";
import { isTrackFinished, shouldRequestAdvance } from "../player/endOfTrack";
import { PlayerEngine } from "../player/engine";
import { TrackBytesCache } from "../player/preload";
import { audiblePosition } from "../player/timebase";
import { usePlayback } from "../player/usePlayback";

// Rafraîchit la prédiction de la piste suivante (préchargement, bloc E) et
// les annonces (bandeau, bloc F) à ce rythme : assez souvent pour qu'un ajout
// de dernière minute à la file soit pris en compte avant la fin du titre en
// cours, assez rare pour ne pas peser sur le PC du kiosque.
const NEXT_UP_REFRESH_MS = 15000;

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
  // Entrée de file que l'écran croit actuellement en cours, pour protéger
  // `advance` du double déclenchement (bloc E). `null` quand l'écran vient de
  // se (re)connecter et n'a pas vu la prédiction qui a mené à cette piste :
  // dans ce cas il laisse le serveur décider sans garde.
  const currentEntryIdRef = useRef<number | null>(null);
  const nextUpRef = useRef<NextUp | null>(null);
  const advanceInFlightRef = useRef(false);
  const lastAdvanceAtRef = useRef<number | null>(null);
  const playingRef = useRef(false);

  const [started, setStarted] = useState(false);
  const [trackMeta, setTrackMeta] = useState<TrackSummary | null>(null);
  const [lyricsLines, setLyricsLines] = useState<LrcLine[]>([]);
  const [lyricsOffsetMs, setLyricsOffsetMs] = useState(0);
  const [view, setView] = useState<LyricsView>(EMPTY_VIEW);

  useEffect(() => {
    playingRef.current = state?.playing ?? false;
  }, [state?.playing]);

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
    // Si la prédiction précédente (préchargement, bloc E) correspond à cette
    // piste, elle est bien l'entrée promue par l'enchaînement : on la retient
    // pour garder `advance` ultérieur. Sinon (reconnexion, chargement hors
    // enchaînement) on laisse le serveur décider, sans garde.
    currentEntryIdRef.current =
      nextUpRef.current?.track_id === trackId ? nextUpRef.current.queue_entry_id : null;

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
      // Repart toujours de 0 sur la piste neuve : sans ce correctif, un
      // enchaînement peut hériter de la position de l'ancienne piste si la
      // commande `play` du serveur arrive avant que l'effet de reprise
      // (plus bas) n'ait eu l'occasion de corriger l'écart.
      engineRef.current!.seek(0);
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
      currentEntryIdRef.current = null;
      setTrackMeta(null);
      setLyricsLines([]);
      setView(EMPTY_VIEW);
    }
  }, [state?.track_id]);

  // Préchargement du titre suivant (bloc E) : connu à l'avance, un
  // changement de titre ne dépend plus du réseau au pire moment. Rafraîchi au
  // changement de piste et à intervalle régulier, pour suivre les ajouts de
  // dernière minute à la file.
  useEffect(() => {
    if (!started || !cacheRef.current) {
      return;
    }
    let cancelled = false;
    const refresh = async () => {
      try {
        const next = await api.getNextUp();
        if (cancelled) {
          return;
        }
        nextUpRef.current = next;
        const keep = [state?.track_id ?? null, next?.track_id ?? null].filter(
          (id): id is number => id !== null,
        );
        cacheRef.current?.evictExcept(keep);
        if (next) {
          void cacheRef.current?.ensure(next.track_id);
        }
      } catch (error) {
        console.error("Préchargement du titre suivant impossible", error);
      }
    };
    void refresh();
    const interval = setInterval(refresh, NEXT_UP_REFRESH_MS);
    return () => {
      cancelled = true;
      clearInterval(interval);
    };
  }, [started, state?.track_id]);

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

        const finished = isTrackFinished(engine.position(), engine.duration);
        if (
          shouldRequestAdvance({
            finished,
            playing: playingRef.current,
            inFlight: advanceInFlightRef.current,
            lastAttemptAt: lastAdvanceAtRef.current,
            now: Date.now(),
          })
        ) {
          advanceInFlightRef.current = true;
          lastAdvanceAtRef.current = Date.now();
          api
            .advanceQueue({
              respect_stop_flag: true,
              expected_entry_id: currentEntryIdRef.current,
            })
            .catch((error: unknown) => {
              // Un 409 signifie qu'une autre source a déjà fait avancer la
              // file (bouton manuel, double appel) : issue normale. Dans
              // tous les cas, la lecture en cours ne dépend jamais de la
              // réussite de cet appel (micro-coupure réseau, section 12).
              console.error("Enchaînement automatique impossible", error);
            })
            .finally(() => {
              advanceInFlightRef.current = false;
            });
        }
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
