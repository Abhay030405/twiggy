import type * as Leaflet from "leaflet";

/** Street images. They need a referer, which the site otherwise withholds. */
export const tiles = (L: typeof Leaflet) =>
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
    maxZoom: 18,
    attribution:
      '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
    referrerPolicy: "strict-origin-when-cross-origin",
  });
