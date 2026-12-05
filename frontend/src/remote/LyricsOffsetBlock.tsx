import { useEffect, useState } from "react";
import { TrackSummary, api } from "../api";
import { OptionBlock } from "./OptionBlock";
import { useAction } from "./useAction";

const OFFSET_STEP_MS = 100;

/** Décalage des paroles de la chanson en cours (jalon 3) : les paroles de
 * LRCLIB suivent l'édition commerciale, pas toujours la vidéo importée. */
export function LyricsOffsetBlock({ track }: { track: TrackSummary }) {
  const [offsetMs, setOffsetMs] = useState<number | null>(null);
  const { busy, error, run } = useAction();

  useEffect(() => {
    api
      .getLyrics(track.id)
      .then((lyrics) => setOffsetMs(lyrics.offset_ms))
      .catch(() => setOffsetMs(null));
  }, [track.id]);

  if (!track.has_lyrics || offsetMs === null) {
    return null;
  }

  const shift = (deltaMs: number) =>
    run(async () => {
      const next = offsetMs + deltaMs;
      await api.setLyricsOffset(track.id, next);
      setOffsetMs(next);
    });

  return (
    <OptionBlock title="Décalage des paroles">
      <p className="hint">
        {track.title} : {offsetMs} ms
      </p>
      <div className="option-row">
        <button type="button" className="secondary-button" disabled={busy} onClick={() => shift(-OFFSET_STEP_MS)}>
          -{OFFSET_STEP_MS} ms
        </button>
        <button type="button" className="secondary-button" disabled={busy} onClick={() => shift(OFFSET_STEP_MS)}>
          +{OFFSET_STEP_MS} ms
        </button>
      </div>
      {error && <p className="error">{error}</p>}
    </OptionBlock>
  );
}
