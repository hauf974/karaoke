import { ReactNode } from "react";
import { QueueEntry, TrackSummary, api } from "../api";
import { SPEED_MAX, SPEED_MIN, SPEED_STEP, clampSemitones, quantizeSpeed } from "../player/pitch";
import { PlaybackCommand, PlaybackState } from "../player/usePlayback";
import { NextIcon, PauseIcon, PlayIcon, RestartIcon, WaitIcon } from "./icons";
import { LiveSlider } from "./LiveSlider";
import { canAdvance, canWait, effectsVisible, formatRemaining, nowPlaying } from "./nowPlaying";
import { useAction } from "./useAction";

interface Props {
  state: PlaybackState | null;
  send: (command: PlaybackCommand) => void;
  // Faux pendant une coupure : les commandes temps réel seraient perdues.
  online: boolean;
  track: TrackSummary | null;
  current: QueueEntry | null;
  queue: QueueEntry[];
  onQueueChange: () => void;
}

/** Carte « En cours » de l'onglet Lecture (section 8). Début, Lecture/Pause
 * et les curseurs passent par la liaison temps réel ; Suivant et Attendre
 * par la file, avec l'état attendu (telle chanson en cours, ou aucune) pour
 * ne jamais consommer une chanson de plus si l'écran a déjà enchaîné. */
export function NowPlayingCard({ state, send, online, track, current, queue, onQueueChange }: Props) {
  const { busy, error, run } = useAction();
  const view = nowPlaying(track, current);
  const live = online && state !== null && view !== null;
  const playing = state?.playing === true;

  const queueAction = async (action: () => Promise<unknown>) => {
    await run(action);
    onQueueChange();
  };
  const advance = () =>
    queueAction(() =>
      api.advanceQueue(current ? { expected_entry_id: current.id } : { expect_idle: true }),
    );
  const wait = () => queueAction(() => api.waitCurrent(current!.id));

  return (
    <section className="now-playing" aria-label="En cours">
      {view && track ? (
        <div className="now-playing__info">
          <p className="now-playing__title">{view.title}</p>
          <p className="now-playing__artist">{view.artist}</p>
          <p className="now-playing__meta">
            {view.singer && <span className="now-playing__singer">{view.singer}</span>}
            <span className="now-playing__remaining">
              {formatRemaining(track.duration_seconds, state?.position_seconds ?? 0)}
            </span>
          </p>
        </div>
      ) : (
        <p className="now-playing__empty">Aucune chanson en cours.</p>
      )}

      <LiveSlider
        value={Math.round((state?.vocal_volume ?? 0) * 100)}
        min={0}
        max={100}
        disabled={!live}
        label={(value) => `Voix ${value} %`}
        onSend={(value) => send({ type: "settings", vocal_volume: value / 100 })}
      />
      {effectsVisible(state) && state && (
        <>
          <LiveSlider
            value={state.semitones}
            min={-10}
            max={10}
            disabled={!live}
            label={(value) => `Tonalité ${value > 0 ? "+" : ""}${value}`}
            onSend={(value) => send({ type: "settings", semitones: clampSemitones(value) })}
          />
          <LiveSlider
            value={Math.round(state.speed * 100)}
            min={SPEED_MIN * 100}
            max={SPEED_MAX * 100}
            step={SPEED_STEP * 100}
            disabled={!live}
            label={(value) => `Vitesse ${value} %`}
            onSend={(value) => send({ type: "settings", speed: quantizeSpeed(value / 100) })}
          />
        </>
      )}

      <div className="now-playing__buttons">
        <CardButton label="Début" disabled={!live} onClick={() => send({ type: "seek", position_seconds: 0 })}>
          <RestartIcon />
        </CardButton>
        <CardButton
          label={playing ? "Pause" : "Lecture"}
          disabled={!live}
          onClick={() => send({ type: playing ? "pause" : "play" })}
        >
          {playing ? <PauseIcon /> : <PlayIcon />}
        </CardButton>
        <CardButton label="Suivant" disabled={busy || !canAdvance(current, queue)} onClick={advance}>
          <NextIcon />
        </CardButton>
        <CardButton label="Attendre" disabled={busy || !canWait(current, queue)} onClick={wait}>
          <WaitIcon />
        </CardButton>
      </div>
      {error && <p className="error">{error}</p>}
    </section>
  );
}

function CardButton(props: { label: string; disabled: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" className="now-playing__button" disabled={props.disabled} onClick={props.onClick}>
      {props.children}
      <span>{props.label}</span>
    </button>
  );
}
