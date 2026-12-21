"use client";
import { useState } from "react";
import { api, type Order, type Stage } from "../lib/api";
import { clock, inr } from "../lib/dish";
import { useNow, useTwiggy } from "../order/store";
import { OrderMap } from "./OrderMap";
import { Tick } from "../ui/icons";
import { Dialog, Note } from "../ui/parts";

const stages: Stage[] = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
];
const names = [
  "Order placed",
  "Accepted",
  "Preparing",
  "Out for delivery",
  "Delivered",
];
const titles = [
  "It’s ordered",
  "The kitchen said yes",
  "Being made now",
  "On its way",
  "Delivered",
];

export function Track() {
  const { state, route, go, run, commit, load, again } = useTwiggy();
  const now = useNow(5000);
  const [asking, ask] = useState(false);
  const [chosen, choose] = useState("");
  const batch = state.orders?.length
    ? state.orders
    : state.order
      ? [state.order]
      : [];
  const order = batch.find((o) => o.order_id === (chosen || route.id)) ?? batch[0];
  if (!order)
    return (
      <main className="page enter col g24" style={{ width: "100%" }}>
        <h1 className="d1">No order yet</h1>
        <p className="lead">When you place one, you can follow it here.</p>
        <button
          className="btn"
          style={{ alignSelf: "flex-start" }}
          onClick={() => go("browse")}
        >
          Browse food
        </button>
      </main>
    );

  const cancelled = order.status === "CANCELLED";
  const at = stages.indexOf(order.status as Stage);
  const restaurant = order.lines[0].restaurant;
  const left = Math.max(1, Math.round((order.timeline.DELIVERED - now) / 60));
  const notes = [
    "The kitchen has your order",
    `${restaurant} said yes`,
    "Your food is being made",
    "On its way to you",
    "Enjoy it while it’s hot",
  ];
  const cancel = () =>
    run(async () => {
      ask(false);
      const done = await api<Order>("tools/cancel_order", {
        order_id: order.order_id,
      });
      if (state.order?.order_id === done.order_id) commit({ order: done });
      await load();
    });
  return (
    <main className="page enter col g32" style={{ width: "100%" }}>
      {batch.length > 1 && (
        <div className="tabs" role="group" aria-label="Your deliveries">
          {batch.map((o) => (
            <button
              key={o.order_id}
              className={o === order ? "on" : ""}
              aria-pressed={o === order}
              onClick={() => choose(o.order_id)}
            >
              {o.lines[0].restaurant}
            </button>
          ))}
        </div>
      )}
      <div className="col g16" role="status">
        <span className={cancelled ? "stage red" : "stage ok"}>
          {cancelled ? "Cancelled" : "Order confirmed"}
        </span>
        <h1 className="d1">
          {cancelled ? "Your order is cancelled" : titles[at]}
        </h1>
        <p className="lead">
          {cancelled
            ? "The kitchen hadn’t started, so your payment is refunded."
            : at === 4
              ? "That’s everything. Hope it’s a good one."
              : `Arriving in about ${left} ${left === 1 ? "minute" : "minutes"}.${at ? "" : " We’ll update this page as it moves."}`}
        </p>
      </div>
      {batch.some((o) => o.status !== "CANCELLED") && (
        <OrderMap ids={batch.map((o) => o.order_id)} />
      )}
      <div className="two">
        <section className="col g24">
          {cancelled ? (
            <div className="col g16">
              <p className="lead">
                Changed your mind about dinner, or just this dinner?
              </p>
              <div className="row wrap">
                <button className="btn" onClick={() => again(order.lines)}>
                  Put it back in my bag
                </button>
                <button className="btn line" onClick={() => go("browse")}>
                  Browse again
                </button>
              </div>
            </div>
          ) : (
            <ol className="steps">
              {names.map((name, i) => (
                <li
                  key={name}
                  className={
                    i < at || at === 4 ? "done" : i === at ? "now" : ""
                  }
                  aria-current={i === at ? "step" : undefined}
                >
                  <span className="dot">
                    <Tick />
                  </span>
                  <div style={{ paddingTop: 3 }}>
                    <p className="t1">{name}</p>
                    <p className="soft sm">{i <= at ? notes[i] : ""}</p>
                  </div>
                  <span className="soft num" style={{ paddingTop: 5 }}>
                    {i <= at
                      ? clock(order.timeline[stages[i]])
                      : i === 4
                        ? "about " + clock(order.timeline.DELIVERED)
                        : ""}
                  </span>
                </li>
              ))}
            </ol>
          )}
        </section>
        <aside className="rcpt col g16">
          <div className="row between base">
            <h2 className="d3">{restaurant}</h2>
            <strong className="t1 num">{inr(order.total)}</strong>
          </div>
          <div>
            {order.lines.map((d) => (
              <p
                key={d.id}
                className="row between"
                style={{
                  padding: "8px 0",
                  borderTop: "1px solid var(--line)",
                }}
              >
                <span>
                  {d.quantity} × {d.name}
                </span>
                <span className="num">{inr(d.price * d.quantity)}</span>
              </p>
            ))}
          </div>
          <p className="row between">
            <span>Payment</span>
            <b className="b">{cancelled ? "Refunded" : "Paid"} (simulated)</b>
          </p>
          <p className="sm soft" style={{ overflowWrap: "anywhere" }}>
            Order {order.order_id} · {order.deliver_to}
          </p>
          {!cancelled && at < 2 && (
            <div className="col g8">
              <button className="btn line full" onClick={() => ask(true)}>
                Cancel order
              </button>
              <p className="sm soft">
                You can cancel until the kitchen starts preparing.
              </p>
            </div>
          )}
          {!cancelled && at >= 2 && at < 4 && (
            <Note>
              The kitchen has started, so this order can’t be cancelled now.
            </Note>
          )}
        </aside>
      </div>
      {asking && (
        <Dialog
          label="Cancel this order?"
          className="dlg"
          close={() => ask(false)}
        >
          <h2 className="d2">Cancel this order?</h2>
          <p>
            {at < 2
              ? "The kitchen hasn’t started yet, so there’s still time. Your payment will be refunded."
              : "The kitchen has just started, so it’s too late to cancel."}
          </p>
          {at < 2 && (
            <button className="btn big full" onClick={cancel}>
              Yes, cancel it
            </button>
          )}
          <button className="btn line full" onClick={() => ask(false)}>
            Keep my order
          </button>
        </Dialog>
      )}
    </main>
  );
}
