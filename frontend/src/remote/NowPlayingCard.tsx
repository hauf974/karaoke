import { ReactNode } from "react";
import { QueueEntry, TrackSummary, api } from "../api";
import { SPEED_MAX, SPEED_MIN, SPEED_STEP, clampSemitones, quantizeSpeed } from "../player/pitch";
import { PlaybackCommand, PlaybackState } from "../player/usePlayback";
import { NextIcon, PauseIcon, PlayIcon, RestartIcon, WaitIcon } from "./icons";
import { canAdvance, canWait, effectsVisible, nowPlaying } from "./nowPlaying";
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
 * et le volume de la voix passent par la liaison temps réel ; Suivant et
 * Attendre par la file, avec l'entrée attendue pour ne jamais consommer une
 * chanson de plus si l'écran a déjà enchaîné. */
export function NowPlayingCard({ state, send, online, track, current, queue, onQueueChange }: Props) {
  const { busy, error, run } = useAction();
  const view = nowPlaying(track, current);
  const live = online && state !== null && view !== null;
  const playing = state?.playing === true;
  const volume = Math.round((state?.vocal_volume ?? 0) * 100);

  const queueAction = async (action: () => Promise<unknown>) => {
    await run(action);
    onQueueChange();
  };
  const advance = () =>
    queueAction(() => api.advanceQueue(current ? { expected_entry_id: current.id } : undefined));
  const wait = () => queueAction(() => api.waitCurrent(current!.id));

  return (
    <section className="now-playing" aria-label="En cours">
      {view ? (
        <div className="now-playing__info">
          <p className="now-playing__title">{view.title}</p>
          <p className="now-playing__artist">{view.artist}</p>
          {view.singer && <p className="now-playing__singer">{view.singer}</p>}
        </div>
      ) : (
        <p className="now-playing__empty">Aucune chanson en cours.</p>
      )}

      <label className="now-playing__slider">
        <span>Voix {volume} %</span>
        <input
          type="range"
          min={0}
          max={100}
          value={volume}
          disabled={!live}
          onChange={(event) => send({ type: "settings", vocal_volume: Number(event.target.value) / 100 })}
        />
      </label>

      {effectsVisible(state) && state && <EffectsSliders state={state} send={send} disabled={!live} />}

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

/** Tonalité et vitesse (bêta), reprises des réglages du jalon 3. */
function EffectsSliders({
  state,
  send,
  disabled,
}: {
  state: PlaybackState;
  send: (command: PlaybackCommand) => void;
  disabled: boolean;
}) {
  const sign = state.semitones > 0 ? "+" : "";
  return (
    <>
      <label className="now-playing__slider">
        <span>
          Tonalité {sign}
          {state.semitones}
        </span>
        <input
          type="range"
          min={-10}
          max={10}
          value={state.semitones}
          disabled={disabled}
          onChange={(event) => send({ type: "settings", semitones: clampSemitones(Number(event.target.value)) })}
        />
      </label>
      <label className="now-playing__slider">
        <span>Vitesse {Math.round(state.speed * 100)} %</span>
        <input
          type="range"
          min={SPEED_MIN * 100}
          max={SPEED_MAX * 100}
          step={SPEED_STEP * 100}
          value={Math.round(state.speed * 100)}
          disabled={disabled}
          onChange={(event) => send({ type: "settings", speed: quantizeSpeed(Number(event.target.value) / 100) })}
        />
      </label>
    </>
  );
}
