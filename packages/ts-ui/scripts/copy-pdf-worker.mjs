#!/usr/bin/env node
// Copies the pdf.js worker into the calling app's `public/` folder so it is served at
// `/pdf.worker.min.mjs` (the PdfViewer default `workerSrc`). Serving the prebuilt worker as a
// static asset is the most robust Next.js setup: it avoids bundling the (ESM, top-level-await)
// worker through webpack/terser. Run from the app directory: `node ../../packages/ts-ui/scripts/copy-pdf-worker.mjs`.
import { createRequire } from "node:module";
import { copyFileSync, mkdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(join(here, "..", "package.json"));
const pkgJson = require.resolve("pdfjs-dist/package.json");
const src = join(dirname(pkgJson), "build", "pdf.worker.min.mjs");
const outDir = resolve(process.cwd(), "public");
mkdirSync(outDir, { recursive: true });
const dest = join(outDir, "pdf.worker.min.mjs");
copyFileSync(src, dest);
console.log(`[copy-pdf-worker] ${src} -> ${dest}`);
