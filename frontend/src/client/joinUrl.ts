/** Adresse encodée dans le QR code affiché à l'écran (section 4) : le code de

 * session y est intégré directement, pour empêcher les inscriptions à
 * distance sans avoir scanné l'écran. */
export function buildJoinUrl(origin: string, sessionCode: string): string {
  const url = new URL("/join", origin);
  url.searchParams.set("code", sessionCode);
  return url.toString();
}

/** Lit le code de session depuis l'adresse ouverte par le client, ou `null` si

 * la page a été ouverte sans lien (favori, adresse tapée à la main). */
export function readJoinCode(search: string): string | null {
  const params = new URLSearchParams(search);
  const code = params.get("code");
  return code && code.trim() ? code.trim() : null;
}
