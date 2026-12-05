import { defineConfig } from "@playwright/test";

// Recette lancée dans le conteneur `e2e` de compose.e2e.yml : l'application
// tourne dans le conteneur `web` voisin, sur le réseau privé du projet.
export default defineConfig({
  testDir: "./tests",
  outputDir: "./artifacts/test-results",
  // Les scénarios pilotent une seule soirée partagée : jamais en parallèle.
  workers: 1,
  fullyParallel: false,
  reporter: [["list"], ["html", { outputFolder: "./artifacts/report", open: "never" }]],
  use: {
    baseURL: process.env.BASE_URL ?? "http://web:8000",
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
  },
});
