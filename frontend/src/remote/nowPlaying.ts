import { QueueEntry, TrackSummary } from "../api";
import { PlaybackState } from "../player/usePlayback";

export interface NowPlaying {
  title: string;
  artist: string;
  // Absent quand la piste a été chargée hors de la file.
  singer: string | null;
}

/** Contenu de la carte « En cours » : la piste vient de l'état partagé, le
 * chanteur de l'entrée de file en cours, s'il s'agit bien de la même piste. */
export function nowPlaying(track: TrackSummary | null, current: QueueEntry | null): NowPlaying | null {
  if (!track) {
    return null;
  }
  const singer = current?.track_id === track.id ? current.singer_name : null;
  return { title: track.title, artist: track.artist, singer };
}

/** Emplacements de tonalité et de vitesse : affichés seulement quand le
 * réglage bêta `audio_effects_enabled` est actif (section 8, bloc H). */
export function effectsVisible(state: PlaybackState | null): boolean {
  return state?.audio_effects_enabled === true;
}

/** « Suivant » : utile s'il y a une chanson à terminer ou une à lancer. */
export function canAdvance(current: QueueEntry | null, queue: QueueEntry[]): boolean {
  return current !== null || queue.some((entry) => entry.status === "waiting");
}

/** « Attendre » : il faut une chanson en cours et une suivante à lancer. */
export function canWait(current: QueueEntry | null, queue: QueueEntry[]): boolean {
  return current !== null && queue.some((entry) => entry.status === "waiting");
}
