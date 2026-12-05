import { APIRequestContext, Browser, Page, expect, test } from "@playwright/test";
import { expectStatus, loggedIn } from "./api";

// Sprint 3 : coquille de la télécommande et onglet Recherche (cahier,
// sections 5 et 8), sur deux téléphones. Catalogue fabriqué par
// tools/seed_e2e.py. Ce fichier passe après screen-lyrics.spec.ts (ordre
// alphabétique, un seul processus) : la piste de l'écran a alors été chantée
// une fois, « Les plus chantées » n'est pas vide.

const PROFILES = [
  { width: 360, height: 640 },
  { width: 390, height: 844 },
];

const REQUEST_CREATED_MESSAGE = "Demande prise en compte : le titre sera prochainement disponible.";

let remote: APIRequestContext;

test.beforeAll(async () => {
  remote = await loggedIn("remote");
  await expectStatus(await remote.post("/api/remote/evening/open", { data: {} }), [201, 409]);
});

test.afterAll(async () => {
  await remote.dispose();
});

async function openRemote(browser: Browser, viewport: { width: number; height: number }) {
  const context = await browser.newContext({
    viewport,
    hasTouch: true,
    isMobile: true,
    storageState: await remote.storageState(),
  });
  const page = await context.newPage();
  // Toutes les recherches de bibliothèque lancées par la page.
  const searches: URL[] = [];
  page.on("request", (request) => {
    const url = new URL(request.url());
    if (url.pathname.startsWith("/api/library/")) {
      searches.push(url);
    }
  });
  await page.goto("/remote");
  await expect(page.getByRole("tab", { name: "Recherche" })).toBeVisible();
  return { context, page, searches };
}

function searchField(page: Page) {
  return page.getByRole("searchbox", { name: "Chercher un titre ou un artiste" });
}

function resultTitles(page: Page) {
  return page.getByRole("list", { name: "Résultats" }).locator(".track-row__title");
}

/** La page elle-même ne défile jamais, même forcée. */
async function expectNoPageScroll(page: Page) {
  const metrics = await page.evaluate(() => {
    const root = document.scrollingElement as HTMLElement;
    const fits = root.scrollHeight <= window.innerHeight;
    window.scrollTo(0, 10_000);
    root.scrollTop = 10_000;
    return { fits, scrollY: window.scrollY, scrollTop: root.scrollTop };
  });
  expect(metrics).toEqual({ fits: true, scrollY: 0, scrollTop: 0 });
}

/** Barre d'onglets visible, entièrement dans la fenêtre, cibles de 48 px. */
async function expectTabBarInView(page: Page, viewport: { height: number }) {
  const bar = page.getByRole("tablist");
  await expect(bar).toBeVisible();
  const box = await bar.boundingBox();
  expect(box).not.toBeNull();
  expect(box!.y).toBeGreaterThanOrEqual(0);
  expect(box!.y + box!.height).toBeLessThanOrEqual(viewport.height);
  for (const tab of await page.getByRole("tab").all()) {
    const tabBox = await tab.boundingBox();
    expect(tabBox!.height).toBeGreaterThanOrEqual(48);
    expect(tabBox!.width).toBeGreaterThanOrEqual(48);
  }
}

function emptySearches(searches: URL[]): URL[] {
  return searches.filter(
    (url) => url.pathname === "/api/library/tracks" && (url.searchParams.get("q") ?? "").trim() === "",
  );
}

for (const viewport of PROFILES) {
  const label = `${viewport.width}x${viewport.height}`;

  test.describe(`télécommande ${label}`, () => {
    test("coquille sans défilement, onglets qui gardent leur état", async ({ browser }) => {
      const { context, page, searches } = await openRemote(browser, viewport);

      // Champ vide : « Les plus chantées », jamais la recherche à vide.
      await expect(page.getByRole("heading", { name: "Les plus chantées" })).toBeVisible();
      await expect(resultTitles(page).first().or(page.getByText("Aucune chanson chantée"))).toBeVisible();
      await expectNoPageScroll(page);
      await expectTabBarInView(page, viewport);
      await page.screenshot({ path: `artifacts/screenshots/remote-recherche-vide-${label}.png` });

      // Longue liste : seul l'onglet défile.
      await searchField(page).fill("refrain");
      // Toute la liste, sans limite visible (seed : 24 « Refrain »).
      await expect(resultTitles(page)).toHaveCount(24);
      const panel = page.locator("#remote-panel-search");
      const scrolled = await panel.evaluate((el) => {
        el.scrollTop = el.scrollHeight;
        return el.scrollTop;
      });
      expect(scrolled).toBeGreaterThan(0);
      await expectNoPageScroll(page);
      await expectTabBarInView(page, viewport);
      await page.screenshot({ path: `artifacts/screenshots/remote-recherche-${label}.png` });

      // Changement d'onglet : saisie et défilement conservés.
      await page.getByRole("tab", { name: "Lecture" }).click();
      await expect(page.getByRole("heading", { name: "File d'attente" })).toBeVisible();
      await expectNoPageScroll(page);
      await expectTabBarInView(page, viewport);
      await page.screenshot({ path: `artifacts/screenshots/remote-lecture-${label}.png` });

      await page.getByRole("tab", { name: "Options" }).click();
      await expect(page.getByRole("heading", { name: "Soirée en cours" })).toBeVisible();
      await expectNoPageScroll(page);
      await expectTabBarInView(page, viewport);
      await page.screenshot({ path: `artifacts/screenshots/remote-options-${label}.png` });

      await page.getByRole("tab", { name: "Recherche" }).click();
      await expect(searchField(page)).toHaveValue("refrain");
      expect(await panel.evaluate((el) => el.scrollTop)).toBe(scrolled);

      // Saisie vidée : un nouvel appel aux plus chantées, jamais de recherche à vide.
      const mostPlayedCalls = () =>
        searches.filter((url) => url.pathname === "/api/library/most-played").length;
      const before = mostPlayedCalls();
      expect(before).toBeGreaterThan(0);
      await searchField(page).fill("");
      await expect.poll(mostPlayedCalls).toBe(before + 1);
      await expect(page.getByRole("heading", { name: "Les plus chantées" })).toBeVisible();
      expect(emptySearches(searches)).toEqual([]);

      await context.close();
    });

    test("ordre des résultats", async ({ browser }) => {
      const { context, page } = await openRemote(browser, viewport);

      // Titre et artiste se partagent les mots, puis le titre seul.
      await searchField(page).fill("cabrel mourir");
      await expect(resultTitles(page)).toHaveText(["Je l'aime à mourir", "Mourir comme Cabrel"]);
      await expect(page.locator(".track-row").first().locator(".track-row__artist")).toHaveText(
        "Francis Cabrel",
      );

      // D'abord les titres qui contiennent « mourir », puis l'artiste.
      await searchField(page).fill("mourir");
      await expect(resultTitles(page)).toHaveCount(4);
      const titles = await resultTitles(page).allTextContents();
      expect(titles.slice(0, 3).sort()).toEqual(
        ["Je l'aime à mourir", "Mourir comme Cabrel", "Mourir sur scène"].sort(),
      );
      expect(titles[3]).toBe("Rien à perdre");

      await context.close();
    });

    test("« Dans les paroles » seulement après le bouton", async ({ browser }) => {
      const { context, page, searches } = await openRemote(browser, viewport);
      const lyricsSection = page.getByRole("region", { name: "Dans les paroles" });
      const widen = page.getByRole("button", { name: "Élargir la recherche aux paroles" });

      await searchField(page).fill("funambule");
      await expect(page.getByText("Aucun titre ni artiste ne correspond.")).toBeVisible();
      await expect(lyricsSection).toHaveCount(0);
      expect(searches.filter((url) => url.pathname === "/api/library/lyrics-search")).toEqual([]);

      await widen.click();
      await expect(lyricsSection.locator(".track-row__title")).toHaveText(["Chanson cachée"]);
      await expectNoPageScroll(page);
      await page.screenshot({ path: `artifacts/screenshots/remote-paroles-${label}.png` });

      // Ouverte, elle suit la saisie ; vidée, elle se referme.
      await searchField(page).fill("funambule fil");
      await expect(lyricsSection.locator(".track-row__title")).toHaveText(["Chanson cachée"]);
      await searchField(page).fill("funambule introuvable");
      await expect(lyricsSection.getByText("Aucune parole ne correspond.")).toBeVisible();
      await searchField(page).fill("");
      await expect(lyricsSection).toHaveCount(0);
      // Refermée : une nouvelle saisie ne relance pas la recherche dans les
      // paroles, même une fois le délai anti-rafale (250 ms) écoulé.
      const lyricsCalls = () =>
        searches.filter((url) => url.pathname === "/api/library/lyrics-search").length;
      const closedAt = lyricsCalls();
      await searchField(page).fill("funambule");
      await expect(widen).toBeVisible();
      await page.waitForTimeout(1000);
      expect(lyricsCalls()).toBe(closedAt);
      await expect(lyricsSection).toHaveCount(0);

      await context.close();
    });

    test("demande d'ajout : deux champs et un bouton", async ({ browser }) => {
      const { context, page } = await openRemote(browser, viewport);

      await page.getByRole("button", { name: "Faire une demande d'ajout" }).click();
      const sheet = page.getByRole("dialog", { name: "Demande d'ajout" });
      await expect(sheet).toBeVisible();
      await expect(sheet.getByRole("textbox")).toHaveCount(2);
      await expect(sheet.locator("button[type=submit]")).toHaveText(["Envoyer"]);
      await sheet.getByLabel("Artiste").fill(`Artiste de recette ${label}`);
      await sheet.getByLabel("Titre").fill("Titre absent de la bibliothèque");
      await expectTabBarInView(page, viewport);
      await expectNoPageScroll(page);
      await page.screenshot({ path: `artifacts/screenshots/remote-feuille-demande-${label}.png` });
      await sheet.getByRole("button", { name: "Envoyer" }).click();

      await expect(sheet).toHaveCount(0);
      await expect(page.getByRole("status")).toHaveText(REQUEST_CREATED_MESSAGE);

      await context.close();
    });

    test("ajout à la file par la feuille", async ({ browser }) => {
      const { context, page } = await openRemote(browser, viewport);
      // Une piste par profil : la seconde serait refusée comme doublon.
      const title = viewport.width === 360 ? "Refrain 01" : "Refrain 02";
      const singer = `Chanteur ${label}`;

      await searchField(page).fill(title.toLowerCase());
      await expect(resultTitles(page)).toHaveText([title]);
      await resultTitles(page).first().click();

      const sheet = page.getByRole("dialog", { name: "Ajouter à la file" });
      await expect(sheet).toBeVisible();
      await sheet.getByRole("textbox").fill(singer);
      await expectNoPageScroll(page);
      await page.screenshot({ path: `artifacts/screenshots/remote-feuille-ajout-${label}.png` });
      await sheet.getByRole("button", { name: "Ajouter", exact: true }).click();

      await expect(sheet).toHaveCount(0);
      await expect(page.getByRole("status")).toHaveText(`« ${title} » ajouté pour ${singer}.`);
      const queue = await (await remote.get("/api/remote/queue")).json();
      expect(
        queue.some(
          (entry: { title: string; singer_name: string }) =>
            entry.title === title && entry.singer_name === singer,
        ),
      ).toBe(true);

      // La file de l'onglet Lecture suit l'ajout.
      await page.getByRole("tab", { name: "Lecture" }).click();
      await expect(page.locator(".queue-entry", { hasText: singer })).toBeVisible();

      await context.close();
    });
  });
}

// /join partage la logique de recherche de la télécommande (useLiveSearch,
// makeTrackListLoader) ; son ergonomie n'a pas changé.
test("/join : plus chantées puis recherche", async ({ browser }) => {
  const admin = await loggedIn("admin");
  await expectStatus(await admin.put("/api/admin/settings", { data: { autonomous_mode: true } }), [200]);
  await admin.dispose();
  const { session_code: code } = await (await remote.get("/api/remote/display-settings")).json();

  const context = await browser.newContext({ viewport: PROFILES[0], hasTouch: true, isMobile: true });
  const page = await context.newPage();
  await page.goto(`/join?code=${code}`);
  await page.getByLabel("Votre prénom").fill("Client de recette");
  const mostPlayed = page.waitForRequest((request) =>
    new URL(request.url()).pathname === "/api/client/most-played",
  );
  await page.getByRole("button", { name: "Continuer" }).click();
  // Champ vide : les plus chantées (section 5), par la route du client.
  await mostPlayed;
  await expect(page.getByText("Les plus chantées")).toBeVisible();
  await expect(page.locator(".library-search__results button")).toHaveText([/Lignes très longues/]);
  await page.getByLabel("Chercher un titre").fill("chanson cachee");
  await expect(page.locator(".library-search__results button")).toHaveText([/Chanson cachée/]);
  await context.close();
});
