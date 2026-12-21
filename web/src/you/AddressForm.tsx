"use client";
import { type FormEvent, type ReactNode, useState } from "react";
import { api, ApiError } from "../lib/api";
import { useTwiggy } from "../order/store";
import { Note } from "../ui/parts";
import type { Spot } from "../lib/map";
import { PinMap } from "./PinMap";
import { Split } from "./Split";
import { cities } from "./choices";

// City centres, used only as the first view of the map.
const centres: Record<string, Spot> = {
  Bengaluru: [12.968, 77.587],
  Mumbai: [19.059, 72.878],
  Delhi: [28.622, 77.215],
  Hyderabad: [17.389, 78.48],
  Chennai: [13.069, 80.275],
  Pune: [18.512, 73.874],
};

export function AddressForm({
  saved,
  children,
}: {
  saved: () => void;
  children: ReactNode;
}) {
  const { state, load, say } = useTwiggy();
  const old = state.address;
  const [city, setCity] = useState(old?.city ?? state.profile.city);
  const here = old?.city === city ? old : null;
  const [spot, setSpot] = useState<Spot | null>(
    old ? [old.lat, old.lng] : null,
  );
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    if (!spot)
      return setError("Move the map until the pin is on your building.");
    const fields = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await api(
        "address",
        {
          city,
          line: fields.get("line"),
          area: fields.get("area"),
          pincode: fields.get("pincode"),
          lat: spot[0],
          lng: spot[1],
        },
        "PUT",
      );
      await load();
      say("Address saved.");
      saved();
    } catch (e) {
      setError((e as ApiError).message);
      setBusy(false);
    }
  }
  return (
    <Split
      panel={
        <PinMap
          key={city}
          start={
            here ? [here.lat, here.lng] : (centres[city] ?? centres.Bengaluru)
          }
          zoom={here ? 16 : 12}
          pick={(spot) => {
            setSpot(spot);
            setError("");
          }}
        />
      }
    >
      {children}
      <form className="form" onSubmit={submit}>
        {city !== state.profile.city && !!state.cart.lines.length && (
          <Note tone="warn">
            Saving an address in {city} empties your bag, because those kitchens
            won’t reach you.
          </Note>
        )}
        <label>
          Flat, house or building
          <input
            className="field"
            name="line"
            required
            minLength={2}
            maxLength={120}
            autoComplete="address-line1"
            defaultValue={old?.line}
          />
        </label>
        <label>
          Area or street
          <input
            className="field"
            name="area"
            required
            minLength={2}
            maxLength={80}
            autoComplete="address-line2"
            defaultValue={old?.area}
          />
        </label>
        <div className="pair">
          <label>
            City
            <select
              value={city}
              onChange={(e) => {
                setCity(e.target.value);
                setSpot(null);
              }}
            >
              {cities.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <label>
            PIN code
            <input
              className="field"
              name="pincode"
              required
              inputMode="numeric"
              pattern="[1-9][0-9]{5}"
              maxLength={6}
              title="6 digits, such as 560038"
              autoComplete="postal-code"
              defaultValue={old?.pincode}
            />
          </label>
        </div>
        {error && (
          <div role="alert">
            <Note tone="red">{error}</Note>
          </div>
        )}
        <button className="btn big" disabled={busy}>
          Save address
        </button>
      </form>
    </Split>
  );
}
