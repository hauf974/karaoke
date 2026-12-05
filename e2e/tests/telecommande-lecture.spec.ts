import { APIRequestContext, Browser, Locator, Page, WebSocketRoute, expect, test } from "@playwright/test";
import { expectStatus, loggedIn } from "./api";
import { PROFILES, expectNoPageScroll, expectTabBarInView } from "./remote";

// Sprint 4 : onglets Lecture et Options de la télécommande (cahier, sections
// 3, 8 et 12), sur deux téléphones tactiles. Ce fichier passe avant
// telecommande.spec.ts (ordre alphabétique, un seul processus) : il n'utilise
// ni « Refrain 01 » ni « Refrain 02 », que ce dernier ajoute à la file.

interface Entry {
  id: number;
  status: string;
  pinned: boolean;
  singer_name: string;
  track_id: number;
  title: string;
}

let remote: APIRequestContext;
let admin: APIRequestContext;
const trackIds = new Map<string, number>();
// Chanteurs toujours nouveaux : un chanteur déjà passé irait en fin de file.
// Le suffixe change à chaque chargement du fichier (Playwright relance le
// processus après un échec), sinon le compteur repartirait de 1.
const RUN = Date.now().toString(36).slice(-4);
let singerSerial = 0;

test.beforeAll(async () => {
  remote = await loggedIn("remote");
  admin = await loggedIn("admin");
  await expectStatus(await remote.post("/api/remote/evening/open", { data: {} }), [201, 409]);
  const tracks = await (await remote.get("/api/library/tracks?q=refrain&limit=200")).json();
  for (const track of tracks as { id: number; title: string }[]) {
    trackIds.set(track.title, track.id);
  }
});

// Remet à zéro ce que cette recette a pu laisser, même après un échec :
// file vide, aucune chanson en cours, pas d'arrêt différé, réglages par défaut.
test.afterAll(async () => {
  await expectStatus(await remote.post("/api/remote/evening/open", { data: {} }), [201, 409]);
  await fillQueue([], "");
  await expectStatus(await remote.post("/api/remote/queue/advance", { data: {} }), [200]);
  await expectStatus(
    await remote.post("/api/remote/evening/stop-after-current", { data: { enabled: false } }),
    [200],
  );
  await expectStatus(
    await admin.put("/api/admin/settings", {
      data: { audio_effects_enabled: false, queue_auto_sort_on_add: true },
    }),
    [200],
  );
  await remote.dispose();
  await admin.dispose();
});

const refrain = (number: number) => `Refrain ${number.toString().padStart(2, "0")}`;

async function serverQueue(): Promise<Entry[]> {
  return (await remote.get("/api/remote/queue")).json();
}

async function playback() {
  return (await remote.get("/api/playback")).json();
}

/** Vide la file puis y place les titres donnés, un chanteur par titre (tous
 * jamais passés : la file suit l'ordre d'ajout). Une entrée retirée peut être
 * ajoutée de nouveau ; une chanson chantée, non. */
async function fillQueue(titles: string[], label: string): Promise<Entry[]> {
  for (const entry of await serverQueue()) {
    await expectStatus(await remote.delete(`/api/remote/queue/${entry.id}`), [204]);
  }
  for (const title of titles) {
    singerSerial += 1;
    const response = await remote.post("/api/remote/queue", {
      data: { track_id: trackIds.get(title), singer_name: `Interprète ${singerSerial} ${RUN} ${label}` },
    });
    await expectStatus(response, [201]);
  }
  return serverQueue();
}

async function openPlayback(browser: Browser, viewport: { width: number; height: number }, prepare?: (page: Page) => Promise<void>) {
  const context = await browser.newContext({
    viewport,
    hasTouch: true,
    isMobile: true,
    // Téléphone réglé en français (les champs natifs suivent LANG, voir
    // compose.e2e.yml).
    locale: "fr-FR",
    storageState: await remote.storageState(),
  });
  const page = await context.newPage();
  await prepare?.(page);
  await page.goto("/remote");
  await page.getByRole("tab", { name: "Lecture" }).click();
  return { context, page };
}

function tileTitles(page: Page) {
  return page.locator(".queue-tile .queue-tile__title");
}

function panel(page: Page) {
  return page.locator("#remote-panel-playback");
}

function card(page: Page) {
  return page.getByRole("region", { name: "En cours" });
}

function voiceSlider(page: Page) {
  return card(page).getByRole("slider");
}

/** Glisser au doigt, par le protocole de Chromium : de vrais événements
 * tactiles (et les événements pointeur qui en découlent), pas une souris. */
async function touchDrag(page: Page, handle: Locator, toY: number, holdMs = 0) {
  const cdp = await page.context().newCDPSession(page);
  const box = (await handle.boundingBox())!;
  const x = box.x + box.width / 2;
  const fromY = box.y + box.height / 2;
  const touch = (type: string, y?: number) =>
    cdp.send("Input.dispatchTouchEvent", {
      type,
      touchPoints: y === undefined ? [] : [{ x, y }],
    });
  await touch("touchStart", fromY);
  const steps = 12;
  for (let step = 1; step <= steps; step += 1) {
    await touch("touchMove", fromY + ((toY - fromY) * step) / steps);
    await page.waitForTimeout(25);
  }
  if (holdMs > 0) {
    // Doigt immobile près du bord : la liste défile d'elle-même.
    await page.waitForTimeout(holdMs);
    await touch("touchMove", toY);
  }
  await touch("touchEnd");
  await cdp.detach();
}

async function centerY(locator: Locator): Promise<number> {
  const box = (await locator.boundingBox())!;
  return box.y + box.height / 2;
}

function handleOf(page: Page, title: string) {
  return page.getByRole("button", { name: `Déplacer « ${title} »` });
}

for (const viewport of PROFILES) {
  const label = `${viewport.width}x${viewport.height}`;
  const shot = (page: Page, name: string) =>
    page.screenshot({ path: `artifacts/screenshots/remote-${name}-${label}.png` });

  test.describe(`télécommande, lecture ${label}`, () => {
    test("carte « En cours » : Début, Lecture/Pause, Suivant, Attendre", async ({ browser }) => {
      // Trois titres jamais chantés, propres à ce profil.
      const base = viewport.width === 360 ? 15 : 18;
      const [first, second, third] = [base, base + 1, base + 2].map(refrain);
      await fillQueue([], label);
      await expectStatus(await remote.post("/api/remote/queue/advance", { data: {} }), [200]);
      const { context, page } = await openPlayback(browser, viewport);

      // Rien en cours : état vide, boutons inactifs.
      await expect(card(page).getByText("Aucune chanson en cours.")).toBeVisible();
      await expect(card(page).getByRole("button", { name: "Début" })).toBeDisabled();
      await expect(card(page).getByRole("button", { name: "Attendre" })).toBeDisabled();
      await expect(page.getByText("La file d'attente est vide.")).toBeVisible();
      await expectNoPageScroll(page);
      await expectTabBarInView(page, viewport);
      await shot(page, "lecture-vide");

      const entries = await fillQueue([first, second, third], label);
      await page.reload();
      await page.getByRole("tab", { name: "Lecture" }).click();
      await expect(tileTitles(page)).toHaveText([first, second, third]);

      // Suivant sans chanson en cours (expect_idle) : le premier titre démarre
      // et sort de la file.
      await card(page).getByRole("button", { name: "Suivant" }).click();
      await expect(card(page).locator(".now-playing__title")).toHaveText(first);
      await expect(card(page).getByText(entries[0].singer_name)).toBeVisible();
      // Piste du catalogue : 30 secondes, la position n'avance pas sans écran.
      await expect(card(page).locator(".now-playing__remaining")).toHaveText("reste 0:30");
      await expect(tileTitles(page)).toHaveText([second, third]);
      expect((await playback()).playing).toBe(true);

      // Volume de la voix : le curseur pilote l'état partagé.
      await voiceSlider(page).fill("60");
      await expect.poll(async () => (await playback()).vocal_volume).toBe(0.6);

      // Lecture/Pause.
      await card(page).getByRole("button", { name: "Pause" }).click();
      await expect.poll(async () => (await playback()).playing).toBe(false);
      await card(page).getByRole("button", { name: "Lecture" }).click();
      await expect.poll(async () => (await playback()).playing).toBe(true);

      // Début : l'écran a signalé une position, la télécommande la remet à 0.
      await page.evaluate(
        () =>
          new Promise<void>((resolve) => {
            const socket = new WebSocket(`ws://${location.host}/api/playback/ws`);
            socket.onopen = () => {
              socket.send(JSON.stringify({ type: "progress", position_seconds: 12 }));
              setTimeout(() => {
                socket.close();
                resolve();
              }, 200);
            };
          }),
      );
      await expect.poll(async () => (await playback()).position_seconds).toBe(12);
      await expect(card(page).locator(".now-playing__remaining")).toHaveText("reste 0:18");
      await card(page).getByRole("button", { name: "Début" }).click();
      await expect.poll(async () => (await playback()).position_seconds).toBe(0);
      await expectNoPageScroll(page);
      await shot(page, "lecture-en-cours");

      // Attendre : le deuxième titre démarre, le premier repasse juste après.
      await card(page).getByRole("button", { name: "Attendre" }).click();
      await expect(card(page).locator(".now-playing__title")).toHaveText(second);
      await expect(tileTitles(page)).toHaveText([first, third]);
      const current = await (await remote.get("/api/remote/queue/current")).json();
      expect(current.title).toBe(second);
      expect((await serverQueue()).map((entry) => entry.title)).toEqual([first, third]);

      // Suivant remet la voix à 0, et le curseur le reflète.
      await voiceSlider(page).fill("80");
      await expect.poll(async () => (await playback()).vocal_volume).toBe(0.8);
      await card(page).getByRole("button", { name: "Suivant" }).click();
      await expect(card(page).locator(".now-playing__title")).toHaveText(first);
      await expect(voiceSlider(page)).toHaveValue("0");
      expect((await playback()).vocal_volume).toBe(0);

      await context.close();
    });

    test("tonalité et vitesse seulement avec le réglage bêta", async ({ browser }) => {
      const { context, page } = await openPlayback(browser, viewport);
      await expect(card(page).getByRole("slider")).toHaveCount(1);

      await expectStatus(await admin.put("/api/admin/settings", { data: { audio_effects_enabled: true } }), [200]);
      await page.reload();
      await page.getByRole("tab", { name: "Lecture" }).click();
      await expect(card(page).getByRole("slider")).toHaveCount(3);
      await expect(card(page).getByText(/^Tonalité/)).toBeVisible();
      await expect(card(page).getByText(/^Vitesse/)).toBeVisible();
      await expectNoPageScroll(page);
      await shot(page, "lecture-beta");
      await expectStatus(await admin.put("/api/admin/settings", { data: { audio_effects_enabled: false } }), [200]);

      await context.close();
    });

    test("file : glisser-déposer au doigt, sans boutons monter ni descendre", async ({ browser }) => {
      const titles = [3, 4, 5, 6].map(refrain);
      await fillQueue(titles, label);
      const { context, page } = await openPlayback(browser, viewport);
      await expect(tileTitles(page)).toHaveText(titles);
      await expect(page.getByRole("button", { name: /monter|descendre/i })).toHaveCount(0);
      await expectNoPageScroll(page);
      await shot(page, "file");

      // Le dernier titre déposé sur le premier.
      await touchDrag(page, handleOf(page, titles[3]), await centerY(handleOf(page, titles[0])));
      const moved = [titles[3], titles[0], titles[1], titles[2]];
      await expect(tileTitles(page)).toHaveText(moved);
      await expect.poll(async () => (await serverQueue()).map((entry) => entry.title)).toEqual(moved);
      await page.reload();
      await page.getByRole("tab", { name: "Lecture" }).click();
      await expect(tileTitles(page)).toHaveText(moved);

      // Vers le bas : le premier titre déposé sur le troisième.
      await touchDrag(page, handleOf(page, moved[0]), await centerY(handleOf(page, moved[2])));
      const down = [moved[1], moved[2], moved[0], moved[3]];
      await expect.poll(async () => (await serverQueue()).map((entry) => entry.title)).toEqual(down);
      await expect(tileTitles(page)).toHaveText(down);

      await context.close();
    });

    test("longue file : défilement automatique, « Trier automatiquement » toujours visible, « Annuler »", async ({ browser }) => {
      const titles = [3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14].map(refrain);
      await fillQueue(titles, label);
      const { context, page } = await openPlayback(browser, viewport);
      await expect(tileTitles(page)).toHaveText(titles);
      const sortButton = page.getByRole("button", { name: "Trier automatiquement" });

      // Défilement jusqu'en bas : le bouton reste visible, au-dessus des onglets.
      await panel(page).evaluate((el) => {
        el.scrollTop = el.scrollHeight;
      });
      await expect(sortButton).toBeInViewport();
      const sortBox = (await sortButton.boundingBox())!;
      const tabBarBox = (await page.getByRole("tablist").boundingBox())!;
      expect(sortBox.y + sortBox.height).toBeLessThanOrEqual(tabBarBox.y);
      await expectNoPageScroll(page);
      await expectTabBarInView(page, viewport);
      await shot(page, "file-longue");

      // Doigt tenu près du haut de la liste : elle défile d'elle-même.
      const last = titles[titles.length - 1];
      const before = await panel(page).evaluate((el) => el.scrollTop);
      expect(before).toBeGreaterThan(0);
      const panelBox = (await panel(page).boundingBox())!;
      await touchDrag(page, handleOf(page, last), panelBox.y + 8, 2500);
      await expect.poll(() => panel(page).evaluate((el) => el.scrollTop)).toBeLessThan(before);
      await expect.poll(async () => (await serverQueue()).map((entry) => entry.title).indexOf(last)).toBeLessThan(titles.length - 1);
      const dragged = (await serverQueue()).map((entry) => entry.title);
      await expect(tileTitles(page)).toHaveText(dragged);

      // Tri automatique : l'ordre d'ajout revient, « Annuler » rétablit l'ordre.
      await sortButton.click();
      await expect.poll(async () => (await serverQueue()).map((entry) => entry.title)).toEqual(titles);
      await expect(tileTitles(page)).toHaveText(titles);
      const notice = page.getByRole("status").filter({ hasText: "File triée" });
      await expect(notice).toBeVisible();
      await expectNoPageScroll(page);
      await shot(page, "file-triee");
      await notice.getByRole("button", { name: "Annuler" }).click();
      await expect.poll(async () => (await serverQueue()).map((entry) => entry.title)).toEqual(dragged);
      await expect(tileTitles(page)).toHaveText(dragged);
      await expect(notice).toHaveCount(0);

      // Sans réponse, le message disparaît de lui-même au bout de 6 secondes.
      await sortButton.click();
      await expect(notice).toBeVisible();
      await expect(notice).toHaveCount(0, { timeout: 9000 });

      // Toute autre action sur la file retire aussitôt l'offre d'annulation.
      await sortButton.click();
      await expect(notice).toBeVisible();
      await page.locator(".queue-tile__body", { hasText: titles[0] }).click();
      await page.getByRole("dialog", { name: "Options de la chanson" }).getByRole("button", { name: "Reporter" }).click();
      await expect(notice).toHaveCount(0);

      await context.close();
    });

    test("feuille d'options d'une tuile : chaque action", async ({ browser }) => {
      const titles = [7, 8, 9].map(refrain);
      const entries = await fillQueue(titles, label);
      const { context, page } = await openPlayback(browser, viewport);
      const sheet = page.getByRole("dialog", { name: "Options de la chanson" });
      const openSheet = async (title: string) => {
        await page.locator(".queue-tile__body", { hasText: title }).click();
        await expect(sheet).toBeVisible();
        await expect(sheet.getByText(title)).toBeVisible();
      };
      const entryOf = async (title: string) => (await serverQueue()).find((entry) => entry.title === title);

      // Modifier le chanteur : un prénom de la soirée, puis un nouveau nom.
      await openSheet(titles[0]);
      await expectNoPageScroll(page);
      await shot(page, "feuille-options");
      await sheet.getByRole("button", { name: entries[1].singer_name, exact: true }).click();
      await sheet.getByRole("button", { name: "Modifier le chanteur" }).click();
      await expect(sheet).toHaveCount(0);
      await expect.poll(async () => (await entryOf(titles[0]))?.singer_name).toBe(entries[1].singer_name);
      await openSheet(titles[0]);
      await sheet.getByRole("textbox").fill(`Nouveau ${label}`);
      await sheet.getByRole("button", { name: "Modifier le chanteur" }).click();
      await expect.poll(async () => (await entryOf(titles[0]))?.singer_name).toBe(`Nouveau ${label}`);
      await expect(page.locator(".queue-tile", { hasText: titles[0] })).toContainText(`Nouveau ${label}`);

      // Reporter : le titre repart en fin de rotation.
      await openSheet(titles[0]);
      await sheet.getByRole("button", { name: "Reporter" }).click();
      await expect.poll(async () => (await serverQueue()).map((entry) => entry.title)).toEqual([titles[1], titles[2], titles[0]]);
      await expect(tileTitles(page)).toHaveText([titles[1], titles[2], titles[0]]);

      // Mettre en attente, puis reprendre.
      await openSheet(titles[1]);
      await sheet.getByRole("button", { name: "Mettre en attente" }).click();
      await expect.poll(async () => (await entryOf(titles[1]))?.status).toBe("on_hold");
      await expect(page.locator(".queue-tile--on-hold")).toHaveCount(1);
      await openSheet(titles[1]);
      await sheet.getByRole("button", { name: "Reprendre" }).click();
      await expect.poll(async () => (await entryOf(titles[1]))?.status).toBe("waiting");
      await expect(page.locator(".queue-tile--on-hold")).toHaveCount(0);

      // Retirer de la file.
      await openSheet(titles[2]);
      await sheet.getByRole("button", { name: "Retirer de la file" }).click();
      await expect.poll(async () => (await entryOf(titles[2])) === undefined).toBe(true);
      await expect(page.locator(".queue-tile", { hasText: titles[2] })).toHaveCount(0);

      // Signaler : retirée de la file, piste « à vérifier » (puis remise en
      // état pour les autres recettes, qui comptent les « Refrain »).
      await openSheet(titles[0]);
      await sheet.getByRole("button", { name: "Signaler une piste défectueuse" }).click();
      await expect.poll(async () => (await entryOf(titles[0])) === undefined).toBe(true);
      const trackId = trackIds.get(titles[0]);
      expect((await (await remote.get(`/api/library/tracks/${trackId}`)).json()).status).toBe("to_check");
      await expectStatus(await admin.put(`/api/admin/library/tracks/${trackId}`, { data: { status: "ready" } }), [200]);

      await context.close();
    });

    test("bandeau « Connexion perdue », puis reconnexion avec l'état courant", async ({ browser }) => {
      const base = viewport.width === 360 ? 21 : 23;
      await fillQueue([refrain(base), refrain(base + 1)], label);
      await expectStatus(await remote.post("/api/remote/queue/advance", { data: {} }), [200]);
      let cut = false;
      const sockets: WebSocketRoute[] = [];
      const { context, page } = await openPlayback(browser, viewport, (page) =>
        page.routeWebSocket(/\/api\/playback\/ws$/, (ws) => {
          if (cut) {
            ws.close();
            return;
          }
          ws.connectToServer();
          sockets.push(ws);
        }),
      );
      const banner = page.getByRole("alert").filter({ hasText: "Connexion perdue" });
      await expect(card(page).locator(".now-playing__title")).toHaveText(refrain(base));
      await expect(banner).toHaveCount(0);

      // Coupure : bandeau, commandes temps réel inactives.
      cut = true;
      await Promise.all(sockets.map((ws) => ws.close()));
      await expect(banner).toBeVisible();
      await expect(card(page).getByRole("button", { name: "Pause" })).toBeDisabled();
      await expectNoPageScroll(page);
      await expectTabBarInView(page, viewport);
      await shot(page, "connexion-perdue");

      // Pendant la coupure, la soirée avance ailleurs.
      await expectStatus(await remote.post("/api/remote/queue/advance", { data: {} }), [200]);

      // Retour : le bandeau disparaît et la carte montre l'état courant.
      cut = false;
      await expect(banner).toHaveCount(0, { timeout: 20_000 });
      await expect(card(page).locator(".now-playing__title")).toHaveText(refrain(base + 1));
      await expect(card(page).getByRole("button", { name: "Pause" })).toBeEnabled();
      await expectNoPageScroll(page);
      await shot(page, "connexion-retablie");

      await context.close();
    });

    test("onglet Options : blocs compacts, bandeaux à venir", async ({ browser }) => {
      const { context, page } = await openPlayback(browser, viewport);
      await page.getByRole("tab", { name: "Options" }).click();
      const options = page.locator("#remote-panel-options");
      await expect(options.getByRole("heading", { name: "Soirée en cours" })).toBeVisible();
      await expect(options.getByRole("region", { name: "Bandeaux" })).toContainText("Bientôt disponible");

      // Arrêt à la fin de la chanson en cours, aller et retour.
      const stop = options.getByRole("checkbox", { name: "Arrêt à la fin de la chanson en cours" });
      await stop.click();
      await expect(stop).toBeChecked();
      await expect.poll(async () => (await (await remote.get("/api/remote/evening")).json()).stop_after_current).toBe(true);

      // Heure de fin : une heure seule, la date est déduite (aujourd'hui ou
      // demain), tout s'affiche sur 24 heures.
      const endField = options.getByLabel("Heure de fin de la soirée");
      await endField.fill("23:30");
      // La page relit la soirée après l'action : attendre cette relecture
      // avant de vider le champ, qu'elle remplirait de nouveau.
      const reread = page.waitForResponse((response) => response.url().endsWith("/api/remote/evening"));
      await options.getByRole("button", { name: "Régler" }).click();
      await reread;
      const endTime = await (await remote.get("/api/remote/evening")).json();
      const end = new Date(endTime.end_time);
      expect([end.getHours(), end.getMinutes()]).toEqual([23, 30]);
      // Occurrence la plus proche : de 6 heures avant à 18 heures après.
      const offsetHours = (end.getTime() - Date.now()) / 3_600_000;
      expect(offsetHours).toBeGreaterThanOrEqual(-6);
      expect(offsetHours).toBeLessThan(18);
      await expect(endField).toHaveValue("23:30");
      await expect(options.getByText(/fin estimée vers \d{2}:\d{2}$/)).toBeVisible();
      await expect(options.getByText(/AM|PM/)).toHaveCount(0);
      await expect(stop).toBeChecked();
      await expectNoPageScroll(page);
      await expectTabBarInView(page, viewport);
      await shot(page, "options-soiree");

      await stop.click();
      await expect(stop).not.toBeChecked();
      await expect.poll(async () => (await (await remote.get("/api/remote/evening")).json()).stop_after_current).toBe(false);
      await endField.fill("");
      await options.getByRole("button", { name: "Régler" }).click();
      await expect.poll(async () => (await (await remote.get("/api/remote/evening")).json()).end_time).toBeNull();

      // Aucun réglage d'administration exposé ici.
      await expect(options.getByText(/mode autonome|tri automatique à l'ajout/i)).toHaveCount(0);
      await options.evaluate((el) => {
        el.scrollTop = el.scrollHeight;
      });
      await expectNoPageScroll(page);
      await shot(page, "options-bas");

      await context.close();
    });
  });
}

test("glisser parmi des tuiles épinglées aux rangs périmés", async ({ browser }) => {
  // Tri à l'ajout désactivé : A à E épinglées de 0 à 4. Deux chansons
  // passées : C, D et E gardent les rangs 2, 3 et 4, affichées en 0, 1 et 2.
  await expectStatus(await admin.put("/api/admin/settings", { data: { queue_auto_sort_on_add: false } }), [200]);
  const [, , c, d, e] = [17, 20, 3, 4, 5].map(refrain);
  await fillQueue([17, 20, 3, 4, 5].map(refrain), "périmés");
  await expectStatus(await admin.put("/api/admin/settings", { data: { queue_auto_sort_on_add: true } }), [200]);
  for (let step = 0; step < 2; step += 1) {
    await expectStatus(await remote.post("/api/remote/queue/advance", { data: {} }), [200]);
  }
  const queue = await serverQueue();
  expect(queue.map((entry) => [entry.title, entry.pinned])).toEqual([
    [c, true],
    [d, true],
    [e, true],
  ]);

  const { context, page } = await openPlayback(browser, PROFILES[0]);
  await expect(tileTitles(page)).toHaveText([c, d, e]);
  await touchDrag(page, handleOf(page, e), await centerY(handleOf(page, d)));
  await expect.poll(async () => (await serverQueue()).map((entry) => entry.title)).toEqual([c, e, d]);
  await expect(tileTitles(page)).toHaveText([c, e, d]);

  // Un second dépôt part des rangs affichés, renormalisés par le serveur.
  await touchDrag(page, handleOf(page, d), await centerY(handleOf(page, c)));
  await expect.poll(async () => (await serverQueue()).map((entry) => entry.title)).toEqual([d, c, e]);
  await expect(tileTitles(page)).toHaveText([d, c, e]);
  await page.screenshot({ path: "artifacts/screenshots/remote-file-epinglages-360x640.png" });

  // La file change ailleurs sans changer de chanson (retrait depuis un autre
  // appareil) : l'affichage est périmé, le dépôt est refusé, la file relue.
  // Relecture périodique bloquée jusqu'au dépôt, pour que l'affichage reste
  // périmé quel que soit le moment où tombe la minuterie de 15 secondes.
  let dropSent = false;
  page.on("request", (request) => {
    if (request.url().endsWith("/api/remote/queue/order")) {
      dropSent = true;
    }
  });
  await page.route(/\/api\/remote\/queue$/, (route) => (dropSent ? route.continue() : route.abort()));
  const removed = (await serverQueue()).find((entry) => entry.title === e)!;
  await expectStatus(await remote.delete(`/api/remote/queue/${removed.id}`), [204]);
  await touchDrag(page, handleOf(page, d), await centerY(handleOf(page, c)));
  await expect(page.getByRole("status").filter({ hasText: "La file a changé entre-temps" })).toBeVisible();
  await expect(tileTitles(page)).toHaveText([d, c]);
  expect((await serverQueue()).map((entry) => entry.title)).toEqual([d, c]);
  await expectNoPageScroll(page);
  await page.screenshot({ path: "artifacts/screenshots/remote-file-changee-360x640.png" });
  await context.close();
});

test("clôture et réouverture de la soirée depuis Options", async ({ browser }) => {
  const { context, page } = await openPlayback(browser, PROFILES[0]);
  await page.getByRole("tab", { name: "Options" }).click();
  const options = page.locator("#remote-panel-options");
  await options.getByRole("button", { name: "Fermer la soirée" }).click();
  await expect(options.getByText("Aucune soirée en cours.")).toBeVisible();
  expect((await remote.get("/api/remote/evening")).status()).toBe(404);
  await expectNoPageScroll(page);
  await page.screenshot({ path: "artifacts/screenshots/remote-options-sans-soiree-360x640.png" });

  await page.getByRole("tab", { name: "Lecture" }).click();
  await expect(page.getByText("Aucune soirée en cours : ouvrez-la dans l'onglet Options.")).toBeVisible();
  await expect(page.getByRole("button", { name: "Trier automatiquement" })).toBeDisabled();

  await page.getByRole("tab", { name: "Options" }).click();
  await options.getByRole("button", { name: "Ouvrir la soirée" }).click();
  await expect(options.getByRole("heading", { name: "Soirée en cours" })).toBeVisible();
  expect((await remote.get("/api/remote/evening")).status()).toBe(200);
  await context.close();
});

test("/admin : interrupteur « Tri automatique à l'ajout »", async ({ browser }) => {
  const context = await browser.newContext({ storageState: await admin.storageState() });
  const page = await context.newPage();
  await page.goto("/admin");
  const toggle = page.getByRole("checkbox", { name: "Tri automatique à l'ajout" });
  await expect(toggle).toBeChecked();
  await toggle.click();
  await expect(toggle).not.toBeChecked();
  await expect.poll(async () => (await (await admin.get("/api/admin/settings")).json()).queue_auto_sort_on_add).toBe(false);
  await page.reload();
  await expect(toggle).not.toBeChecked();
  await toggle.click();
  await expect(toggle).toBeChecked();
  await expect.poll(async () => (await (await admin.get("/api/admin/settings")).json()).queue_auto_sort_on_add).toBe(true);
  await page.screenshot({ path: "artifacts/screenshots/admin-tri-automatique.png", fullPage: true });
  await context.close();
});
