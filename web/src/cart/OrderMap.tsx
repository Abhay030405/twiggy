"use client";
import type { Map as LeafletMap, Marker } from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";
import { api, type Route } from "../lib/api";
import { useNow, useTwiggy } from "../order/store";
import "./map.css";

/** How far along the road the simulated rider is, from 0 to 1. */
function progress(r: Route, now: number) {
  return Math.min(1, Math.max(0, (now - r.leaves) / (r.arrives - r.leaves)));
}
const between = (r: Route, t: number): [number, number] => [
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
  const map = useRef<LeafletMap | null>(null);
  const riders = useRef<Record<string, Marker>>({});
  const [routes, setRoutes] = useState<Route[]>([]);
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
    if (!routes.length || !box.current) return;
    let made: LeafletMap | null = null;
    let current = true;
    import("leaflet").then(({ default: L }) => {
      if (!current || !box.current) return;
      const pin = (kind: string, text: string) =>
        L.divIcon({
          className: "mapPin " + kind,
          html: `<span>${text}</span>`,
          iconSize: [38, 38],
        });
      made = L.map(box.current, { scrollWheelZoom: false });
      map.current = made;
      L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 18,
        attribution:
          '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors',
        referrerPolicy: "strict-origin-when-cross-origin",
      }).addTo(made);
      riders.current = {};
      for (const r of routes) {
        L.marker(r.kitchen, {
          icon: pin("shop", "🍳"),
          title: r.restaurant,
          alt: r.restaurant,
        }).addTo(made);
        if (r.cancelled) continue;
        L.polyline([r.kitchen, r.home], {
          color: "#c23b1e",
          weight: 4,
          dashArray: "2 9",
        }).addTo(made);
        riders.current[r.order_id] = L.marker(
          between(r, progress(r, Date.now() / 1000)),
          {
            icon: pin("rider", "🛵"),
            title: "Rider from " + r.restaurant,
            alt: "Rider from " + r.restaurant,
            zIndexOffset: 500,
          },
        ).addTo(made);
      }
      L.marker(routes[0].home, {
        icon: pin("home", "🏠"),
        title: "Your address",
        alt: "Your address",
      }).addTo(made);
      made.fitBounds(
        L.latLngBounds([routes[0].home, ...routes.map((r) => r.kitchen)]),
        { padding: [44, 44], animate: false },
      );
    });
    return () => {
      current = false;
      made?.remove();
      map.current = null;
      riders.current = {};
    };
  }, [routes]);

  useEffect(() => {
    for (const r of routes)
      riders.current[r.order_id]?.setLatLng(between(r, progress(r, now)));
  }, [now, routes]);

  if (!routes.length) return null;
  return (
    <section className="orderMap" aria-label="Delivery map">
      <div ref={box} className="mapBox" />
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
