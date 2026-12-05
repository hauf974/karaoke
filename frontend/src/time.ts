// Heure de fin de soirée : l'animateur règle une heure (`<input type="time">`),
// la date est déduite ici.

const HOUR_MS = 3_600_000;
const DAY_MS = 24 * HOUR_MS;
// Fenêtre de l'occurrence retenue, autour de maintenant : une heure passée
// depuis moins de 6 heures reste celle d'aujourd'hui (fin de soirée déjà
// dépassée), au-delà c'est celle de demain (la soirée finit après minuit).
const PAST_WINDOW_MS = 6 * HOUR_MS;

const pad = (value: number) => value.toString().padStart(2, "0");

/** ISO UTC de l'API vers la valeur « HH:MM » locale d'un champ d'heure. */
export function toClockValue(iso: string | null): string {
  if (!iso) {
    return "";
  }
  const date = new Date(iso);
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** Valeur « HH:MM » (00 à 23, 00 à 59) vers l'ISO UTC de son occurrence la
 * plus proche, entre 6 heures avant et 18 heures après `now`. Champ vide ou
 * invalide : pas d'heure de fin. */
export function fromClockValue(value: string, now: Date): string | null {
  const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(value);
  if (!match) {
    return null;
  }
  const end = new Date(now);
  end.setHours(Number(match[1]), Number(match[2]), 0, 0);
  const offset = end.getTime() - now.getTime();
  if (offset < -PAST_WINDOW_MS) {
    end.setDate(end.getDate() + 1);
  } else if (offset >= DAY_MS - PAST_WINDOW_MS) {
    end.setDate(end.getDate() - 1);
  }
  return end.toISOString();
}

/** Vrai si `iso` tombe le lendemain de `now` (mention « demain » à côté du champ). */
export function isTomorrow(iso: string, now: Date): boolean {
  const tomorrow = new Date(now);
  tomorrow.setDate(tomorrow.getDate() + 1);
  return new Date(iso).toDateString() === tomorrow.toDateString();
}

/** Heure affichée en français, sur 24 heures : « 23:30 ». */
export function formatClock(iso: string): string {
  return new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}
