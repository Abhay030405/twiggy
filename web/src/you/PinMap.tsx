"use client";
import type { Map } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { useEffect, useRef, useState } from "react";
import { drawMap, type Spot } from "../lib/map";
import { Pin } from "../ui/icons";
import "../cart/map.css";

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
  const map = useRef<Map | null>(null);
  const chosen = useRef(pick);
  chosen.current = pick;
  const [note, setNote] = useState("");
  const [lat, lng] = start;
  useEffect(() => {
    let current = true;
    const node = box.current;
    if (!node) return;
    drawMap(
      node,
      "Map. Use the arrow keys to move it under the pin.",
      { center: [lng, lat], zoom, scrollZoom: { around: "center" } },
      () => current,
    ).then((drawn) => {
      if (!current) return;
      if (!drawn)
        return setNote("The map can’t be shown here. Use your location instead.");
      const made = (map.current = drawn.map);
      made.touchZoomRotate.enable({ around: "center" });
      // Only a move by the person counts as choosing, not a resized window.
      let last = made.getCenter();
      made.on("moveend", () => {
        const c = made.getCenter();
        if (c.distanceTo(last) < 0.5) return;
        last = c;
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
        chosen.current([coords.latitude, coords.longitude]);
        setNote(map.current ? "" : "We’ll use your current location.");
        map.current?.flyTo({
          center: [coords.longitude, coords.latitude],
          zoom: 17,
          maxDuration: 2500,
        });
      },
      () => setNote("We couldn’t find you. Move the map instead."),
      { enableHighAccuracy: true, timeout: 10000 },
    );
  };
  return (
    <aside className="authTable authMap" aria-label="Choose your building">
      <div className="pinBox">
        <div ref={box} className="mapBox" />
        <svg className="pinMark" viewBox="0 0 36 48" aria-hidden="true">
          <path d="M18 47C12 37 2 29 2 18a16 16 0 0 1 32 0c0 11-10 19-16 29Z" />
          <circle cx="18" cy="18" r="6" />
        </svg>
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
