# Image de la recette : même version de Playwright que @playwright/test dans
# package.json (navigateurs déjà installés dans l'image officielle).
FROM mcr.microsoft.com/playwright:v1.65.1-noble
WORKDIR /e2e
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY playwright.config.ts ./
COPY tests ./tests
CMD ["npx", "playwright", "test"]
