// Recopie le processeur SoundTouch pré-bundlé (73 ko, aucun `import`) dans
// public/assets, servi par le montage /assets du backend en production et
// par Vite en développement. Le fichier copié est ignoré par git : il est
// régénéré ici avant `dev` et avant `build`, jamais commité.
//
// Pourquoi une copie plutôt qu'un import direct : backend/app/main.py ne
// monte en statique que /assets, et son catch-all SPA renvoie du HTML pour
// tout le reste. Un fichier posé ailleurs reviendrait avec le mauvais type
// MIME et `audioWorklet.addModule` échouerait, seulement en production.
import { copyFileSync, mkdirSync } from "node:fs";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
const source = require.resolve("@soundtouchjs/audio-worklet/processor");
mkdirSync("public/assets", { recursive: true });
copyFileSync(source, "public/assets/soundtouch-processor.js");
console.log(`worklet copié depuis ${source}`);
