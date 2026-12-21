"use client";
import type { Map, Marker } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";
import { api, type Route } from "../lib/api";
import { drawMap, flip, type Spot } from "../lib/map";
import { useNow, useTwiggy } from "../order/store";
import "./map.css";

/** How far along the road the simulated rider is, from 0 to 1. */
function progress(r: Route, now: number) {
  return Math.min(1, Math.max(0, (now - r.leaves) / (r.arrives - r.leaves)));
}
const between = (r: Route, t: number): Spot => [
  r.kitchen[0] + (r.home[0] - r.kitchen[0]) * t,
  r.kitchen[1] + (r.home[1] - r.kitchen[1]) * t,
];
function where(r: Route, now: number) {
  if (r.cancelled) return "Cancelled";
  const t = progress(r, now);
  if (t >= 1) return "Delivered";
  if (now < r.leaves) return "Rider waiting at the kitchen";
  return `Rider about ${((1 - t) * r.distance_km).toFixed(1)} km away`;
}

/** Every delivery from one checkout on one map. */
export function OrderMap({ ids }: { ids: string[] }) {
  const { state, updates } = useTwiggy();
  const now = useNow(1000);
  const box = useRef<HTMLDivElement>(null);
  const riders = useRef<Record<string, Marker>>({});
  const [routes, setRoutes] = useState<Route[]>([]);
  const [note, setNote] = useState("");
  const key = ids.join();
  // A cancellation takes the rider off the map.
  const stage = ids
    .map(
      (id) =>
        state.orders?.find((o) => o.order_id === id)?.status ??
        updates[id]?.status,
    )
    .join();
  useEffect(() => {
    let current = true;
    Promise.all(
      key
        .split(",")
        .map((id) => api<Route>("orders/" + encodeURIComponent(id) + "/map")),
    )
      .then((found) => current && setRoutes(found))
      .catch(() => {});
    return () => {
      current = false;
    };
  }, [key, stage]);

  useEffect(() => {
    const node = box.current;
    if (!routes.length || !node) return;
    let made: Map | null = null;
    setNote("");
    let current = true;
    const spots = [routes[0].home, ...routes.map((r) => r.kitchen)];
    const lats = spots.map((s) => s[0]);
    const lngs = spots.map((s) => s[1]);
    drawMap(
      node,
      "Streets between the kitchens and your address",
      {
        bounds: [
          [Math.min(...lngs), Math.min(...lats)],
          [Math.max(...lngs), Math.max(...lats)],
        ],
        fitBoundsOptions: {
          // Room for the pins, and for the map credit along the bottom.
          padding: { top: 48, bottom: 84, left: 64, right: 48 },
          maxZoom: 16,
        },
        pitch: 40,
        // Scrolling the page past the map must not zoom it.
        cooperativeGestures: true,
      },
      () => current,
      setNote,
    ).then((drawn) => {
      if (!current || !drawn) return;
      const map = (made = drawn.map);
      const pin = (kind: string, text: string, title: string, at: Spot) => {
        const element = document.createElement("div");
        element.className = "mapPin " + kind;
        element.textContent = text;
        element.title = title;
        element.setAttribute("role", "img");
        element.setAttribute("aria-label", title);
        return new drawn.lib.Marker({ element }).setLngLat(flip(at)).addTo(map);
      };
      riders.current = {};
      const live = routes.filter((r) => !r.cancelled);
      for (const r of routes) pin("shop", "🍳", r.restaurant, r.kitchen);
      pin("home", "🏠", "Your address", routes[0].home);
      for (const r of live)
        riders.current[r.order_id] = pin(
          "rider",
          "🛵",
          "Rider from " + r.restaurant,
          between(r, progress(r, Date.now() / 1000)),
        );
      map.once("load", () => {
        map.addSource("trips", {
          type: "geojson",
          data: {
            type: "Feature",
            properties: {},
            geometry: {
              type: "MultiLineString",
              coordinates: live.map((r) => [flip(r.kitchen), flip(r.home)]),
            },
          },
        });
        map.addLayer({
          id: "trips",
          type: "line",
          source: "trips",
          layout: { "line-cap": "round" },
          paint: {
            "line-color": "#bf3b1d",
            "line-width": 4,
            "line-dasharray": [0.1, 2],
          },
        });
      });
    });
    return () => {
      current = false;
      made?.remove();
      riders.current = {};
    };
  }, [routes]);

  useEffect(() => {
    for (const r of routes)
      riders.current[r.order_id]?.setLngLat(flip(between(r, progress(r, now))));
  }, [now, routes]);

  if (!routes.length) return null;
  return (
    <section className="orderMap" aria-label="Delivery map">
      <div ref={box} className="mapBox" />
      {note && <p role="status">{note}</p>}
      <ul>
        {routes.map((r) => (
          <li key={r.order_id}>
            <b>{r.restaurant}</b>
            <span>{where(r, now)}</span>
          </li>
        ))}
      </ul>
      <p className="sm soft">
        Simulated rider on a straight line, not a real route.
      </p>
    </section>
  );
}
