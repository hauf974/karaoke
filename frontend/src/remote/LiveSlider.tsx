import { useEffect, useRef, useState } from "react";
import {
  GestureStep,
  IDLE_GESTURE,
  SLIDER_SETTLE_MS,
  displayedValue,
  gestureInput,
  gestureRelease,
  gestureSettled,
} from "./sliderGesture";

interface Props {
  // Valeur partagée, dans l'unité du curseur.
  value: number;
  min: number;
  max: number;
  step?: number;
  disabled: boolean;
  label: (value: number) => string;
  onSend: (value: number) => void;
}

// Événements qui peuvent annoncer la fin d'un geste ; selon l'appareil, le
// navigateur et la façon de lâcher, `change` n'arrive pas toujours.
const RELEASE_EVENTS = ["change", "pointerup", "pointercancel", "blur", "keyup"];

/** Curseur de la carte « En cours », piloté par `sliderGesture.ts`. */
export function LiveSlider({ value, min, max, step = 1, disabled, label, onSend }: Props) {
  const [gesture, setGesture] = useState(IDLE_GESTURE);
  const gestureRef = useRef(gesture);
  const onSendRef = useRef(onSend);
  const inputRef = useRef<HTMLInputElement>(null);
  onSendRef.current = onSend;

  const apply = ({ state, send }: GestureStep) => {
    gestureRef.current = state;
    setGesture(state);
    if (send !== null) {
      onSendRef.current(send);
    }
  };
  const release = () => apply(gestureRelease(gestureRef.current, Date.now()));

  useEffect(() => {
    const input = inputRef.current!;
    RELEASE_EVENTS.forEach((type) => input.addEventListener(type, release));
    return () => RELEASE_EVENTS.forEach((type) => input.removeEventListener(type, release));
    // `release` ne lit que des références : une seule inscription suffit.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Curseur désactivé en plein geste (coupure, fin de chanson) : geste terminé.
  useEffect(() => {
    if (disabled) {
      release();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [disabled]);

  // Après le relâchement : retour à la valeur partagée dès qu'elle a rejoint
  // la valeur locale, ou au bout du délai.
  useEffect(() => {
    if (gesture.phase !== "settling") {
      return;
    }
    const finish = () => apply({ state: IDLE_GESTURE, send: null });
    if (gestureSettled(gesture, value, Date.now())) {
      finish();
      return;
    }
    const timer = setTimeout(finish, SLIDER_SETTLE_MS - (Date.now() - (gesture.releasedAt ?? 0)));
    return () => clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [gesture, value]);

  const shown = displayedValue(gesture, value, Date.now());
  return (
    <label className="now-playing__slider">
      <span>{label(shown)}</span>
      <input
        ref={inputRef}
        type="range"
        min={min}
        max={max}
        step={step}
        value={shown}
        disabled={disabled}
        onChange={(event) => apply(gestureInput(gestureRef.current, Number(event.target.value), Date.now()))}
      />
    </label>
  );
}
