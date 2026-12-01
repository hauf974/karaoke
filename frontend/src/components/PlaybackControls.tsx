import { useEffect, useState } from "react";
import { api } from "../api";
import { SPEED_MAX, SPEED_MIN, SPEED_STEP, clampSemitones, quantizeSpeed } from "../player/pitch";
import { PlaybackCommand, PlaybackState } from "../player/usePlayback";

interface Props {
  state: PlaybackState | null;
  send: (command: PlaybackCommand) => void;
  trackId: number | null;
}

const OFFSET_STEP_MS = 100;

/** Réglages pensés pour le mobile : lecture et pause, volume de la voix,
 * décalage des paroles. La tonalité et la vitesse (bêta) n'apparaissent que
 * si l'administration a activé le réglage correspondant. */
export function PlaybackControls({ state, send, trackId }: Props) {
  const [offsetMs, setOffsetMs] = useState(0);
  const [offsetBusy, setOffsetBusy] = useState(false);

  useEffect(() => {
    if (!trackId) {
      setOffsetMs(0);
      return;
    }
    api
      .getLyrics(trackId)
      .then((lyrics) => setOffsetMs(lyrics.offset_ms))
      .catch(() => setOffsetMs(0));
  }, [trackId]);

  if (!state) {
    return <p className="hint">Connexion à l'écran…</p>;
  }

  const adjustLyricsOffset = async (deltaMs: number) => {
    if (!trackId) {
      return;
    }
    const next = offsetMs + deltaMs;
    setOffsetBusy(true);
    try {
      await api.setLyricsOffset(trackId, next);
      setOffsetMs(next);
    } finally {
      setOffsetBusy(false);
    }
  };

  return (
    <div className="playback-controls">
      <div className="row">
        <button type="button" onClick={() => send({ type: state.playing ? "pause" : "play" })}>
          {state.playing ? "Pause" : "Lecture"}
        </button>
      </div>

      <label>
        Volume de la voix ({Math.round(state.vocal_volume * 100)} %)
        <input
          type="range"
          min={0}
          max={100}
          value={Math.round(state.vocal_volume * 100)}
          onChange={(event) =>
            send({ type: "settings", vocal_volume: Number(event.target.value) / 100 })
          }
        />
      </label>

      <div className="row">
        <span>Décalage des paroles : {offsetMs} ms</span>
        <button type="button" disabled={offsetBusy || !trackId} onClick={() => adjustLyricsOffset(-OFFSET_STEP_MS)}>
          -{OFFSET_STEP_MS} ms
        </button>
        <button type="button" disabled={offsetBusy || !trackId} onClick={() => adjustLyricsOffset(OFFSET_STEP_MS)}>
          +{OFFSET_STEP_MS} ms
        </button>
      </div>

      {state.audio_effects_enabled && (
        <div className="playback-controls__beta">
          <p className="hint">
            Bêta : la tonalité et la vitesse reposent sur un traitement du signal dans le
            navigateur.
          </p>
          <label>
            Tonalité ({state.semitones > 0 ? "+" : ""}
            {state.semitones} demi-ton{Math.abs(state.semitones) > 1 ? "s" : ""})
            <input
              type="range"
              min={-10}
              max={10}
              value={state.semitones}
              onChange={(event) =>
                send({ type: "settings", semitones: clampSemitones(Number(event.target.value)) })
              }
            />
          </label>
          <label>
            Vitesse ({Math.round(state.speed * 100)} %)
            <input
              type="range"
              min={SPEED_MIN * 100}
              max={SPEED_MAX * 100}
              step={SPEED_STEP * 100}
              value={Math.round(state.speed * 100)}
              onChange={(event) =>
                send({ type: "settings", speed: quantizeSpeed(Number(event.target.value) / 100) })
              }
            />
          </label>
        </div>
      )}
    </div>
  );
}
