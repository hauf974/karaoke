import { APIRequestContext, expect, request } from "@playwright/test";

// Pilotage de l'application par son API publique, comme le ferait un
// animateur : aucune route réservée aux tests. Mots de passe fictifs, déclarés
// dans compose.e2e.yml.
const PASSWORDS = {
  admin: process.env.E2E_ADMIN_PASSWORD ?? "",
  remote: process.env.E2E_REMOTE_PASSWORD ?? "",
};

/** Contexte HTTP connecté à un espace. Un contexte par espace : la session
 * ne porte qu'un rôle, se connecter à l'autre la remplacerait. */
export async function loggedIn(space: "admin" | "remote"): Promise<APIRequestContext> {
  const context = await request.newContext({ baseURL: process.env.BASE_URL });
  const response = await context.post(`/api/${space}/login`, {
    data: { password: PASSWORDS[space] },
  });
  expect(response.status(), `connexion ${space}`).toBe(200);
  return context;
}

/** Vérifie le statut d'une réponse, en acceptant les refus attendus quand
 * l'état existe déjà (soirée ouverte, titre déjà en file). */
export async function expectStatus(
  response: { status(): number; text(): Promise<string> },
  accepted: number[],
): Promise<void> {
  if (!accepted.includes(response.status())) {
    throw new Error(`Statut ${response.status()} inattendu : ${await response.text()}`);
  }
}
