import type { Map, MapOptions, StyleSpecification } from "maplibre-gl";

export type Spot = [lat: number, lng: number];
/** Twiggy says latitude first. MapLibre says longitude first. */
export const flip = ([lat, lng]: Spot): [number, number] => [lng, lat];

const STREETS = "https://tiles.openfreemap.org/styles/liberty";

/** Street colours from the site's palette. The first match wins. */
const paints: [RegExp, string][] = [
  [/^background/, "#f7f1e3"],
  [/residential/, "#f3ebda"],
  [/wood/, "#c9d9b6"],
  [/park|grass|pitch|track$|cemetery/, "#dbe6cb"],
  [/hospital/, "#f8e4da"],
  [/school/, "#f3e7c4"],
  [/^water/, "#b5d2d0"],
  [/motorway.*casing/, "#d59f52"],
  [/motorway/, "#f2c879"],
  [/casing/, "#ddd0b9"],
  [/(trunk|secondary|road_link|bridge_link|tunnel_link)/, "#fbe7bd"],
  [/rail/, "#cfc3b1"],
  [/^(road|bridge|tunnel)/, "#fffdf8"],
  [/^building/, "#e7dac4"],
];

function recolour(style: StyleSpecification): StyleSpecification {
  for (const layer of style.layers) {
    const paint = (layer.paint ??= {}) as Record<string, unknown>;
    if (layer.type === "symbol") {
      if ("text-color" in paint && !layer.id.startsWith("water")) {
        paint["text-color"] = "#4a3f36";
        paint["text-halo-color"] = "#fffdf8";
      }
      // MapLibre can't shape Indian scripts yet, so use the English names.
      if (JSON.stringify(layer.layout?.["text-field"] ?? "").includes("name"))
        layer.layout!["text-field"] = [
          "coalesce",
          ["get", "name:en"],
          ["get", "name:latin"],
          ["get", "name"],
        ];
      continue;
    }
    const colour = paints.find(([id]) => id.test(layer.id))?.[1];
    const key = layer.type + "-color";
    if (colour && key in paint) paint[key] = colour;
  }
  // World-scale shading, which only shows far beyond a city.
  style.layers = style.layers.filter((l) => l.type !== "raster");
  return style;
}

/** A street map in the site's colours. `failed` hears why there isn't one. */
export async function drawMap(
  container: HTMLElement,
  label: string,
  options: Partial<MapOptions>,
  wanted: () => boolean,
  failed: (why: string) => void,
): Promise<{ map: Map; lib: typeof import("maplibre-gl") } | null> {
  let lib: typeof import("maplibre-gl");
  try {
    lib = await import("maplibre-gl");
  } catch {
    // Usually a page left open while the site was updated.
    if (wanted()) failed("The map didn’t load. Refresh the page to see it.");
    return null;
  }
  if (!wanted()) return null;
  lib.setWorkerUrl("/map/maplibre-gl-worker.mjs");
  try {
    const map = new lib.Map({
      container,
      maxZoom: 19,
      locale: { "Map.Title": label },
      // The map service asks to see which site is calling, never the page.
      transformRequest: (url) => ({
        url,
        referrerPolicy: "strict-origin-when-cross-origin",
      }),
      ...options,
    });
    map.addControl(
      new lib.NavigationControl({ visualizePitch: true }),
      "top-left",
    );
    map.setStyle(STREETS, { transformStyle: (_, next) => recolour(next) });
    map.once("load", () => (container.dataset.ready = "yes"));
    map.on("error", () => {
      if (!map.style?.loaded() && wanted())
        failed("The streets didn’t load. Check your internet connection.");
    });
    return { map, lib };
  } catch {
    container.replaceChildren();
    failed("The map can’t be shown in this browser.");
    return null;
  }
}
