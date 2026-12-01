/** Conversion entre l'ISO UTC renvoyé par l'API et la valeur locale attendue

 * par un `<input type="datetime-local">` (sans fuseau, à la minute près). */
export function toDatetimeLocalValue(iso: string | null): string {
  if (!iso) {
    return "";
  }
  const date = new Date(iso);
  const pad = (value: number) => value.toString().padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`;
}

export function fromDatetimeLocalValue(value: string): string | null {
  if (!value) {
    return null;
  }
  return new Date(value).toISOString();
}
