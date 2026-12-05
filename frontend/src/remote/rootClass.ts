/** Classe posée sur <html> tant que la télécommande est affichée : bloque le
 * défilement de la page sur cette seule route (styles.css), sans toucher à
 * /admin, /screen ni /join qui partagent la même feuille de style. */
export const REMOTE_ROOT_CLASS = "remote-locked";

/** Ajoute la classe et renvoie de quoi la retirer (nettoyage d'un effet). */
export function addRootClass(
  root: { classList: Pick<DOMTokenList, "add" | "remove"> },
  name: string,
): () => void {
  root.classList.add(name);
  return () => root.classList.remove(name);
}
