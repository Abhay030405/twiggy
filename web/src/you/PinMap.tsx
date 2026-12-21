"use client";
import type { Map as LeafletMap } from "leaflet";
import "leaflet/dist/leaflet.css";
import { useEffect, useRef, useState } from "react";
import { tiles } from "../lib/map";
import { Pin } from "../ui/icons";
import "../cart/map.css";

export type Spot = [number, number];

/** The pin stays in the middle and the map moves under it, by touch, mouse or arrow keys. */
export function PinMap({
  start,
  zoom,
  pick,
}: {
  start: Spot;
  zoom: number;
  pick: (spot: Spot) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const map = useRef<LeafletMap | null>(null);
  const chosen = useRef(pick);
  chosen.current = pick;
  const [note, setNote] = useState("");
  const [lat, lng] = start;
  useEffect(() => {
    let current = true;
    import("leaflet").then(({ default: L }) => {
      if (!current || !box.current) return;
      const made = L.map(box.current, { scrollWheelZoom: "center" });
      map.current = made;
      tiles(L).addTo(made);
      made.setView([lat, lng], zoom, { animate: false });
      // Only a move by the person counts as choosing, not the first view.
      made.on("moveend", () => {
        const c = made.getCenter();
        chosen.current([c.lat, c.lng]);
      });
    });
    return () => {
      current = false;
      map.current?.remove();
      map.current = null;
    };
  }, [lat, lng, zoom]);
  const locate = () => {
    setNote("Finding you…");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        setNote("");
        map.current?.setView([coords.latitude, coords.longitude], 17);
      },
      () => setNote("We couldn’t find you. Move the map instead."),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  };
  return (
    <aside className="authTable authMap" aria-label="Choose your building">
      <div className="pinBox">
        <div
          ref={box}
          className="mapBox"
          role="application"
          aria-label="Map. Use the arrow keys to move it under the pin."
        />
        <span className="pinMark" aria-hidden="true">
          📍
        </span>
      </div>
      <div className="slip">
        <p className="b">Move the map until the pin is on your building</p>
        <button type="button" className="btn line full" onClick={locate}>
          <Pin />
          Use my current location
        </button>
        {note && (
          <p className="sm soft" role="status">
            {note}
          </p>
        )}
      </div>
    </aside>
  );
}
