// Heure de fin de soirée : l'animateur règle une heure (`<input type="time">`),
// la date est déduite ici.

const pad = (value: number) => value.toString().padStart(2, "0");

/** ISO UTC de l'API vers la valeur « HH:MM » locale d'un champ d'heure. */
export function toClockValue(iso: string | null): string {
  if (!iso) {
    return "";
  }
  const date = new Date(iso);
  return `${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

/** Valeur « HH:MM » vers l'ISO UTC de la prochaine occurrence de cette heure :
 * aujourd'hui, ou demain si elle est déjà passée (la soirée finit souvent
 * après minuit). Champ vide : pas d'heure de fin. */
export function fromClockValue(value: string, now: Date): string | null {
  const match = /^(\d{2}):(\d{2})$/.exec(value);
  if (!match) {
    return null;
  }
  const end = new Date(now);
  end.setHours(Number(match[1]), Number(match[2]), 0, 0);
  if (end <= now) {
    end.setDate(end.getDate() + 1);
  }
  return end.toISOString();
}

/** Heure affichée en français, sur 24 heures : « 23:30 ». */
export function formatClock(iso: string): string {
  return new Date(iso).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
}
