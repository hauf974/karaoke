import { APIRequestContext, Locator, Page, expect, test } from "@playwright/test";
import { expectStatus, loggedIn } from "./api";

// Sprint 5 : le comportement des paroles de /screen est celui de la fenêtre
// « Lecture » de l'application de bureau (mots colorés au début de leur
// prononciation, ligne remplie à l'estime sinon, ligne de silence, décompte
// avant une reprise). Piste « Mots colorés » fabriquée par
// tools/seed_e2e_words.py, avec son words.json :
//   2,0 s   « Chaque mot se colore quand il commence » : sept mots, un par seconde dès 2,5 s
//   10,0 s  « Cette ligne se remplit de gauche à droite » : sans minutage au mot, 4 s de remplissage
//   14,0 s  ligne vide (silence), puis 12,8 s d'instrumental
//   25 à 28 s  décompte « ● ● ● », « ● ● », « ● »
//   28,0 s  « Reprise après un long passage instrumental »

const RESOLUTIONS = [
  { width: 1920, height: 1080 },
  { width: 1366, height: 768 },
  { width: 1280, height: 720 },
  { width: 1024, height: 768 },
];

const SUNG_COLOR = "rgb(255, 126, 95)";
const UNSUNG_COLOR = "rgb(255, 255, 255)";

type Box = { x: number; y: number; width: number; height: number };

function intersects(a: Box, b: Box): boolean {
  return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
}

async function boxOf(locator: Locator): Promise<Box> {
  const box = await locator.boundingBox();
  expect(box, "élément visible").not.toBeNull();
  return box as Box;
}

// État de chaque mot de la ligne en cours : coloré ou non, et sa couleur réelle.
async function wordStates(current: Locator): Promise<{ sung: boolean; color: string }[]> {
  return current.evaluate((paragraph) =>
    [...paragraph.querySelectorAll(":scope > span")].map((span) => ({
      sung: span.classList.contains("lyric__sung"),
      color: getComputedStyle(span).color,
    })),
  );
}

// Aucun mot à moitié coloré : chaque mot a l'une des deux couleurs, la partie
// colorée est un début de ligne.
function expectWholeWordsInOrder(states: { sung: boolean; color: string }[]): number {
  const sungCount = states.filter((word) => word.sung).length;
  states.forEach((word, rank) => {
    expect(word.sung, `mot ${rank + 1} : coloré seulement si les précédents le sont`).toBe(rank < sungCount);
    expect(word.color, `mot ${rank + 1} : couleur entière`).toBe(word.sung ? SUNG_COLOR : UNSUNG_COLOR);
  });
  return sungCount;
}

let remote: APIRequestContext;

test.beforeAll(async () => {
  const admin = await loggedIn("admin");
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
  const tracks = await (await remote.get("/api/library/tracks?q=mots colores")).json();
  expect(tracks.length, "piste de recette présente (seed-words)").toBe(1);
  await expectStatus(
    await remote.post("/api/remote/queue", { data: { track_id: tracks[0].id, singer_name: "Recette mots" } }),
    [201, 409],
  );
  await expectStatus(await remote.post("/api/remote/queue/advance", { data: {} }), [200]);
  // Les paroles minutées au mot sont bien servies par l'API.
  const lyrics = await (await remote.get(`/api/library/tracks/${tracks[0].id}/lyrics`)).json();
  const timed = lyrics.lines.filter((line: { words: unknown[] | null }) => line.words !== null);
  expect(timed.length, "lignes minutées au mot").toBe(3);
});

// Laisse la soirée propre : plus de chanson en cours pour les scénarios suivants.
test.afterAll(async () => {
  await expectStatus(await remote.post("/api/remote/evening/open", { data: {} }), [201, 409]);
  await expectStatus(await remote.post("/api/remote/queue/advance", { data: {} }), [200]);
  await remote.dispose();
});

async function openScreen(page: Page): Promise<void> {
  await page.goto("/screen");
  await page.getByRole("button", { name: "Activer le son de cet écran" }).click();
  // Chaque résolution reprend la piste au début, comme le bouton « Début » de
  // la télécommande : sinon la deuxième résolution arriverait après la première ligne.
  await page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        const socket = new WebSocket(`ws://${location.host}/api/playback/ws`);
        socket.onopen = () => {
          socket.send(JSON.stringify({ type: "seek", position_seconds: 0 }));
          setTimeout(() => {
            socket.close();
            resolve();
          }, 200);
        };
      }),
  );
}

for (const viewport of RESOLUTIONS) {
  const label = `${viewport.width}x${viewport.height}`;

  test(`mots colorés, remplissage, silence et décompte en ${label}`, async ({ browser }) => {
    test.setTimeout(120_000);
    const context = await browser.newContext({ viewport, storageState: await remote.storageState() });
    const page = await context.newPage();
    await openScreen(page);

    const current = page.locator(".lyric--current");
    const shot = (name: string) => page.screenshot({ path: `artifacts/screenshots/screen-mots-${label}-${name}.png` });

    // 1. Minutage au mot : un mot se colore d'un coup quand il commence (2,5 s, 3,5 s...).
    await expect(current).toContainText("Chaque mot se colore quand il commence", { timeout: 30_000 });
    await expect(current.locator(":scope > span")).toHaveCount(7);
    await expect.poll(async () => (await wordStates(current)).filter((word) => word.sung).length).toBe(2);
    await shot("mots-2");
    const early = expectWholeWordsInOrder(await wordStates(current));
    expect(early).toBeGreaterThanOrEqual(2);
    // Le septième mot commence à 8,5 s : au-delà des 5 s d'attente par défaut.
    await expect
      .poll(async () => (await wordStates(current)).filter((word) => word.sung).length, { timeout: 10_000 })
      .toBe(7);
    await shot("mots-7");
    expectWholeWordsInOrder(await wordStates(current));

    // 2. Sans minutage au mot : la ligne se remplit de gauche à droite à l'estime.
    await expect(current).toContainText("Cette ligne se remplit de gauche à droite", { timeout: 10_000 });
    await expect
      .poll(async () =>
        current.evaluate((paragraph) => {
          const sung = paragraph.querySelector(".lyric__sung")?.textContent ?? "";
          const text = paragraph.textContent ?? "";
          return sung.length > 0 && sung.length < text.length && text.startsWith(sung);
        }),
      )
      .toBe(true);
    await shot("remplissage");
    // Huit mots à 0,5 s : 4 s de remplissage, soit exactement l'écart avec la
    // ligne suivante. La ligne n'est donc jamais vue entièrement remplie : on
    // vérifie seulement que la partie colorée progresse.
    const sungLength = () =>
      current.evaluate((paragraph) => (paragraph.querySelector(".lyric__sung")?.textContent ?? "").length);
    const before = await sungLength();
    await expect.poll(sungLength).toBeGreaterThan(before);
    await expect(page.locator(".lyrics-countdown")).toHaveCount(0);

    // 3. Ligne de silence : trois notes, puis décompte pendant les 3 dernières secondes.
    await expect(current).toHaveText("♪ ♪ ♪", { timeout: 10_000 });
    await shot("silence");
    const countdown = page.locator(".lyrics-countdown");
    await expect(countdown).toHaveText("● ● ●", { timeout: 30_000 });
    await shot("decompte");

    // Le décompte reste dans l'écran, sous les paroles, loin du bandeau et du QR code.
    const countdownBox = await boxOf(countdown);
    const lyricsBox = await boxOf(page.locator(".lyrics"));
    const bannerBox = await boxOf(page.locator(".screen-top-banner"));
    const qrBox = await boxOf(page.locator(".screen-qr"));
    expect(countdownBox.y, "décompte : bord haut").toBeGreaterThanOrEqual(0);
    expect(countdownBox.y + countdownBox.height, "décompte : bord bas").toBeLessThanOrEqual(viewport.height);
    expect(countdownBox.y, "décompte sous les paroles").toBeGreaterThanOrEqual(lyricsBox.y + lyricsBox.height - 1);
    expect(intersects(countdownBox, bannerBox), "décompte sous le bandeau").toBe(false);
    expect(intersects(countdownBox, qrBox), "décompte sur le QR code").toBe(false);

    await expect(countdown).toHaveText("● ●", { timeout: 5_000 });
    await expect(countdown).toHaveText("●", { timeout: 5_000 });

    // 4. Reprise : le décompte disparaît, la ligne démarre, ses mots se colorent un à un.
    await expect(current).toContainText("Reprise après un long passage instrumental", { timeout: 10_000 });
    await expect(countdown).toHaveCount(0);
    await expect.poll(async () => (await wordStates(current)).filter((word) => word.sung).length).toBeGreaterThanOrEqual(1);
    await shot("reprise");
    expectWholeWordsInOrder(await wordStates(current));

    // Les trois lignes restent entières, hors du bandeau et du QR code (sprint 1).
    const lines = page.locator(".lyric");
    await expect(lines).toHaveCount(3);
    for (const line of await lines.all()) {
      const name = (await line.getAttribute("class")) ?? "";
      const overflow = await line.evaluate((el) => ({
        width: el.scrollWidth - el.clientWidth,
        height: el.scrollHeight - el.clientHeight,
      }));
      // Tolérance de 3 px (1 px dans screen-lyrics) : une ligne découpée en un
      // élément par mot mesure jusqu'à 2 px de plus à l'arrondi en 1280x720,
      // sans rien rogner (`.lyric` ne masque pas son débordement) ; les bords
      // réels sont vérifiés juste après contre l'écran, le bandeau et le QR code.
      expect(overflow.width, `${name} : débordement horizontal`).toBeLessThanOrEqual(3);
      expect(overflow.height, `${name} : débordement vertical`).toBeLessThanOrEqual(3);
      const box = await boxOf(line);
      expect(box.y + box.height, `${name} : bord bas`).toBeLessThanOrEqual(viewport.height);
      expect(intersects(box, bannerBox), `${name} : sous le bandeau`).toBe(false);
      expect(intersects(box, qrBox), `${name} : sur le QR code`).toBe(false);
    }

    await context.close();
  });
}
