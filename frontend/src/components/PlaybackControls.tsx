import { useEffect, useState } from "react";
import { TrackSummary, api } from "../api";
import { SPEED_MAX, SPEED_MIN, SPEED_STEP, clampSemitones, quantizeSpeed } from "../player/pitch";
import { PlaybackCommand, PlaybackState } from "../player/usePlayback";

interface Props {
  state: PlaybackState | null;
  send: (command: PlaybackCommand) => void;
  track: TrackSummary | null;
}

const OFFSET_STEP_MS = 100;

function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  const minutes = Math.floor(total / 60);
  const rest = total % 60;
  return `${minutes}:${rest.toString().padStart(2, "0")}`;
}

/** Réglages pensés pour le mobile : titre en cours, lecture et pause, reprise
 * depuis le début, volume de la voix, décalage des paroles. La tonalité et la
 * vitesse (bêta) n'apparaissent que si l'administration a activé le réglage
 * correspondant. */
export function PlaybackControls({ state, send, track }: Props) {
  const [offsetMs, setOffsetMs] = useState(0);
  const [offsetBusy, setOffsetBusy] = useState(false);

  useEffect(() => {
    if (!track) {
      setOffsetMs(0);
      return;
    }
    api
      .getLyrics(track.id)
      .then((lyrics) => setOffsetMs(lyrics.offset_ms))
      .catch(() => setOffsetMs(0));
  }, [track]);

  if (!state) {
    return <p className="hint">Connexion à l'écran…</p>;
  }

  const adjustLyricsOffset = async (deltaMs: number) => {
    if (!track) {
      return;
    }
    const next = offsetMs + deltaMs;
    setOffsetBusy(true);
    try {
      await api.setLyricsOffset(track.id, next);
      setOffsetMs(next);
    } finally {
      setOffsetBusy(false);
    }
  };

  const remaining = track ? formatDuration(track.duration_seconds - state.position_seconds) : null;

  return (
    <div className="playback-controls">
      {track ? (
        <p className="playback-controls__now-playing">
          <strong>{track.artist}</strong> — {track.title}
          {remaining && <span className="hint"> (reste {remaining})</span>}
        </p>
      ) : (
        <p className="hint">Aucun titre chargé.</p>
      )}

      <div className="row">
        <button type="button" disabled={!track} onClick={() => send({ type: state.playing ? "pause" : "play" })}>
          {state.playing ? "Pause" : "Lecture"}
        </button>
        <button type="button" disabled={!track} onClick={() => send({ type: "seek", position_seconds: 0 })}>
          Reprendre depuis le début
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
        <button type="button" disabled={offsetBusy || !track} onClick={() => adjustLyricsOffset(-OFFSET_STEP_MS)}>
          -{OFFSET_STEP_MS} ms
        </button>
        <button type="button" disabled={offsetBusy || !track} onClick={() => adjustLyricsOffset(OFFSET_STEP_MS)}>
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
