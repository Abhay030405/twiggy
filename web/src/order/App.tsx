"use client";
import { Overlays } from "./Overlays";
import { Checkout } from "../cart/Checkout";
import { Track } from "../cart/Track";
import { Genie } from "../chat/Genie";
import { useChat } from "../chat/useChat";
import { Group } from "../group/Group";
import { inr } from "../lib/dish";
import {
  BagIcon,
  People,
  Pin,
  Search,
  Sprig,
  User,
} from "../ui/icons";
import { Mark, Wordmark } from "../ui/Logo";
import { Account } from "../you/Account";
import { Orders } from "../you/Orders";
import { Prefs } from "../you/Prefs";
import { Setup } from "../you/Setup";
import { Browse } from "./Browse";
import { Kitchen } from "./Kitchen";
import { StoreProvider, useTwiggy } from "./store";

export function App() {
  return (
    <StoreProvider>
      <Shell />
    </StoreProvider>
  );
}

function Shell() {
  const store = useTwiggy();
  const { ready, route, go, offline, state, down } = store;
  // The conversation outlives the screen, so switching modes keeps it.
  const chat = useChat();
  const { screen } = route;
  const home = screen === "browse" || screen === "genie";
  const on = (match: boolean) => (match ? "on" : "");
  const you = ["prefs", "orders", "account"].includes(screen);
  return (
    <div
      className={
        "tw" + (screen === "genie" ? " genie-on" : "") + (home ? "" : " away")
      }
      style={{ minHeight: "100vh", display: "flex", flexDirection: "column" }}
    >
      {offline && (
        <p className="offline" role="status">
          You’re offline. Your bag is safe, and prices will refresh when you
          reconnect.
        </p>
      )}
      <header className="head">
        <div className="head-in">
          <div className="row" style={{ gap: 18 }}>
            <a className="brand" href="/" aria-label="Twiggy Genie home">
              <Mark />
              <Wordmark />
            </a>
            <button
              className="navb"
              aria-label={
                "Delivering to " +
                (state?.address?.area ?? state?.profile.city ?? "")
              }
              onClick={() => go("prefs")}
            >
              <Pin />
              <span>
                {state?.address?.area ?? state?.profile.city ?? "Bengaluru"}
              </span>
            </button>
          </div>
          <nav className="switch" aria-label="Ways to order">
            <button
              className={on(screen === "browse")}
              aria-current={screen === "browse" ? "page" : undefined}
              onClick={() => go("browse")}
            >
              Browse
            </button>
            <button
              className={on(screen === "genie")}
              aria-current={screen === "genie" ? "page" : undefined}
              onClick={() => go("genie")}
            >
              Genie
            </button>
            <i aria-hidden="true" />
          </nav>
          <div className="row head-r">
            <button className="navb" onClick={() => go("group")}>
              Group
            </button>
            <button className="navb" onClick={() => go("orders")}>
              Orders
            </button>
            <button className="navb" onClick={() => go("account")}>
              Account
            </button>
            <BagButton />
          </div>
        </div>
      </header>

      {!ready ? (
        <main className="page col g16" style={{ width: "100%", flex: 1 }}>
          {down ? (
            <div className="col g16" role="alert">
              <h1 className="d1">We can’t reach the kitchens</h1>
              <p className="lead">{down}</p>
              <button
                className="btn"
                style={{ alignSelf: "flex-start" }}
                onClick={store.boot}
              >
                Try again
              </button>
            </div>
          ) : (
            <p className="lead" role="status">
              Finding kitchens near you…
            </p>
          )}
        </main>
      ) : home ? (
        <div className="shell">
          {screen === "browse" ? <Browse /> : <Genie chat={chat} />}
        </div>
      ) : (
        <Page />
      )}

      {ready && <Overlays />}

      <nav className="dock" aria-label="Main">
        <button className={on(screen === "browse")} onClick={() => go("browse")}>
          <Search />
          Browse
        </button>
        <button className={on(screen === "genie")} onClick={() => go("genie")}>
          <Sprig />
          Genie
        </button>
        <button className={on(screen === "group")} onClick={() => go("group")}>
          <People />
          Group
        </button>
        <button className={on(you)} onClick={() => go("prefs")}>
          <User />
          You
        </button>
      </nav>
    </div>
  );
}

function Page() {
  const { route } = useTwiggy();
  switch (route.screen) {
    case "kitchen":
      return <Kitchen key={route.id} id={route.id} />;
    case "checkout":
      return <Checkout />;
    case "track":
      return <Track />;
    case "group":
      return <Group />;
    case "prefs":
      return <Prefs />;
    case "orders":
      return <Orders />;
    case "setup":
      return <Setup />;
    default:
      return <Account />;
  }
}

function BagButton() {
  const { state, picking, openBag, go } = useTwiggy();
  const mine = state?.group?.members.find((m) => m.you);
  const lines = (picking ? mine?.lines : state?.cart.lines) ?? [];
  const total = (picking ? mine?.subtotal : state?.cart.total) ?? 0;
  const count = lines.reduce((n, d) => n + d.quantity, 0);
  const label = count ? `${count} · ${inr(total)}` : "Bag";
  return (
    <button
      className="navb bagb keep"
      aria-label={
        picking
          ? `Back to your group order, ${count} dishes picked`
          : `Open bag, ${count} items, ${inr(total)}`
      }
      onClick={() => (picking ? go("group") : openBag(true))}
    >
      <BagIcon />
      {/* A new key replays the small tick when the total changes. */}
      <span key={label} className="count num">
        {label}
      </span>
    </button>
  );
}
