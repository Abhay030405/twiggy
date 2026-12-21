// The map draws in a background worker, which must be served as its own file.
import { copyFileSync, mkdirSync } from "node:fs";

const from = new URL("../node_modules/maplibre-gl/dist/", import.meta.url);
const to = new URL("../public/map/", import.meta.url);
mkdirSync(to, { recursive: true });
for (const name of ["maplibre-gl-worker.mjs", "maplibre-gl-shared.mjs"])
  copyFileSync(new URL(name, from), new URL(name, to));
