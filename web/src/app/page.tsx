"use client";
import { useEffect, useState, useRef } from "react";
import { Group, type GroupState } from "../group/Group";

type Dish = {
  id: string;
  name: string;
  restaurant: string;
  restaurant_id: string;
  veg_type: string;
  price: number;
  eta: number;
  rating: number;
  quantity: number;
  allergens: string[];
};
type Profile = {
  city: string;
  diet: string;
  allergens: string[];
  budget: number;
};
type Basket = {
  lines: Dish[];
  total: number;
  eta: number;
  over_budget: boolean;
};
type State = {
  profile: Profile;
  cart: Basket;
  quote: null | {
    confirmation_id: string;
    first_yes?: string;
    expires_at: number;
  };
  order: null | { status: string; order_id: string; total: number };
  group: GroupState | null;
};
type Message = {
  user: string;
  message: string;
  trace?: { tool: string; ms: number }[];
};
const initial: Profile = {
  city: "Bengaluru",
  diet: "nonveg",
  allergens: [],
  budget: 500,
};
const cities = ["Bengaluru", "Mumbai", "Pune", "Hyderabad", "Delhi", "Chennai"];
const choices = [
  "All dishes",
  "South Indian",
  "Biryani",
  "Chinese",
  "Desserts",
  "Healthy",
  "Street Food",
  "North Indian",
  "Seafood",
];
const errors: Record<string, string> = {
  DIFFERENT_RESTAURANT:
    "Finish or clear your cart before switching restaurants.",
  CART_CHANGED: "Your cart changed. Review a fresh quote.",
  TOO_LATE: "Preparation has started. Cancellation is closed.",
  OVER_LIMIT: "This would exceed your requested limit.",
  GROUP_LOCKED: "The host has locked this group order.",
  DIFFERENT_CITY: "This group is ordering in another city.",
  PREVIEW_EXPIRED: "This quote expired. Review a fresh one.",
};

async function api(path: string, body?: object, method = "POST") {
  const response = await fetch(
    "/api/" + path,
    body
      ? {
          method,
          headers: { "Content-Type": "application/json", "X-Twiggy": "web" },
          body: JSON.stringify(body),
        }
      : { cache: "no-store" },
  );
  const data = await response.json();
  if (!response.ok)
    throw Error(
      response.status === 401
        ? "session"
        : String(data.detail || "Could not connect"),
    );
  if (data.code)
    throw Error(errors[data.code] || data.code.replaceAll("_", " "));
  return data;
}

function Bowl() {
  return (
    <svg viewBox="0 0 300 200" className="bowl" aria-hidden="true">
      <ellipse cx="150" cy="181" rx="92" ry="10" fill="#32150a" opacity=".15" />
      <g
        stroke="#482219"
        strokeWidth="5"
        strokeLinecap="round"
        strokeLinejoin="round"
      >
        <path d="M147 111L251 11M159 116L271 29" strokeWidth="10" />
        <path
          d="M147 111L251 11M159 116L271 29"
          stroke="#ffbc56"
          strokeWidth="4"
        />
        <ellipse cx="149" cy="110" rx="114" ry="31" fill="#fff3d3" />
        <path
          d="M55 113Q54 80 80 79Q81 51 112 61Q139 35 164 66Q201 53 211 85Q240 81 244 116Z"
          fill="#ffca52"
        />
        <path
          d="M75 96q16-24 32 0t33 0t34 0t32 0M91 79q16-22 32 0t33 0"
          fill="none"
          stroke="#db692f"
        />
        <path d="M188 109q-44-32-6-54q12-12 34 8q33 31-2 48Z" fill="#fffbe4" />
        <circle cx="199" cy="84" r="13" fill="#ffa324" />
        <path
          d="M35 108Q150 141 263 108Q239 171 182 175L177 183H120L114 175Q58 171 35 108"
          fill="#fffcde"
        />
        <path
          d="M54 133Q150 162 244 133"
          stroke="#fa6337"
          strokeWidth="9"
          fill="none"
        />
        <path
          d="M85 57q-28-18 0-33M119 42q-22-18 0-31"
          stroke="#fff8dc"
          fill="none"
        />
      </g>
      <path
        d="M40 34l5 13 13 5-13 5-5 13-5-13-13-5 13-5zM262 57l4 10 10 4-10 4-4 10-4-10-10-4 10-4z"
        fill="#ffe390"
      />
    </svg>
  );
}

export default function Home() {
  const [state, set] = useState<State | null>(null),
    [profile, edit] = useState(initial);
  const [rows, show] = useState<Dish[]>([]),
    [category, choose] = useState("All dishes"),
    [query, search] = useState("");
  const [input, type] = useState(""),
    [messages, log] = useState<Message[]>([]),
    [error, warn] = useState("");
  const [busy, wait] = useState(false),
    [sort, sortBy] = useState("rating"),
    [revision, refresh] = useState(0);
  const dialog = useRef<HTMLDialogElement>(null),
    boot = useRef(false);
  const account = useRef<HTMLDialogElement>(null);
  const [email, setEmail] = useState(""),
    [password, setPassword] = useState(""),
    [key, setKey] = useState("");
  const [accountError, accountWarn] = useState(""),
    [mic, setMic] = useState(false);
  function speak() {
    const Speech =
      (window as any).SpeechRecognition ||
      (window as any).webkitSpeechRecognition;
    if (!Speech) {
      warn(
        "Speech recognition is unavailable in this browser. Type your request.",
      );
      return;
    }
    const recognition = new Speech();
    recognition.lang = "en-IN";
    recognition.onresult = (event: any) => type(event.results[0][0].transcript);
    recognition.onerror = () =>
      warn("Could not transcribe audio. Type your request instead.");
    recognition.onend = () => setMic(false);
    recognition.start();
    setMic(true);
  }
  function auth(mode: string) {
    task(async () => {
      try {
        const credentials = { email, password };
        const result = await api(
          mode,
          mode === "login"
            ? credentials
            : mode === "signup"
              ? { credentials, profile: p }
              : {},
        );
        if (mode === "token") {
          setKey(result.token);
          return;
        }
        if (mode === "logout") await api("session", initial);
        setPassword("");
        setKey("");
        account.current?.close();
        log([]);
        search("");
        choose(choices[0]);
      } catch (e) {
        accountWarn((e as Error).message);
      }
    });
  }
  const p = state?.profile || initial;
  async function load() {
    set(await api("state"));
  }
  async function task(fn: () => Promise<void>) {
    if (busy) return;
    wait(true);
    warn("");
    try {
      await fn();
      await load();
      refresh((n) => n + 1);
    } catch (e) {
      warn((e as Error).message);
    } finally {
      wait(false);
    }
  }
  useEffect(() => {
    if (boot.current) return;
    boot.current = true;
    task(async () => {
      try {
        await load();
      } catch (e) {
        if ((e as Error).message !== "session") throw e;
        await api("session", initial);
      }
    });
  }, []);
  useEffect(() => {
    if (!state) return;
    const stream = new EventSource("/api/events");
    stream.addEventListener("state", (e) => set(JSON.parse(e.data)));
    // Signed out elsewhere: stop retrying and ask for a fresh session.
    stream.addEventListener("signed-out", () => {
      stream.close();
      warn("You were signed out. Reload to start again.");
    });
    return () => stream.close();
  }, [revision, !!state]);
  useEffect(() => {
    if (!state) return;
    let valid = true;
    const timer = setTimeout(
      () =>
        api("tools/search_restaurants", {
          cuisine: category === choices[0] ? "" : category,
          query,
          sort_by: sort,
          limit: 24,
        })
          .then((r) => {
            if (valid) show(r.dishes);
          })
          .catch((e) => warn(e.message)),
      150,
    );
    return () => {
      valid = false;
      clearTimeout(timer);
    };
  }, [category, query, revision, sort, !!state]);
  function tool(name: string, args = {}) {
    return task(async () => {
      await api("tools/" + name, args);
    });
  }
  function act(path: string, body: object = {}) {
    return task(async () => {
      await api(path, body);
    });
  }
  function addToGroup(id: string) {
    const mine = state?.group?.members.find((m) => m.you);
    const now = mine?.lines.find((d) => d.id === id)?.quantity || 0;
    act("groups/items", { dish_id: id, quantity: now + 1 });
  }
  function send(text: string) {
    if (!text.trim()) return;
    task(async () => {
      const result = await api("chat", {
        text,
        turn_id: crypto.randomUUID(),
        confirmation_id: state?.quote?.confirmation_id,
      });
      log((old) => [...old, { user: text, ...result }]);
      type("");
    });
  }
  const cart = state?.cart,
    quote = state?.quote,
    order = state?.order;
  return (
    <>
      <header>
        <nav>
          <strong>
            <i>✦</i> twiggy<span>genie</span>
          </strong>
          <button
            onClick={() => {
              edit({
                city: p.city,
                diet: p.diet,
                allergens: p.allergens,
                budget: p.budget,
              });
              dialog.current?.showModal();
            }}
          >
            ⌖ &nbsp; {p.city} · {p.diet === "nonveg" ? "All diets" : p.diet} ⌄
          </button>
          <a href="#basket">
            Bag ({cart?.lines.reduce((a, b) => a + b.quantity, 0) || 0})
          </a>
        </nav>
      </header>
      <main>
        <section>
          <article>
            <Bowl />
            <small>✦ &nbsp; ASK GENIE</small>
            <h1>What’s cooking?</h1>
            <p>Tell me your cravings, budget and dietary needs.</p>
            <form
              onSubmit={(e) => {
                e.preventDefault();
                send(input);
              }}
            >
              <input
                aria-label="Ask Genie"
                value={input}
                onChange={(e) => type(e.target.value)}
                placeholder="Spicy veg under ₹300, no peanuts"
              />
              <button
                type="button"
                className="mic"
                disabled={mic}
                onClick={speak}
                title="Dictate a request. Browser speech services may process your audio."
              >
                {mic ? "…" : "Voice"}
              </button>
              <button disabled={busy || !state} aria-label="Send">
                ↑
              </button>
            </form>
            <div className="suggest">
              {[
                "Light Jain lunch",
                "Dosa under ₹350",
                "Dessert under ₹150",
                "Suggest",
                "My usual",
              ].map((s) => (
                <button key={s} disabled={busy} onClick={() => send(s)}>
                  {s}
                </button>
              ))}
            </div>
          </article>
          <div aria-live="polite">
            {messages.slice(-3).map((m, i) => (
              <div className="reply" key={i}>
                <small>{m.user}</small>
                <p>{m.message}</p>
                {m.trace?.map((t, j) => (
                  <code key={j}>
                    {t.tool} · {t.ms}ms{" "}
                  </code>
                ))}
              </div>
            ))}
          </div>
          <div className="line">
            <h2>Explore {p.city}</h2>
            <select
              aria-label="Sort by"
              value={sort}
              onChange={(e) => sortBy(e.target.value)}
            >
              <option value="rating">Top rated</option>
              <option value="price">Best price</option>
              <option value="eta">Fastest</option>
            </select>
          </div>
          <input
            className="search"
            placeholder="Search dishes or restaurants…"
            value={query}
            onChange={(e) => search(e.target.value)}
          />
          <div className="chips">
            {choices.map((s) => (
              <button
                className={category === s ? "on" : ""}
                key={s}
                onClick={() => choose(s)}
              >
                {s}
              </button>
            ))}
          </div>
          <div className="grid">
            {rows.map((d) => (
              <div className="dish" key={d.id}>
                <div className="line">
                  <small className={d.veg_type}>{d.veg_type}</small>
                  <b>★ {d.rating}</b>
                </div>
                <h3>{d.name}</h3>
                <p>
                  {d.restaurant} · {d.eta} min
                </p>
                <p>
                  {d.allergens.length
                    ? "Contains " + d.allergens.join(", ")
                    : "No allergens listed"}
                </p>
                <div className="line">
                  <strong>₹{d.price}</strong>
                  <button
                    disabled={busy}
                    onClick={() => tool("add_to_cart", { dish_id: d.id })}
                  >
                    Add +
                  </button>
                  {state?.group?.status === "open" && (
                    <button
                      disabled={busy}
                      onClick={() => addToGroup(d.id)}
                    >
                      + Group
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
          {!rows.length && state && (
            <p>No matching dishes. Try another search or category.</p>
          )}
        </section>
        <aside id="basket">
          <div className="line">
            <h2>Your bag</h2>
            {!!cart?.lines.length && (
              <button
                onClick={() =>
                  confirm("Remove all dishes?") && tool("clear_cart")
                }
              >
                Clear
              </button>
            )}
          </div>
          {!cart?.lines.length ? (
            <div className="empty">
              <div>♨</div>
              <h3>Ready when you are</h3>
              <p>Pick a dish or ask Genie to start your order.</p>
            </div>
          ) : (
            <>
              <p>{cart.lines[0].restaurant}</p>
              {cart.lines.map((d) => (
                <div className="item" key={d.id}>
                  <b>{d.name}</b>
                  <div className="line">
                    <div>
                      {[-1, 1].map((v) => (
                        <span key={v}>
                          {v === 1 && " " + d.quantity + " "}
                          <button
                            disabled={busy}
                            onClick={() =>
                              tool("update_cart_item", {
                                dish_id: d.id,
                                quantity: d.quantity + v,
                              })
                            }
                          >
                            {v < 0 ? "−" : "+"}
                          </button>
                        </span>
                      ))}
                    </div>
                    ₹{d.quantity * d.price}
                  </div>
                </div>
              ))}
              <div className="line">
                <h3>Total</h3>
                <h3>₹{cart.total}</h3>
              </div>
              <p>
                {cart.eta} min · {p.city} centre
              </p>
              {cart.over_budget && <p>Above your ₹{p.budget} budget</p>}
              <button
                className="primary"
                disabled={busy}
                onClick={() => send(quote ? "yes" : "preview")}
              >
                {quote
                  ? (quote.first_yes ? "Confirm again" : "Confirm order") +
                    " · ₹" +
                    cart.total
                  : "Review order →"}
              </button>
              {quote && (
                <button disabled={busy} onClick={() => send("no")}>
                  Back to editing
                </button>
              )}
            </>
          )}
          {order && (
            <div className="item">
              <small>Latest order · ₹{order.total}</small>
              <h3>{order.status.replaceAll("_", " ")}</h3>
              <p>{order.order_id}</p>
              {["PLACED", "ACCEPTED"].includes(order.status) && (
                <button
                  onClick={() =>
                    confirm("Cancel order?") &&
                    tool("cancel_order", { order_id: order.order_id })
                  }
                >
                  Cancel order
                </button>
              )}
            </div>
          )}
          <Group group={state?.group ?? null} busy={busy} act={act} />
          <footer>
            Simulated orders · Free delivery
            <br />
            Allergen labels may be incomplete. Check with the kitchen before
            eating.
          </footer>
          <div className="line links">
            <button
              onClick={() => {
                accountWarn("");
                setKey("");
                account.current?.showModal();
              }}
            >
              Account & MCP
            </button>
            <a href="/evals/">Evals ↗</a>
          </div>
        </aside>
      </main>
      {error && (
        <button role="alert" className="toast" onClick={() => warn("")}>
          {error} ×
        </button>
      )}
      <dialog ref={account}>
        <h2>Your account</h2>
        <p>
          Register to start a saved account with your current preferences and a
          new bag. Sign in to recover a previous account.
        </p>
        <label>
          Email
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label>
          Password
          <input
            type="password"
            placeholder="10 or more characters"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {["login", "signup", "logout"].map((m) => (
          <button key={m} disabled={busy} onClick={() => auth(m)}>
            {m === "login"
              ? "Sign in"
              : m === "logout"
                ? "Sign out"
                : "Register"}
          </button>
        ))}
        <p>
          Connect an MCP assistant to this session. This private token allows
          ordering for seven days.
        </p>
        {key ? (
          <textarea readOnly aria-label="Private token" value={key} />
        ) : (
          <button disabled={busy} onClick={() => auth("token")}>
            Create token
          </button>
        )}
        <p role="alert">{accountError}</p>
        <button
          className="primary"
          onClick={() => {
            account.current?.close();
            setPassword("");
            setKey("");
          }}
        >
          Done
        </button>
      </dialog>
      <dialog ref={dialog}>
        <h2>Delivery preferences</h2>
        <p>
          Saving keeps your bag unless you change city. Exclusions you mention
          to Genie are remembered here until you remove them.
        </p>
        <label>
          City
          <select
            value={profile.city}
            onChange={(e) => edit({ ...profile, city: e.target.value })}
          >
            {cities.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Diet
          <select
            value={profile.diet}
            onChange={(e) => edit({ ...profile, diet: e.target.value })}
          >
            {["nonveg", "veg", "jain", "eggetarian"].map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Budget in ₹
          <input
            type="number"
            value={profile.budget}
            onChange={(e) =>
              edit({ ...profile, budget: Number(e.target.value) })
            }
          />
        </label>
        <p>Exclude ingredients</p>
        {[
          "peanut",
          "tree_nut",
          "dairy",
          "gluten",
          "egg",
          "soy",
          "shellfish",
          "fish",
        ].map((a) => (
          <button
            key={a}
            className={profile.allergens.includes(a) ? "on" : ""}
            onClick={() =>
              edit({
                ...profile,
                allergens: profile.allergens.includes(a)
                  ? profile.allergens.filter((v) => v !== a)
                  : [...profile.allergens, a],
              })
            }
          >
            {a}
          </button>
        ))}
        <button
          className="primary"
          disabled={busy || profile.budget <= 0}
          onClick={() =>
            task(async () => {
              await api("profile", profile, "PATCH");
              dialog.current?.close();
            })
          }
        >
          Save preferences
        </button>
        <button onClick={() => dialog.current?.close()}>Close</button>
      </dialog>
    </>
  );
}
