"use client";
import { useEffect, useState } from "react";
import { api, type Dish, type Kitchen as Venue } from "../lib/api";
import { heat, inr, km, photo, photoRank } from "../lib/dish";
import { AddOrStep, Allergens, Diet, Note, Picture } from "../ui/parts";
import { PickingBar } from "./PickingBar";
import { useTwiggy } from "./store";

type Menu = Venue & {
  dishes: (Dish & { safe_for_you: boolean; reasons: string[] })[];
};

/** “10:00-23:00” as people say it. */
function hours(range: string) {
  return range
    .split("-")
    .map((t) => {
      const [h, m] = t.split(":").map(Number);
      return `${h % 12 || 12}${m ? ":" + String(m).padStart(2, "0") : ""} ${h % 24 < 12 ? "am" : "pm"}`;
    })
    .join(" to ");
}

export function Kitchen({ id }: { id: string }) {
  const { state, picking, openSheet, go } = useTwiggy();
  const [menu, setMenu] = useState<Menu | null>(null);
  const [failed, fail] = useState("");
  const { city, diet, allergens } = state.profile;
  const profile = [city, diet, ...allergens].join();
  useEffect(() => {
    let current = true;
    api<Menu>(`restaurants/${encodeURIComponent(id)}/menu`)
      .then((r) => current && setMenu(r))
      .catch((e) => current && fail(e.message));
    return () => {
      current = false;
    };
  }, [id, profile]);

  const back = (
    <button
      className="link"
      style={{ width: "max-content" }}
      onClick={() => go("browse")}
    >
      Back to browsing
    </button>
  );
  if (!menu)
    return (
      <main className="page enter col g32" style={{ width: "100%" }}>
        {back}
        <p className="lead" role="status">
          {failed || "Opening the menu…"}
        </p>
      </main>
    );
  const away = menu.dishes.some((d) => d.reasons.includes("OUTSIDE_CITY"));
  const orderable = menu.is_open && !away;
  const shown = orderable
    ? menu.dishes.filter((d) => d.safe_for_you)
    : menu.dishes;
  const hidden = menu.dishes.length - shown.length;
  const face = [...menu.dishes].sort(
    (a, b) => photoRank(a) - photoRank(b) || b.rating - a.rating,
  )[0];
  const { lines, total } = state.cart;
  return (
    <main className="page enter col g32" style={{ width: "100%" }}>
      <PickingBar />
      {back}
      <div className="lead-dish" style={{ alignItems: "center" }}>
        <div className="col g16">
          <h1 className="d1">{menu.name}</h1>
          <p className="lead">
            {menu.cuisine} · {km(menu.distance_km)} away · open{" "}
            {hours(menu.open_hours)}
          </p>
          <p className="row wrap">
            <span className="star t1 num">★ {menu.rating.toFixed(1)}</span>
            <span className={orderable ? "stage" : "stage red"}>
              {away ? "Not in your city" : menu.is_open ? "Open now" : "Closed now"}
            </span>
          </p>
          <div style={{ maxWidth: 460 }}>
            <Note>
              Dishes from here arrive together. Add another kitchen and it
              delivers separately.
            </Note>
          </div>
        </div>
        {photo(face) ? (
          <div className="ph" style={{ height: 300 }}>
            <img src={photo(face)!} alt={face.name} />
          </div>
        ) : (
          <div className="ph noph" style={{ height: 300, fontSize: 38 }}>
            {menu.cuisine}
          </div>
        )}
      </div>
      <ul className="menu">
        {shown.map((d) => (
          <li key={d.id}>
            <Picture dish={d} />
            <div className="col g4">
              <button className="t1" onClick={() => openSheet(d)}>
                {d.name}
              </button>
              <div className="meta">
                <Diet dish={d} />
                <span>{heat(d)}</span>
                <span className="star num">★ {d.rating.toFixed(1)}</span>
                <span className="num">{d.eta} min</span>
              </div>
              <Allergens dish={d} />
            </div>
            <div className="row act g16">
              <strong className="t1 num">{inr(d.price)}</strong>
              {orderable && <AddOrStep dish={d} />}
            </div>
          </li>
        ))}
      </ul>
      {hidden > 0 && (
        <p className="soft">
          {hidden} {hidden === 1 ? "dish is" : "dishes are"} hidden by your
          preferences.
        </p>
      )}
      {!!lines.length && !picking && (
        <button
          className="btn big"
          style={{ alignSelf: "flex-start" }}
          onClick={() => go("checkout")}
        >
          Review order · {inr(total)}
        </button>
      )}
    </main>
  );
}
