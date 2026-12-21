"use client";
import { useState } from "react";
import { api, type Profile } from "../lib/api";
import { inr } from "../lib/dish";
import { useTwiggy } from "../order/store";
import { Note, YouTabs } from "../ui/parts";

const cities = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const diets = [
  ["nonveg", "Everything"],
  ["veg", "Vegetarian"],
  ["jain", "Jain"],
  ["eggetarian", "Eggetarian"],
];
const exclusions = [
  ["peanut", "Peanut"],
  ["tree_nut", "Tree nut"],
  ["dairy", "Dairy"],
  ["gluten", "Gluten"],
  ["egg", "Egg"],
  ["soy", "Soy"],
  ["shellfish", "Shellfish"],
  ["fish", "Fish"],
];

export function Prefs() {
  const { state, run, load, say, go } = useTwiggy();
  const { city, diet, allergens, budget } = state.profile;
  const [form, setForm] = useState({ city, diet, allergens, budget });
  const [busy, setBusy] = useState(false);
  const change = (f: Partial<Profile>) => setForm({ ...form, ...f });
  async function save(next: typeof form, message: string, leave: boolean) {
    setBusy(true);
    const done = await run(async () => {
      await api("profile", next, "PATCH");
      await load();
      return true;
    });
    setBusy(false);
    if (!done) return;
    setForm(next);
    say(message);
    if (leave) go("browse");
  }
  return (
    <main
      className="page enter col g24"
      style={{ maxWidth: 940, width: "100%" }}
    >
      <YouTabs />
      <div className="col g8" style={{ paddingBottom: 14 }}>
        <h1 className="d1">What Genie remembers</h1>
        <p className="lead">
          These apply everywhere, in Browse and in Genie. Change or remove any of
          them.
        </p>
      </div>
      <div className="col">
        <section className="set">
          <h2 className="t1">Delivering to</h2>
          <label className="col g8">
            <select
              aria-label="City"
              value={form.city}
              onChange={(e) => change({ city: e.target.value })}
            >
              {cities.map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
            <span className="sm soft">
              Changing city empties your bag, because those kitchens won’t reach
              you.
            </span>
          </label>
        </section>
        <section className="set">
          <h2 className="t1">How you eat</h2>
          <div className="row wrap g8">
            {diets.map(([value, name]) => (
              <button
                key={value}
                className={"tog" + (form.diet === value ? " on" : "")}
                aria-pressed={form.diet === value}
                onClick={() => change({ diet: value })}
              >
                {name}
              </button>
            ))}
          </div>
        </section>
        <section className="set">
          <h2 className="t1">Never show me</h2>
          <div className="col g16">
            <div className="row wrap g8">
              {exclusions.map(([value, name]) => {
                const on = form.allergens.includes(value);
                return (
                  <button
                    key={value}
                    className={"tog" + (on ? " on" : "")}
                    aria-pressed={on}
                    onClick={() =>
                      change({
                        allergens: on
                          ? form.allergens.filter((a) => a !== value)
                          : [...form.allergens, value],
                      })
                    }
                  >
                    {name}
                  </button>
                );
              })}
            </div>
            <Note tone="warn">
              We can only filter what kitchens list. A dish with no allergens
              listed may still contain one, so ask the kitchen if it matters.
            </Note>
          </div>
        </section>
        <section className="set">
          <h2 className="t1">Usual budget</h2>
          <div className="col g4">
            <p className="d3 num">{inr(form.budget)} an order</p>
            <input
              type="range"
              min={100}
              max={2000}
              step={50}
              value={form.budget}
              aria-label="Usual budget in rupees"
              onChange={(e) => change({ budget: +e.target.value })}
            />
            <p className="sm soft">
              We’ll tell you when a bag goes over. It never blocks an order.
            </p>
          </div>
        </section>
      </div>
      <div className="row wrap">
        <button
          className="btn big"
          disabled={busy}
          onClick={() => save(form, "Saved. Browse and Genie both use these.", true)}
        >
          Save preferences
        </button>
        <button
          className="link red"
          disabled={busy}
          onClick={() =>
            save(
              { city, diet: "nonveg", allergens: [], budget: 800 },
              "Forgotten. Nothing is being left out now.",
              false,
            )
          }
        >
          Forget everything
        </button>
      </div>
    </main>
  );
}
