"use client";
import { Bag } from "../cart/Bag";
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
import { Dialog } from "../ui/parts";
import { Account } from "../you/Account";
import { Orders } from "../you/Orders";
import { Prefs } from "../you/Prefs";
import { Browse } from "./Browse";
import { DishSheet } from "./DishSheet";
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
              aria-label={"Delivering to " + (state?.profile.city ?? "")}
              onClick={() => go("prefs")}
            >
              <Pin />
              <span>{state?.profile.city ?? "Bengaluru"}</span>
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

      {ready && (
        <>
          <Bag />
          <DishSheet />
          <Clash />
          <Toasts />
        </>
      )}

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

function Clash() {
  const { clash, setClash, state, refill, openBag } = useTwiggy();
  if (!clash) return null;
  const close = () => setClash(null);
  return (
    <Dialog label="Start a new bag?" className="dlg" close={close}>
      <h2 className="d2">Start a new bag?</h2>
      <p>
        Your bag has dishes from{" "}
        <b className="b">{state.cart.lines[0]?.restaurant}</b>. {clash.name}{" "}
        comes from <b className="b">{clash.restaurant}</b>, and one order can only
        come from one kitchen.
      </p>
      <button
        className="btn big full"
        onClick={async () => {
          close();
          if (await refill(clash.lines, true)) openBag(true);
        }}
      >
        Empty bag and add this
      </button>
      <button className="btn line full" onClick={close}>
        Keep my bag
      </button>
    </Dialog>
  );
}

function Toasts() {
  const { undo, setUndo, notice, setNotice, bagOpen, refill } = useTwiggy();
  if (notice)
    return (
      <div
        className={"undo toast" + (notice.bad ? " bad" : "")}
        style={{ zIndex: 61 }}
        role={notice.bad ? "alert" : "status"}
      >
        <span>{notice.text}</span>
        <button onClick={() => setNotice(null)}>Close</button>
      </div>
    );
  if (undo && !bagOpen)
    return (
      <div className="undo toast" role="status">
        <span>Removed {undo.name}</span>
        <button
          onClick={() => {
            setUndo(null);
            refill([undo], false);
          }}
        >
          Undo
        </button>
      </div>
    );
  return null;
}
