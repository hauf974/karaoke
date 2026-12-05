import { TrackSummary } from "../api";

/** Une chanson sur deux lignes, titre puis artiste, rien d'autre (section 8). */
export function TrackRow({
  track,
  onSelect,
}: {
  track: TrackSummary;
  onSelect: (track: TrackSummary) => void;
}) {
  return (
    <li>
      <button type="button" className="track-row" onClick={() => onSelect(track)}>
        <span className="track-row__title">{track.title}</span>
        <span className="track-row__artist">{track.artist}</span>
      </button>
    </li>
  );
}
