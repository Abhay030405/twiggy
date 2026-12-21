"use client";
import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { api, type Dish } from "../lib/api";
import { distinct, heat, inr, km, photo, photoRank, short } from "../lib/dish";
import { Search } from "../ui/icons";
import { AddOrStep, Allergens, Diet, Picture } from "../ui/parts";
import { PickingBar } from "./PickingBar";
import { calm, type Filters, noFilters, useTwiggy } from "./store";

type Found = { dishes: Dish[]; count: number; hidden_by_profile: number };
type Shown = Found & { plain: boolean; query: string };
const cuisines = [
  "South Indian",
  "North Indian",
  "Biryani",
  "Street Food",
  "Chinese",
  "Seafood",
  "Healthy",
  "Desserts",
];
const toggles = [
  ["price", "Under ₹300"],
  ["time", "30 min or less"],
  ["rated", "Rated 4.7+"],
  ["veg", "Vegetarian"],
] as const;
export const untouched = (f: Filters) =>
  !f.query.trim() && !f.cuisine && !Object.values(f.on).some(Boolean);

const search = (f: Filters, sort: Filters["sort"] = f.sort) =>
  api<Found>("tools/search_restaurants", {
    query: f.query.trim().slice(0, 80),
    cuisine: f.cuisine,
    sort_by: sort,
    limit: 50,
    ...(f.on.price && { max_price: 299 }),
    ...(f.on.time && { max_eta_minutes: 30 }),
    ...(f.on.rated && { min_dish_rating: 4.7 }),
    ...(f.on.veg && { diet: "veg" }),
  });

/** Results glide to their new places when filters or sorting change. */
function useFlip(key: unknown) {
  const grid = useRef<HTMLDivElement>(null);
  const before = useRef(new Map<string, DOMRect>());
  const cards = () =>
    [...(grid.current?.children ?? [])] as (HTMLElement & {
      dataset: { flip: string };
    })[];
  useLayoutEffect(() => {
    const old = before.current;
    if (!calm() && old.size)
      for (const card of cards()) {
        const from = old.get(card.dataset.flip);
        const to = card.getBoundingClientRect();
        if (!from)
          card.animate(
            [
              { opacity: 0, transform: "scale(.97)" },
              { opacity: 1, transform: "none" },
            ],
            { duration: 300, easing: "ease-out" },
          );
        else if (from.left !== to.left || from.top !== to.top)
          card.animate(
            [
              {
                transform: `translate(${from.left - to.left}px,${from.top - to.top}px)`,
              },
              { transform: "none" },
            ],
            { duration: 420, easing: "cubic-bezier(.2,.8,.2,1)" },
          );
      }
  }, [key]);
  return {
    grid,
    remember() {
      before.current = new Map(
        cards().map((c) => [c.dataset.flip, c.getBoundingClientRect()]),
      );
    },
  };
}

export function Browse() {
  const { state, filters, setFilters, kitchens, go, say, lead, setLead } = useTwiggy();
  const { city, diet, allergens } = state.profile;
  const [found, setFound] = useState<Shown | null>(null);
  const [everyone, showEveryone] = useState(false);
  const { grid, remember } = useFlip(found);
  const profile = [city, diet, ...allergens].join();
  const plain = untouched(filters);

  useEffect(() => {
    let current = true;
    const timer = setTimeout(
      () =>
        search(filters)
          .then((r) => {
            if (!current) return;
            remember();
            setFound({ ...r, plain, query: filters.query.trim() });
          })
          .catch((e) => current && say(e.message, true)),
      found ? 180 : 0,
    );
    return () => {
      current = false;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [filters, profile]);

  // The lead really is one of the 50 quickest dishes nearby.
  useEffect(() => {
    let current = true;
    search(noFilters, "eta")
      .then((r) => {
        const good = r.dishes.filter((d) => photo(d) && d.rating >= 4);
        good.sort((a, b) => photoRank(a) - photoRank(b) || a.eta - b.eta);
        if (current) setLead(good[0] ?? null);
      })
      .catch(() => {});
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [profile]);

  const change = (f: Partial<Filters>) => setFilters({ ...filters, ...f });
  const clear = () => setFilters({ ...noFilters, sort: filters.sort });
  let dishes = found?.dishes ?? [];
  if (found?.plain) {
    dishes = distinct(dishes).filter((d) => d.id !== lead?.id);
    // The opening spread leads with dishes we can show.
    if (filters.sort === "rating")
      dishes.sort((a, b) => Number(!photo(a)) - Number(!photo(b)));
    dishes = dishes.slice(0, 8);
  }
  const none = !!found && !found.count;
  return (
    <main className="main col enter" style={{ gap: 46 }}>
      <PickingBar />
      {plain && lead && <Lead dish={lead} />}

      <section className="col g16">
        <div className="search">
          <Search />
          <input
            aria-label="Search dishes and restaurants"
            placeholder="Search dosa, paneer, Sweet Corner…"
            maxLength={80}
            value={filters.query}
            onChange={(e) => change({ query: e.target.value })}
          />
          {!plain && (
            <button className="link" onClick={clear}>
              Clear
            </button>
          )}
        </div>
        <div className="tabs" role="group" aria-label="Cuisine">
          {["", ...cuisines].map((name) => (
            <button
              key={name}
              className={filters.cuisine === name ? "on" : ""}
              aria-pressed={filters.cuisine === name}
              onClick={() => change({ cuisine: name })}
            >
              {name || "Everything"}
            </button>
          ))}
        </div>
        <div className="row wrap between">
          <div className="row wrap g8">
            {toggles.map(([key, name]) => (
              <button
                key={key}
                className={"tog" + (filters.on[key] ? " on" : "")}
                aria-pressed={!!filters.on[key]}
                onClick={() =>
                  change({ on: { ...filters.on, [key]: !filters.on[key] } })
                }
              >
                {name}
              </button>
            ))}
          </div>
          <label className="row g4">
            <span className="soft">Sort by</span>
            <select
              className="bare"
              value={filters.sort}
              onChange={(e) =>
                change({ sort: e.target.value as Filters["sort"] })
              }
            >
              <option value="rating">Top rated</option>
              <option value="price">Lowest price</option>
              <option value="eta">Fastest</option>
            </select>
          </label>
        </div>
      </section>

      <section className="col g24" style={{ minHeight: 320 }}>
        <div className="row between base wrap">
          <h2 className="d2" aria-live="polite">
            {!found || found.plain
              ? "Good right now"
              : none
                ? "Nothing matches all of that"
                : `${found.count} ${found.count === 1 ? "dish" : "dishes"}`}
          </h2>
          <p className="soft">
            {[
              // Say so when only the kitchen's name matched, not its food.
              !!found?.query &&
                !none &&
                !found.dishes.some((d) =>
                  d.name.toLowerCase().includes(found.query.toLowerCase()),
                ) &&
                `No dish by that name nearby. These kitchens match “${found.query}”`,
              found &&
                !found.plain &&
                found.count > found.dishes.length &&
                `Showing the first ${found.dishes.length}`,
              !!found?.hidden_by_profile &&
                `${found.hidden_by_profile} hidden by your preferences`,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
        </div>
        <div className="grid" ref={grid}>
          {dishes.map((d) => (
            <Card key={d.id} dish={d} />
          ))}
        </div>
        {none && (
          <div
            className="col g16"
            style={{ maxWidth: 560, padding: "20px 0" }}
          >
            <p className="soft">
              Your exclusions stay on. Try loosening the price or time, or ask
              Genie which one is in the way.
            </p>
            <div className="row wrap">
              <button className="btn" onClick={clear}>
                Clear filters
              </button>
              <button className="btn line" onClick={() => go("genie")}>
                Ask Genie
              </button>
            </div>
          </div>
        )}
      </section>

      <section className="col g16">
        <h2 className="d2">Kitchens near you</h2>
        <ul className="rlist">
          {(everyone ? kitchens : kitchens.slice(0, 7)).map((k) => (
            <li key={k.id}>
              <button className="rrow" onClick={() => go("kitchen", k.id)}>
                <span className="d3">{k.name}</span>
                <span className="soft">{k.cuisine}</span>
                <span className="star num">★ {k.rating.toFixed(1)}</span>
                <span className="soft num">{km(k.distance_km)}</span>
                <span className={"b sm" + (k.is_open ? " hide-s" : "")}>
                  {k.is_open ? "Open" : "Closed"}
                </span>
              </button>
            </li>
          ))}
        </ul>
        {!everyone && kitchens.length > 7 && (
          <button
            className="link"
            style={{ width: "max-content" }}
            onClick={() => showEveryone(true)}
          >
            Show all {kitchens.length} kitchens
          </button>
        )}
      </section>
    </main>
  );
}

function Lead({ dish }: { dish: Dish }) {
  const { openSheet, quantity, step } = useTwiggy();
  const count = quantity(dish.id);
  return (
    <section className="lead-dish food" style={{ display: "grid" }}>
      <button
        className="plain"
        aria-label={"See details for " + dish.name}
        onClick={() => openSheet(dish)}
      >
        <Picture dish={dish} alt={dish.name} />
      </button>
      <div className="col g16">
        <h1 className="d1">{short(dish)}</h1>
        <p className="lead">
          From {dish.restaurant}, {km(dish.distance_km)} away. One of the quickest
          dishes near you right now.
        </p>
        <div className="meta">
          <Diet dish={dish} />
          <span className="star num">★ {dish.rating.toFixed(1)}</span>
          <span className="num">{dish.eta} min</span>
          <span>{heat(dish)}</span>
        </div>
        <Allergens dish={dish} />
        <div className="row g16">
          <strong className="d3 num">{inr(dish.price)}</strong>
          <button
            className="btn"
            onClick={(e) => step(dish, 1, e.currentTarget)}
          >
            {count ? `In your bag (${count})` : "Add to bag"}
          </button>
        </div>
      </div>
    </section>
  );
}

function Card({ dish }: { dish: Dish }) {
  const { openSheet } = useTwiggy();
  return (
    <article className="food" data-flip={dish.id}>
      <button
        className="plain"
        aria-label={"See details for " + dish.name}
        onClick={() => openSheet(dish)}
      >
        <Picture dish={dish} />
      </button>
      <div className="col g4">
        <h3 className="t1">{dish.name}</h3>
        <p className="sm soft">{dish.restaurant}</p>
        <div className="meta">
          <Diet dish={dish} />
          <span className="star num">★ {dish.rating.toFixed(1)}</span>
          <span className="num">{dish.eta} min</span>
        </div>
        <Allergens dish={dish} />
        <div className="row between" style={{ paddingTop: 6 }}>
          <strong className="t1 num">{inr(dish.price)}</strong>
          <AddOrStep dish={dish} />
        </div>
      </div>
    </article>
  );
}
