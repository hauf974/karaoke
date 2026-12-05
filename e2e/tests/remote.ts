import { Page, expect } from "@playwright/test";

// Aides communes aux recettes de la télécommande.

/** Les deux téléphones de la recette (section 8). */
export const PROFILES = [
  { width: 360, height: 640 },
  { width: 390, height: 844 },
];

/** La page elle-même ne défile jamais, même forcée. */
export async function expectNoPageScroll(page: Page) {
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
export async function expectTabBarInView(page: Page, viewport: { height: number }) {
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
