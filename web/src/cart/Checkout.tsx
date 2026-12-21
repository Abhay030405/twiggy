"use client";
import { useEffect, useState } from "react";
import { api, type Quote, type Reply } from "../lib/api";
import { allergens, byKitchen, inr } from "../lib/dish";
import { turn } from "../lib/turn";
import { useNow, useTwiggy } from "../order/store";
import { Note, Picture, Stepper } from "../ui/parts";

const setup = {
  SIGN_IN_REQUIRED: "Sign in to order",
  ADDRESS_REQUIRED: "Add your address",
  PREFERENCES_REQUIRED: "Confirm diet and allergies",
};

export function Checkout() {
  const { state, go, run, commit, load, say } = useTwiggy();
  const { cart, quote, needs, conflicts } = state;
  const { lines, total, eta } = cart;
  const [busy, setBusy] = useState(false);
  const now = useNow(1000);
  const fresh = !!quote && quote.expires_at > now + 1;
  const contents = lines.map((d) => d.id + d.quantity).join();

  // Hold a price as soon as the bag settles, and again if the hold runs out.
  const hold = () =>
    run(async () => commit({ quote: await api<Quote>("previews", {}) }));
  useEffect(() => {
    if (lines.length && !conflicts.length && !fresh && !busy) hold();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [contents, fresh, conflicts.length]);

  if (!lines.length)
    return (
      <main className="page enter col g24" style={{ width: "100%" }}>
        <h1 className="d1">Your bag is empty</h1>
        <p className="lead">Add something first, then come back to check it.</p>
        <button
          className="btn"
          style={{ alignSelf: "flex-start" }}
          onClick={() => go("browse")}
        >
          Browse food
        </button>
      </main>
    );

  /** Consent goes to the server with the exact quote on screen. */
  async function answer(text: "yes" | "no") {
    if (!quote || busy) return;
    setBusy(true);
    const reply = await run(() =>
      api<Reply>("chat", {
        text,
        turn_id: turn(),
        confirmation_id: quote.confirmation_id,
        first_yes: quote.first_yes,
      }),
    );
    if (reply) {
      await run(load);
      if (reply.action === "placed") go("track");
      else if (text === "yes" && reply.action !== "again")
        say(reply.message, true);
    }
    setBusy(false);
  }
  const second = fresh && !!quote.first_yes;
  const kitchens = byKitchen(lines);
  const missing = lines.some((d) => !d.allergens.length);
  return (
    <main className="page enter col g32" style={{ width: "100%" }}>
      <div className="col g8">
        <button
          className="link"
          style={{ width: "max-content" }}
          onClick={() => go("browse")}
        >
          Back to browsing
        </button>
        <h1 className="d1">Check it over</h1>
        <p className="lead">
          You haven’t ordered yet. Change anything you like, then confirm.
        </p>
      </div>
      <div className="two">
        <section className="col g24">
          {kitchens.map((k) => (
          <div key={k.id}>
            <p className="t1" style={{ paddingBottom: 14 }}>
              {k.name}
              {kitchens.length > 1 && (
                <span className="soft num">
                  {" "}
                  {inr(k.total)}, about {k.eta} min
                </span>
              )}
            </p>
            {k.lines.map((d) => (
              <div className="oline" key={d.id}>
                <Picture dish={d} />
                <div className="col g8">
                  <p className="t1">{d.name}</p>
                  <Stepper dish={d} named />
                </div>
                <p className="t1 num">{inr(d.price * d.quantity)}</p>
              </div>
            ))}
          </div>
          ))}
          {kitchens.length > 1 && (
            <Note>
              You confirm once. Each kitchen gets its own order and delivers
              separately.
            </Note>
          )}
          <div className="col g8">
            <h2 className="d3">Allergens in this order</h2>
            {lines.map((d) => (
              <p
                className="row between wrap"
                style={{ gap: "2px 16px" }}
                key={d.id}
              >
                <span>{d.name}</span>
                <span className={d.allergens.length ? "al" : "al miss"}>
                  {allergens(d)}
                </span>
              </p>
            ))}
            <Note tone="warn">
              {missing
                ? "Where nothing is listed, the kitchen hasn’t told us. It doesn’t mean the dish is allergen-free."
                : "These are the allergens the kitchens listed. Preparation may involve others."}
            </Note>
          </div>
        </section>
        <aside className="rcpt col g16">
          <dl className="col g8">
            <div className="row between top">
              <dt className="soft">Deliver to</dt>
              <dd className="b" style={{ textAlign: "right" }}>
                {cart.deliver_to}
                {state.address && (
                  <button
                    className="link"
                    style={{ marginLeft: "auto" }}
                    onClick={() => go("setup", "address")}
                  >
                    Change
                  </button>
                )}
              </dd>
            </div>
            <div className="row between">
              <dt className="soft">Arrives in about</dt>
              <dd className="b num">{eta} min</dd>
            </div>
            <div className="row between">
              <dt className="soft">Dishes</dt>
              <dd className="b num">{inr(total)}</dd>
            </div>
            <div className="row between">
              <dt className="soft">Delivery</dt>
              <dd className="b">Free</dd>
            </div>
          </dl>
          <div className="sum row between base" style={{ display: "flex" }}>
            <span className="t1">To pay</span>
            <strong className="d2 num">{inr(total)}</strong>
          </div>
          {!!conflicts.length && (
            <Note tone="red">
              {lines
                .filter((d) => conflicts.includes(d.id))
                .map((d) => d.name)
                .join(" and ")}{" "}
              no longer {conflicts.length === 1 ? "fits" : "fit"} your saved
              preferences. Remove {conflicts.length === 1 ? "it" : "them"} to
              order.
            </Note>
          )}
          {needs ? (
            <div className="col g16">
              <button
                className="btn big full"
                onClick={() => go("setup", "checkout")}
              >
                {setup[needs]}
              </button>
              <p className="sm soft">
                You need an account, a delivery address and your diet and
                allergies before the first order. Your bag stays as it is.
              </p>
            </div>
          ) : second ? (
            <div className="col g16" style={{ animation: "linein .4s" }}>
              <Note tone="red">
                <b className="b">This order is {inr(quote.total)}.</b> Orders over
                ₹2,000 need a second yes. Is the amount right?
              </Note>
              <button
                key="second"
                className="btn big full"
                disabled={busy}
                onClick={() => answer("yes")}
              >
                Yes, order for {inr(quote.total)}
              </button>
              <button
                className="btn line full"
                disabled={busy}
                onClick={() => answer("no")}
              >
                No, let me change it
              </button>
            </div>
          ) : (
            <div className="col g16">
              <button
                key="first"
                className="btn big full"
                disabled={!fresh || busy || quote.total !== total}
                onClick={() => answer("yes")}
              >
                Place order · {inr(total)}
              </button>
              <p className="sm soft">
                Price held for 5 minutes. Orders over ₹2,000 ask you to confirm
                twice.
              </p>
            </div>
          )}
          <p
            className="sm soft"
            style={{ borderTop: "1px solid var(--line)", paddingTop: 14 }}
          >
            Your order counts as paid when you place it. This is a simulation, so
            no money is taken and no food is sent.
          </p>
        </aside>
      </div>
    </main>
  );
}
