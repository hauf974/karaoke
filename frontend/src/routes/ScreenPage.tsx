import { CSSProperties, Fragment, Suspense, lazy, useEffect, useRef, useState } from "react";
import { AnnouncementPublic, DisplaySettings, NextUp, TrackSummary, api } from "../api";
import { buildJoinUrl } from "../client/joinUrl";
import { LoginGate } from "../components/LoginGate";
import {
  CURRENT_LINE_COMFORTABLE_CHARS,
  SIDE_LINE_COMFORTABLE_CHARS,
  lyricScale,
} from "../lyrics/scale";
import { EMPTY_VIEW, LrcLine, LyricsView, sameView, selectLyrics } from "../lyrics/select";
import { splitSung } from "../lyrics/sung";
import { isTrackFinished, shouldRequestAdvance } from "../player/endOfTrack";
import { PlayerEngine } from "../player/engine";
import { TrackBytesCache } from "../player/preload";
import { audiblePosition } from "../player/timebase";
import { usePlayback } from "../player/usePlayback";
import { selectBannerText } from "../screen/banner";

// Rafraîchit la prédiction de la piste suivante (préchargement, bloc E) et
// les annonces (bandeau, bloc F) à ce rythme : assez souvent pour qu'un ajout
// de dernière minute à la file soit pris en compte avant la fin du titre en
// cours, assez rare pour ne pas peser sur le PC du kiosque.
const NEXT_UP_REFRESH_MS = 15000;
const DISPLAY_SETTINGS_REFRESH_MS = 60000;
const WAITING_COUNTDOWN_TICK_MS = 250;

// Reflète les valeurs par défaut de l'administration (admin_settings.py) :
// sert tant que le premier chargement n'a pas répondu.
const DEFAULT_DISPLAY_SETTINGS: DisplaySettings = {
  inter_song_wait_seconds: 5,
  banner_enabled: true,
  announcement_display_seconds: 10,
  announcement_pause_seconds: 20,
  next_singer_lead_seconds: 30,
  waiting_screen_enabled: true,
  autonomous_mode: false,
  session_code: null,
};

const TONE_PROCESSOR_URL = "/assets/soundtouch-processor.js?v=2.1.1";

// Chargé à la demande : seul l'écran en a besoin, jamais /admin ni /remote,
// et ça garde `qrcode.react` hors de leur bundle.
const LazyQrCode = lazy(async () => {
  const { QRCodeSVG } = await import("qrcode.react");
  return { default: QRCodeSVG };
});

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
  // Vrai entre le moment où une piste neuve est décodée après une chanson qui
  // jouait déjà et le moment où elle démarre réellement (écran d'attente,
  // bloc F). Pendant cette fenêtre, la détection de fin de piste et l'effet
  // de reprise doivent se taire : la position du moteur appartient encore à
  // l'ancienne piste, et le comparer à la durée de la nouvelle déclencherait
  // un enchaînement ou une correction de position prématurés.
  const awaitingStartRef = useRef(false);

  const [started, setStarted] = useState(false);
  const [trackMeta, setTrackMeta] = useState<TrackSummary | null>(null);
  const [lyricsLines, setLyricsLines] = useState<LrcLine[]>([]);
  const [lyricsOffsetMs, setLyricsOffsetMs] = useState(0);
  const [view, setView] = useState<LyricsView>(EMPTY_VIEW);
  const [pendingStart, setPendingStart] = useState<{ trackId: number } | null>(null);
  const [waitingUntilMs, setWaitingUntilMs] = useState<number | null>(null);
  const [waitingRemaining, setWaitingRemaining] = useState(0);
  const [displaySettings, setDisplaySettings] = useState<DisplaySettings>(
    DEFAULT_DISPLAY_SETTINGS,
  );
  const [announcements, setAnnouncements] = useState<AnnouncementPublic[]>([]);
  const [bannerText, setBannerText] = useState<string | null>(null);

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
    // Une chanson jouait déjà sur ce moteur : c'est un enchaînement entre
    // deux titres, pas le premier chargement de la connexion. Démarrer la
    // piste neuve devient alors une décision explicite (bloc F, écran
    // d'attente), prise par l'effet dédié plus bas plutôt qu'ici.
    const isTransition = engineRef.current.isPlaying;
    awaitingStartRef.current = isTransition;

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
      if (isTransition) {
        setPendingStart({ trackId });
      }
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
      awaitingStartRef.current = false;
      setTrackMeta(null);
      setLyricsLines([]);
      setView(EMPTY_VIEW);
      setPendingStart(null);
      setWaitingUntilMs(null);
    }
  }, [state?.track_id]);

  // Démarrage différé d'un enchaînement (bloc F) : écran d'attente avec
  // décompte si l'administration l'a activé, sinon démarrage immédiat
  // (comportement du bloc E). C'est le seul endroit qui appelle `seek(0)`
  // pour faire basculer le moteur sur la piste neuve après une transition.
  useEffect(() => {
    if (!pendingStart || pendingStart.trackId !== state?.track_id) {
      return;
    }
    const engine = engineRef.current;
    if (!engine) {
      return;
    }
    const waitMs = displaySettings.waiting_screen_enabled
      ? displaySettings.inter_song_wait_seconds * 1000
      : 0;
    setWaitingUntilMs(waitMs > 0 ? Date.now() + waitMs : null);
    const timer = window.setTimeout(() => {
      engine.seek(0);
      awaitingStartRef.current = false;
      setPendingStart(null);
      setWaitingUntilMs(null);
    }, waitMs);
    return () => window.clearTimeout(timer);
  }, [
    pendingStart,
    state?.track_id,
    displaySettings.waiting_screen_enabled,
    displaySettings.inter_song_wait_seconds,
  ]);

  // Décompte affiché par l'écran d'attente.
  useEffect(() => {
    if (waitingUntilMs === null) {
      return;
    }
    const tick = () => {
      setWaitingRemaining(Math.max(0, Math.ceil((waitingUntilMs - Date.now()) / 1000)));
    };
    tick();
    const interval = window.setInterval(tick, WAITING_COUNTDOWN_TICK_MS);
    return () => window.clearInterval(interval);
  }, [waitingUntilMs]);

  // Réglages d'affichage et annonces actives (bloc F) : rechargés à
  // intervalle pour qu'un changement dans l'administration se voie sans
  // recharger la page.
  useEffect(() => {
    let cancelled = false;
    const refresh = async () => {
      try {
        const [settings, active] = await Promise.all([
          api.getDisplaySettings(),
          api.getActiveAnnouncements(),
        ]);
        if (!cancelled) {
          setDisplaySettings(settings);
          setAnnouncements(active);
        }
      } catch (error) {
        console.error("Réglages d'affichage ou annonces indisponibles", error);
      }
    };
    void refresh();
    const interval = window.setInterval(refresh, DISPLAY_SETTINGS_REFRESH_MS);
    return () => {
      cancelled = true;
      window.clearInterval(interval);
    };
  }, []);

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
    if (
      !engine ||
      !trackMeta ||
      target === undefined ||
      state?.track_id !== loadedTrackId.current ||
      awaitingStartRef.current
    ) {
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
        // Pas de nouveau rendu tant que rien ne change à l'écran (pause, passage instrumental).
        const nextView = selectLyrics(lyricsLines, position, trackMeta.duration_seconds);
        setView((shown) => (sameView(shown, nextView) ? shown : nextView));

        // Pendant la fenêtre qui précède un enchaînement différé (écran
        // d'attente, bloc F), la position du moteur appartient encore à
        // l'ancienne piste : la comparer à la durée de la nouvelle
        // déclencherait un enchaînement prématuré.
        if (!awaitingStartRef.current) {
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

          const remaining = trackMeta.duration_seconds - position;
          setBannerText(
            selectBannerText({
              announcements,
              nextUp: nextUpRef.current,
              remainingSeconds: remaining,
              elapsedMs: position * 1000,
              settings: displaySettings,
            }),
          );
        }
      }
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [started, trackMeta, lyricsLines, lyricsOffsetMs, announcements, displaySettings]);

  const [sung, rest] = splitSung(view.current, view.fill);
  const showQrCode = displaySettings.autonomous_mode && displaySettings.session_code !== null;

  if (!started) {
    return (
      <div className="screen">
        <AnimatedBackground />
        {showQrCode && <ScreenQrCode sessionCode={displaySettings.session_code as string} />}
        <button type="button" className="screen-start" onClick={start}>
          Activer le son de cet écran
        </button>
      </div>
    );
  }

  return (
    <div className="screen">
      <AnimatedBackground />
      {showQrCode && <ScreenQrCode sessionCode={displaySettings.session_code as string} />}
      {!connected && <div className="screen-banner">Connexion perdue</div>}
      {waitingUntilMs !== null ? (
        <WaitingScreen nextUp={nextUpRef.current} remainingSeconds={waitingRemaining} />
      ) : (
        <>
          {bannerText && <AnnouncementBanner text={bannerText} />}
          {!trackMeta ? (
            <p className="screen-empty">Plus de chansons en attente</p>
          ) : (
            <div className="lyrics">
              <p className="lyric lyric--previous" style={sideLineStyle(view.previous)}>
                {displayedText(view.previous)}
              </p>
              {/* Clé sur le rang de la ligne : chaque nouvelle ligne rejoue
                  l'apparition en fondu (comme dans la fenêtre Lecture). */}
              <p
                key={view.index}
                className={`lyric lyric--current${view.current === "" ? " lyric--silent" : ""}`}
                style={
                  {
                    "--scale": lyricScale(view.current, CURRENT_LINE_COMFORTABLE_CHARS),
                  } as CSSProperties
                }
              >
                {view.current === "" ? (
                  SILENCE_MARK
                ) : view.words ? (
                  view.words.map((word, position) => (
                    <Fragment key={position}>
                      {position > 0 ? " " : null}
                      <span className={word.sung ? "lyric__sung" : undefined}>{word.text}</span>
                    </Fragment>
                  ))
                ) : (
                  <>
                    <span className="lyric__sung">{sung}</span>
                    {rest}
                  </>
                )}
              </p>
              <p className="lyric lyric--next" style={sideLineStyle(view.next)}>
                {displayedText(view.next)}
              </p>
              {view.countdown > 0 && (
                <p className="lyrics-countdown" aria-hidden="true">
                  {"● ".repeat(view.countdown).trim()}
                </p>
              )}
            </div>
          )}
        </>
      )}
    </div>
  );
}

// Ligne de silence (passage instrumental) : une ligne vide dans le .lrc.
const SILENCE_MARK = "♪ ♪ ♪";

function displayedText(text: string | null): string | null {
  return text === "" ? SILENCE_MARK : text;
}

function sideLineStyle(text: string | null): CSSProperties {
  return { "--scale": lyricScale(text, SIDE_LINE_COMFORTABLE_CHARS) } as CSSProperties;
}

function AnnouncementBanner({ text }: { text: string }) {
  return (
    <div className="screen-top-banner" aria-live="off">
      {/* Clé sur le texte : redémarre le défilement à chaque nouvelle annonce
          plutôt que de sauter au milieu de l'animation en cours. */}
      <p className="screen-top-banner__text" key={text}>
        {text}
      </p>
    </div>
  );
}

function WaitingScreen({
  nextUp,
  remainingSeconds,
}: {
  nextUp: NextUp | null;
  remainingSeconds: number;
}) {
  return (
    <div className="screen-waiting">
      {nextUp && (
        <p className="screen-waiting__next">
          À suivre : {nextUp.singer_name} avec {nextUp.title}
        </p>
      )}
      <p className="screen-waiting__countdown">{remainingSeconds}</p>
    </div>
  );
}

function ScreenQrCode({ sessionCode }: { sessionCode: string }) {
  const url = buildJoinUrl(window.location.origin, sessionCode);
  return (
    <div className="screen-qr" aria-label="QR code pour ajouter une chanson">
      <Suspense fallback={null}>
        <LazyQrCode value={url} size={140} marginSize={2} />
      </Suspense>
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
