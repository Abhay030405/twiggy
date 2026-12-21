"use client";
import {
  createContext,
  type ReactNode,
  useCallback,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  api,
  ApiError,
  type Cart,
  type Dish,
  type GroupOrder,
  type Kitchen,
  type Line,
  type ServerState,
} from "../lib/api";
import { photo, short } from "../lib/dish";

export type Screen =
  | "browse"
  | "genie"
  | "kitchen"
  | "checkout"
  | "track"
  | "group"
  | "prefs"
  | "orders"
  | "account"
  | "setup";
type Route = { screen: Screen; id: string };
const screens = [
  "browse",
  "genie",
  "kitchen",
  "checkout",
  "track",
  "group",
  "prefs",
  "orders",
  "account",
  "setup",
];

export type Filters = {
  query: string;
  cuisine: string;
  on: { price?: boolean; time?: boolean; rated?: boolean; veg?: boolean };
  sort: "rating" | "price" | "eta";
};
export const noFilters: Filters = {
  query: "",
  cuisine: "",
  on: {},
  sort: "rating",
};
const guest = { city: "Bengaluru", diet: "nonveg", allergens: [], budget: 800 };

export const calm = () =>
  matchMedia("(prefers-reduced-motion: reduce)").matches;

function read(): Route {
  const [, screen = "browse", id = ""] = location.hash.split("/");
  return screens.includes(screen)
    ? { screen: screen as Screen, id: decodeURIComponent(id) }
    : { screen: "browse", id: "" };
}

/** A small copy of the dish photo travels from where it was added to the bag. */
function launch(target: EventTarget | null | undefined, dish: Dish) {
  const image = (target as HTMLElement | null)
    ?.closest(".food,.rec,.dish,.menu li,.pick,[data-serving]")
    ?.querySelector("img");
  const from = image?.getBoundingClientRect();
  return () => {
    const to = document.querySelector(".bagb")?.getBoundingClientRect();
    const src = photo(dish);
    if (!from || !to || !src || calm()) return;
    const x = from.left + from.width / 2 - 36;
    const y = from.top + from.height / 2 - 36;
    const dx = to.left + to.width / 2 - 36 - x;
    const dy = to.top + to.height / 2 - 36 - y;
    const copy = document.createElement("img");
    Object.assign(copy, { src, alt: "", className: "fly" });
    Object.assign(copy.style, { left: x + "px", top: y + "px" });
    document.querySelector(".tw")?.append(copy);
    copy
      .animate(
        [
          { transform: "scale(1)", opacity: 1 },
          {
            transform: `translate(${dx * 0.55}px,${dy * 0.75 - 50}px) scale(.8)`,
            opacity: 1,
            offset: 0.55,
          },
          {
            transform: `translate(${dx}px,${dy}px) scale(.25)`,
            opacity: 0.2,
          },
        ],
        { duration: 620, easing: "cubic-bezier(.4,0,.3,1)" },
      )
      .finished.finally(() => copy.remove());
  };
}

type Clash = {
  name: string;
  restaurant: string;
  lines: Pick<Line, "id" | "quantity">[];
};
type Undo = { name: string; id: string; quantity: number };

function useStore(landing: boolean) {
  const [state, setState] = useState<ServerState | null>(null);
  const [route, setRoute] = useState<Route | null>(null);
  const [kitchens, setKitchens] = useState<Kitchen[]>([]);
  const [filters, setFilters] = useState(noFilters);
  const [bagOpen, openBag] = useState(false);
  const [sheet, openSheet] = useState<Dish | null>(null);
  const [lead, setLead] = useState<Dish | null>(null);
  const [clash, setClash] = useState<Clash | null>(null);
  const [undo, setUndo] = useState<Undo | null>(null);
  const [notice, setNotice] = useState<{ text: string; bad: boolean } | null>(
    null,
  );
  const [offline, setOffline] = useState(false);
  const [down, setDown] = useState("");
  const [picking, setPicking] = useState(false);
  const [invite, setInvite] = useState("");
  const [updates, setUpdates] = useState<
    Record<
      string,
      { seq: number; status: import("../lib/api").Order["status"] }
    >
  >({});
  const [streamRevision, reconnect] = useState(0);
  const [session, renew] = useState(0);
  const live = useRef<ServerState | null>(null);
  const chain = useRef<Promise<unknown>>(Promise.resolve());
  const waiting = useRef(0);

  const commit = useCallback((change: Partial<ServerState>) => {
    live.current = { ...(live.current as ServerState), ...change };
    setState(live.current);
  }, []);
  const load = useCallback(
    async () => commit(await api<ServerState>("state")),
    [commit],
  );
  const say = useCallback(
    (text: string, bad = false) => setNotice({ text, bad }),
    [],
  );

  /** Changes run one at a time, so quick taps never overwrite each other. */
  const run = useCallback(
    <T,>(job: () => Promise<T>): Promise<T | undefined> => {
      waiting.current++;
      const next = chain.current.then(async () => {
        try {
          return await job();
        } catch (e) {
          const error = e as ApiError;
          say(error.message, true);
          if (error.status !== 0) await load().catch(() => {});
        } finally {
          waiting.current--;
        }
      });
      chain.current = next;
      return next;
    },
    [load, say],
  );

  const go = useCallback(
    (screen: Screen, id = "") => {
      openBag(false);
      openSheet(null);
      const path = "/" + screen + (id ? "/" + encodeURIComponent(id) : "");
      if (landing) location.assign("/order/#" + path);
      else location.hash = path;
    },
    [landing],
  );

  // Screens live in the URL fragment, so Back, refresh and links work.
  useEffect(() => {
    if (landing) {
      setRoute({ screen: "browse", id: "" });
      return;
    }
    const follow = () => {
      const code = new URLSearchParams(location.hash.slice(1)).get("join");
      if (code) {
        // The code stays out of history and is never sent as part of a URL.
        setInvite(code);
        history.replaceState(null, "", "#/group");
      }
      const next = read();
      setRoute(next);
      openBag(false);
      openSheet(null);
      if (!["browse", "kitchen"].includes(next.screen)) setPicking(false);
      window.scrollTo(0, 0);
    };
    follow();
    addEventListener("hashchange", follow);
    return () => removeEventListener("hashchange", follow);
  }, [landing]);

  const boot = useCallback(async () => {
    setDown("");
    try {
      try {
        await load();
      } catch (e) {
        if ((e as ApiError).status !== 401) throw e;
        await api("session", guest);
        await load();
      }
      renew((n) => n + 1);
    } catch (e) {
      setDown((e as Error).message);
    }
  }, [load]);
  const booted = useRef(false);
  useEffect(() => {
    if (booted.current) return;
    booted.current = true;
    boot();
  }, [boot]);

  // Follow changes from other tabs, assistants and the kitchen.
  useEffect(() => {
    if (!session) return;
    setUpdates({});
    let stream: EventSource;
    let retry: ReturnType<typeof setTimeout>;
    let closed = false;
    const connect = () => {
      stream = new EventSource("/api/events");
      stream.onopen = () => {
        // The connection can drop while this event is on its way.
        setOffline(!navigator.onLine);
        reconnect((n) => n + 1);
      };
      stream.addEventListener("order-status", (e) => {
        if (closed) return;
        const { order_id, status } = JSON.parse(e.data);
        const seq = Number(e.lastEventId);
        setUpdates((prev) =>
          prev[order_id]?.seq >= seq
            ? prev
            : { ...prev, [order_id]: { status, seq } },
        );
      });
      stream.addEventListener("state", (e) => {
        // A local change is on its way and will carry a newer answer.
        if (!waiting.current) commit(JSON.parse(e.data));
      });
      stream.addEventListener("signed-out", () => {
        closed = true;
        stream.close();
        setUpdates({});
        renew(0);
        say("You were signed out. Reload to start again.", true);
      });
      stream.onerror = () => {
        if (closed) return;
        setOffline(true);
        if (stream.readyState === EventSource.CLOSED)
          retry = setTimeout(connect, 3000);
      };
    };
    connect();
    const lost = () => setOffline(true);
    const back = () => {
      stream.close();
      clearTimeout(retry);
      connect();
    };
    addEventListener("offline", lost);
    addEventListener("online", back);
    if (!navigator.onLine) lost();
    return () => {
      closed = true;
      stream.close();
      clearTimeout(retry);
      removeEventListener("offline", lost);
      removeEventListener("online", back);
    };
  }, [session, commit, say]);

  const city = state?.profile.city;
  useEffect(() => {
    if (!city) return;
    let current = true;
    setFilters(noFilters);
    api<{ kitchens: Kitchen[] }>("kitchens")
      .then((r) => current && setKitchens(r.kitchens))
      .catch((e) => say(e.message, true));
    return () => {
      current = false;
    };
  }, [city, session, say]);

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), 6000);
    return () => clearTimeout(timer);
  }, [notice]);
  useEffect(() => {
    if (!undo) return;
    const timer = setTimeout(() => setUndo(null), 6000);
    return () => clearTimeout(timer);
  }, [undo]);

  const mine = state?.group?.members.find((m) => m.you);
  const picks = picking && state?.group?.status === "open";
  const quantity = (id: string) =>
    (picks ? mine?.lines : state?.cart.lines)?.find((d) => d.id === id)
      ?.quantity ?? 0;

  /** Add or remove portions, in the bag or in your part of a group order. */
  function step(dish: Dish, by: number, target?: EventTarget | null) {
    const fly = by > 0 ? launch(target, dish) : null;
    return run(async () => {
      const now = live.current as ServerState;
      if (picks) {
        const you = now.group?.members.find((m) => m.you);
        const had = you?.lines.find((d) => d.id === dish.id)?.quantity ?? 0;
        commit({
          group: await api<GroupOrder>("groups/items", {
            dish_id: dish.id,
            quantity: Math.min(20, Math.max(0, had + by)),
          }),
        });
        if (!had) fly?.();
        return;
      }
      const { lines } = now.cart;
      const had = lines.find((d) => d.id === dish.id)?.quantity ?? 0;
      if (
        !had &&
        lines.length &&
        !lines.some((d) => d.restaurant_id === dish.restaurant_id)
      ) {
        openSheet(null);
        setClash({
          name: dish.name,
          restaurant: dish.restaurant,
          lines: [{ id: dish.id, quantity: 1 }],
        });
        return;
      }
      const quantity = Math.max(0, had + by);
      const cart = await api<Cart>(
        had ? "tools/update_cart_item" : "tools/add_to_cart",
        { dish_id: dish.id, quantity },
      );
      commit({ cart, quote: null });
      setUndo(
        quantity ? null : { name: short(dish), id: dish.id, quantity: had },
      );
      if (!had) fly?.();
    });
  }
  const refill = (lines: Clash["lines"], clear: boolean, both = false) =>
    run(async () => {
      if (clear)
        commit({ cart: await api<Cart>("tools/clear_cart", {}), quote: null });
      for (const d of lines)
        commit({
          cart: await api<Cart>("tools/add_to_cart", {
            dish_id: d.id,
            quantity: d.quantity,
            separate_kitchen: both,
          }),
          quote: null,
        });
      return true;
    });
  /** Put a past order back. Asks first if that would replace another bag. */
  async function again(lines: Line[]) {
    const bag = live.current?.cart.lines ?? [];
    if (
      bag.length &&
      !bag.some((d) => d.restaurant_id === lines[0].restaurant_id)
    )
      setClash({
        name: lines.length > 1 ? "That order" : lines[0].name,
        restaurant: lines[0].restaurant,
        lines,
      });
    else if (await refill(lines, false)) openBag(true);
  }

  return {
    state: state as ServerState,
    ready: !!state && !!route,
    route: route ?? { screen: "browse", id: "" },
    kitchens,
    filters,
    setFilters,
    bagOpen,
    openBag,
    sheet,
    openSheet,
    lead,
    setLead,
    clash,
    setClash,
    undo,
    setUndo,
    notice,
    setNotice,
    offline,
    down,
    boot,
    picking: !!picks,
    setPicking,
    invite,
    go,
    say,
    run,
    load,
    commit,
    quantity,
    step,
    refill,
    again,
    session,
    updates,
    streamRevision,
    renew: () => renew((n) => n + 1),
    /** Stop following this session, before it is replaced. */
    pause: () => renew(0),
  };
}

export type Store = ReturnType<typeof useStore>;
const Context = createContext<Store | null>(null);
export function StoreProvider({
  children,
  landing = false,
}: {
  children: ReactNode;
  landing?: boolean;
}) {
  return <Context value={useStore(landing)}>{children}</Context>;
}
export const useTwiggy = () => useContext(Context) as Store;

/** The current time, refreshed often enough for countdowns shown in minutes. */
export function useNow(every = 5000) {
  const [now, tick] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const timer = setInterval(() => tick(Date.now() / 1000), every);
    return () => clearInterval(timer);
  }, [every]);
  return now;
}
