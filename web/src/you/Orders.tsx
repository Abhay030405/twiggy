"use client";
import { useEffect, useState } from "react";
import { api, type Dish, type Order, type Spending } from "../lib/api";
import { inr } from "../lib/dish";
import { useTwiggy } from "../order/store";
import { Allergens, Picture, YouTabs } from "../ui/parts";

const states: Record<string, string> = {
  PLACED: "Placed",
  ACCEPTED: "Accepted",
  PREPARING: "Preparing",
  OUT_FOR_DELIVERY: "On its way",
  DELIVERED: "Delivered",
  CANCELLED: "Cancelled",
};
function day(seconds: number) {
  const date = new Date(seconds * 1000);
  const today = new Date();
  if (date.toDateString() === today.toDateString()) return "Today";
  today.setDate(today.getDate() - 1);
  if (date.toDateString() === today.toDateString()) return "Yesterday";
  return date.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
}

export function Orders() {
  const { state, go, again, quantity, step, say } = useTwiggy();
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [usual, setUsual] = useState<Dish | null>(null);
  const [spent, setSpent] = useState<Spending | null>(null);
  const latest = state.order && state.order.order_id + state.order.status;
  const { diet, allergens, city, budget } = state.profile;
  useEffect(() => {
    let current = true;
    Promise.all([
      api<{ orders: Order[] }>("orders"),
      api<{ dishes: Dish[] }>("tools/get_usual", {}),
      api<Spending>("tools/get_spending", {}),
    ])
      .then(([a, b, c]) => {
        if (!current) return;
        setOrders(a.orders);
        setUsual(b.dishes[0] ?? null);
        setSpent(c);
      })
      .catch((e) => current && say(e.message, true));
    return () => {
      current = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [latest, diet, city, budget, allergens.join()]);

  const times = (orders ?? []).filter(
    (o) =>
      o.status !== "CANCELLED" && o.lines.some((d) => d.id === usual?.id),
  ).length;
  const count = usual ? quantity(usual.id) : 0;
  return (
    <main className="page enter col g48" style={{ width: "100%" }}>
      <YouTabs />
      <section className="col g24">
        <h1 className="d1">{usual || !orders ? "Your usual" : "Your orders"}</h1>
        {usual && (
          <div
            className="rec"
            style={{ maxWidth: 900, background: "var(--sage)" }}
          >
            <Picture dish={usual} alt={usual.name} />
            <div className="rec-b">
              <h2 className="d3">{usual.name}</h2>
              <p className="soft">
                {usual.restaurant} · ordered{" "}
                {times === 1 ? "once" : times + " times"}
              </p>
              <div className="row base g16">
                <strong className="d3 num">{inr(usual.price)}</strong>
                <b className="b num">{usual.eta} min</b>
              </div>
              <Allergens dish={usual} />
              <p className="sm soft">Available now, at today’s price.</p>
              <div>
                <button
                  className="btn"
                  onClick={(e) => step(usual, 1, e.currentTarget)}
                >
                  {count ? `In your bag (${count})` : "Add to bag"}
                </button>
              </div>
            </div>
          </div>
        )}
        {orders && !orders.length && (
          <div className="col g16">
            <p className="lead">
              Nothing here yet. Once you’ve ordered, your usual and your past
              orders wait for you on this page.
            </p>
            <button
              className="btn"
              style={{ alignSelf: "flex-start" }}
              onClick={() => go("browse")}
            >
              Browse food
            </button>
          </div>
        )}
        {!orders && <p className="lead">Looking up your orders…</p>}
      </section>
      {!!spent?.orders && (
        <section className="col g16" aria-label="Spending this month">
          <h2 className="d2">Your {spent.month} so far</h2>
          <dl className="facts" style={{ maxWidth: 900 }}>
            <div>
              <dt>Spent</dt>
              <dd className="num">{inr(spent.total)}</dd>
            </div>
            <div>
              <dt>Average order</dt>
              <dd className="num">{inr(spent.average)}</dd>
            </div>
            <div>
              <dt>Above your {inr(spent.budget)} budget</dt>
              <dd className="num">
                {spent.over_budget} of {spent.orders}
              </dd>
            </div>
          </dl>
        </section>
      )}
      {!!orders?.length && (
        <section className="col g16">
          <h2 className="d2">Past orders</h2>
          <ul className="rlist">
            {orders.map((o, i) => (
              <li key={o.order_id}>
                <div className="rrow">
                  <div>
                    <p className="d3">{o.lines[0].restaurant}</p>
                    <p className="soft">
                      {o.lines
                        .map((d) => `${d.quantity} × ${d.name}`)
                        .join(", ")}
                    </p>
                  </div>
                  <span className="soft">{day(o.timeline.PLACED)}</span>
                  <span className="num b">{inr(o.total)}</span>
                  <span
                    className={
                      o.status === "CANCELLED"
                        ? "stage red"
                        : o.status === "DELIVERED"
                          ? "stage"
                          : "stage ok"
                    }
                  >
                    {states[o.status]}
                  </span>
                  {!i && !["DELIVERED", "CANCELLED"].includes(o.status) ? (
                    <button className="link" onClick={() => go("track")}>
                      Follow it
                    </button>
                  ) : (
                    <button className="link" onClick={() => again(o.lines)}>
                      Order again
                    </button>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}
