import { APIRequestContext, Locator, expect, test } from "@playwright/test";
import { expectStatus, loggedIn } from "./api";

// Sprint 1, élément 1.2 : sur /screen, aucune ligne de paroles n'est coupée
// ni ne passe sous le bandeau du haut ou le QR code (cahier, section 7).
// Piste et paroles fabriquées par tools/seed_e2e.py.

const RESOLUTIONS = [
  { width: 1920, height: 1080 },
  { width: 1366, height: 768 },
  { width: 1280, height: 720 },
  { width: 1024, height: 768 },
];

// Fragment de la deuxième ligne des paroles de recette : affichée comme ligne
// en cours entre 1 s et 280 s, avec les deux autres lignes longues autour.
const CURRENT_LINE_FRAGMENT = "la ligne la plus longue";

type Box = { x: number; y: number; width: number; height: number };

function intersects(a: Box, b: Box): boolean {
  return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
}

async function boxOf(locator: Locator): Promise<Box> {
  const box = await locator.boundingBox();
  expect(box, "élément visible").not.toBeNull();
  return box as Box;
}

let remote: APIRequestContext;

test.beforeAll(async () => {
  const admin = await loggedIn("admin");
  // Bandeau toujours affiché (annonce longue, sans pause ni annonce du
  // chanteur suivant) et mode autonome pour le QR code : les deux zones que
  // les paroles ne doivent jamais recouvrir.
  await expectStatus(
    await admin.put("/api/admin/settings", {
      data: {
        banner_enabled: true,
        announcement_display_seconds: 3600,
        announcement_pause_seconds: 0,
        next_singer_lead_seconds: 0,
        waiting_screen_enabled: false,
        autonomous_mode: true,
      },
    }),
    [200],
  );
  await expectStatus(
    await admin.post("/api/admin/announcements", {
      data: { text: "Annonce de recette : happy hour jusqu'à 22 heures, demandez la carte au comptoir" },
    }),
    [201],
  );
  await admin.dispose();

  remote = await loggedIn("remote");
  await expectStatus(await remote.post("/api/remote/evening/open", { data: {} }), [201, 409]);
  const tracks = await (await remote.get("/api/library/tracks?q=lignes tres longues")).json();
  expect(tracks.length, "piste de recette présente (seed)").toBe(1);
  const playback = await (await remote.get("/api/playback")).json();
  if (playback.track_id !== tracks[0].id) {
    await expectStatus(
      await remote.post("/api/remote/queue", {
        data: { track_id: tracks[0].id, singer_name: "Recette" },
      }),
      [201, 409],
    );
    await expectStatus(await remote.post("/api/remote/queue/advance", { data: {} }), [200]);
  }
});

test.afterAll(async () => {
  await remote.dispose();
});

for (const viewport of RESOLUTIONS) {
  const label = `${viewport.width}x${viewport.height}`;

  test(`paroles entières et dégagées en ${label}`, async ({ browser }) => {
    const context = await browser.newContext({
      viewport,
      storageState: await remote.storageState(),
    });
    const page = await context.newPage();
    await page.goto("/screen");
    await page.getByRole("button", { name: "Activer le son de cet écran" }).click();

    const current = page.locator(".lyric--current");
    await expect(current).toContainText(CURRENT_LINE_FRAGMENT, { timeout: 20000 });
    // Remplissage dans l'ordre de lecture : la partie chantée est un début
    // non vide du texte de la ligne en cours (lus ensemble, même image).
    await expect
      .poll(async () =>
        current.evaluate((el) => {
          const sung = el.querySelector(".lyric__sung")?.textContent ?? "";
          return sung.length > 0 && (el.textContent ?? "").startsWith(sung);
        }),
      )
      .toBe(true);
    const banner = page.locator(".screen-top-banner");
    const qr = page.locator(".screen-qr svg");
    await expect(banner).toBeVisible();
    await expect(qr).toBeVisible();

    // Capture avant les assertions : relisible même en cas d'échec.
    await page.screenshot({ path: `artifacts/screenshots/screen-lyrics-${label}.png` });

    const bannerBox = await boxOf(banner);
    const qrBox = await boxOf(page.locator(".screen-qr"));
    const lines = page.locator(".lyric");
    await expect(lines).toHaveCount(3);
    for (const line of await lines.all()) {
      const name = (await line.getAttribute("class")) ?? "";
      await expect(line, `${name} non vide`).not.toBeEmpty();
      // Texte visible en entier : rien de masqué par un débordement caché
      // (ellipse, ligne tronquée en largeur ou en hauteur).
      const overflow = await line.evaluate((el) => ({
        width: el.scrollWidth - el.clientWidth,
        height: el.scrollHeight - el.clientHeight,
      }));
      expect(overflow.width, `${name} : débordement horizontal`).toBeLessThanOrEqual(1);
      expect(overflow.height, `${name} : débordement vertical`).toBeLessThanOrEqual(1);

      // Pas de contrôle des bords gauche et droit : `.lyric` fait toujours
      // 90vw de large ; c'est le contrôle de débordement ci-dessus qui
      // prouve que le texte tient dans cette largeur.
      const box = await boxOf(line);
      expect(box.y, `${name} : bord haut`).toBeGreaterThanOrEqual(0);
      expect(box.y + box.height, `${name} : bord bas`).toBeLessThanOrEqual(viewport.height);
      expect(intersects(box, bannerBox), `${name} : sous le bandeau`).toBe(false);
      expect(intersects(box, qrBox), `${name} : sur le QR code`).toBe(false);
    }

    await context.close();
  });
}
