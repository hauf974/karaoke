import { useEffect, useRef, useState } from "react";
import { IDLE_GESTURE, GestureStep, displayedValue, gestureInput, gestureRelease } from "./sliderGesture";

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

/** Curseur de la carte « En cours », piloté par `sliderGesture.ts`. Le
 * relâchement est l'événement natif `change` (doigt, souris ou clavier),
 * que React ne distingue pas de `input`. */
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

  useEffect(() => {
    const input = inputRef.current!;
    const release = () => apply(gestureRelease(gestureRef.current));
    input.addEventListener("change", release);
    return () => input.removeEventListener("change", release);
  }, []);

  const shown = displayedValue(gesture, value);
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
