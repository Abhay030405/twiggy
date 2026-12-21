"use client";
import { useEffect, useState } from "react";
import { api, type Order } from "../lib/api";
import { short, inr } from "../lib/dish";
import { useNow, useTwiggy } from "../order/store";
import type { Chat } from "./useChat";
import type { Trace } from "./stream";
import "./conversation.css";

const verbs: Record<string, string> = {
  view_cart: "Check bag",
  add_to_cart: "Add dish",
  update_cart_item: "Change quantity",
  replace_cart_item: "Swap dish",
  preview_order: "Review price",
  place_order: "Place order",
  search_restaurants: "Search menus",
  get_profile: "Check preferences",
  get_menu: "Check menu",
  track_order: "Track order",
  get_usual: "Find usual",
  get_suggestions: "Find ideas",
  plan_meal: "Plan the meal",
  fill_cart: "Add the meal",
  compare_prices: "Compare kitchens",
  get_spending: "Add up orders",
};
export function Tools({
  calls,
  live = false,
}: {
  calls: Trace[];
  live?: boolean;
}) {
  if (!calls?.length) return null;
  const last = calls.at(-1)!;
  return (
    <details className="toolSteps">
      <summary>
        {live
          ? (verbs[last.tool] ?? last.tool) + "…"
          : calls.length + " tool call" + (calls.length === 1 ? "" : "s")}
      </summary>
      <ol>
        {calls.map((c, i) => (
          <li key={i}>
            <span>
              {verbs[c.tool] ?? c.tool} <code>{c.tool}</code>
            </span>
            <span>
              {c.ms === undefined
                ? "Running…"
                : String(c.outcome).replaceAll("_", " ") + " · " + c.ms + " ms"}
            </span>
          </li>
        ))}
      </ol>
    </details>
  );
}

const stages = [
  "PLACED",
  "ACCEPTED",
  "PREPARING",
  "OUT_FOR_DELIVERY",
  "DELIVERED",
  "CANCELLED",
];
function Timeline({ order }: { order: Order }) {
  const { updates, streamRevision, state, offline, go } = useTwiggy();
  const [saved, save] = useState(order.status);
  const id = order.order_id;
  const latest = state.order?.order_id === id ? state.order.status : undefined;
  const status =
    stages[
      Math.max(
        ...[saved, latest, updates[id]?.status].map((s) =>
          stages.indexOf(s ?? ""),
        ),
      )
    ];
  const terminal = status === "CANCELLED" || status === "DELIVERED";
  useEffect(() => {
    if (terminal || latest) return;
    let alive = true;
    api<Order>("orders/" + encodeURIComponent(id))
      .then((o) => {
        if (alive) save(o.status);
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [id, latest, terminal, streamRevision]);
  return (
    <div className="chatTimeline" aria-live="polite">
      <b>
        Order {id.slice(-6)} · {inr(order.total)}
      </b>
      <p>
        {offline ? "Last known status" : "Simulated delivery"} ·{" "}
        {status.replaceAll("_", " ").toLowerCase()}
      </p>
      {status !== "CANCELLED" && (
        <ol aria-label="Order progress">
          {stages.slice(0, 5).map((s, i) => (
            <li
              key={s}
              aria-current={s === status ? "step" : undefined}
              className={i <= stages.indexOf(status) ? "reached" : ""}
            >
              {s.replaceAll("_", " ").toLowerCase()}
            </li>
          ))}
        </ol>
      )}
      {latest && (
        <button className="link" onClick={() => go("track")}>
          View order
          {["PLACED", "ACCEPTED"].includes(status) ? " or cancel" : ""}
        </button>
      )}
    </div>
  );
}

export function Conversation({ chat }: { chat: Chat }) {
  const { messages, thinking, retry, calls, partial, say } = chat;
  return (
    <>
      {messages.map((m, i) => (
        <div className={m.me ? "me" : "genieAnswer"} key={i}>
          {!m.me && <Tools calls={m.answer?.trace ?? []} />}
          <p className={m.me ? "" : "gsay"}>{m.text}</p>
          {m.answer?.choice && i === messages.length - 1 && (
            <div className="row wrap g16">
              {m.answer.choice.ids.map((id) => (
                <button
                  className="link"
                  key={id}
                  onClick={() =>
                    say("Swap " + id + " for something less spicy", id)
                  }
                >
                  {id}
                </button>
              ))}
            </div>
          )}
          {m.answer?.order &&
            !messages
              .slice(i + 1)
              .some(
                (next) =>
                  next.answer?.order?.order_id === m.answer?.order?.order_id,
              ) && <Timeline order={m.answer.order} />}
        </div>
      ))}
      {thinking && (
        <div>
          <Tools calls={calls} live />
          <p className="gsay soft">{partial || "Checking your request…"}</p>
        </div>
      )}
      {retry && (
        <div role="alert">
          Connection interrupted. Check your bag before making changes.{" "}
          <button className="link" onClick={retry}>
            Recover reply
          </button>
        </div>
      )}
    </>
  );
}

export function ChatBag({ chat }: { chat: Chat }) {
  const { state, openBag, offline } = useTwiggy();
  const now = useNow(1000);
  const q = chat.latest?.quote;
  const cart = q ?? state.cart;
  const seconds = q ? Math.ceil(q.expires_at - now) : 0;
  const valid =
    q &&
    seconds > 0 &&
    state.quote?.confirmation_id === q.confirmation_id &&
    state.quote.first_yes === q.first_yes;
  return (
    <section className="genieReceipt col g24" aria-label="Bag in Genie">
      <span className="stage">
        {q
          ? "Order preview"
          : chat.latest?.order
            ? "Simulated order"
            : "Shared with Browse"}
      </span>
      <h2 className="d1">
        {q ? "Review your bag" : chat.latest?.order ? "Your order" : "Your bag"}
      </h2>
      {(chat.latest?.order?.lines ?? cart.lines).map((line) => (
        <div key={line.id} className="receiptLine">
          <span>
            {line.quantity} × {short(line)}
          </span>
          <b>{inr(line.price * line.quantity)}</b>
        </div>
      ))}
      {!cart.lines.length && !chat.latest?.order && (
        <p className="lead">Ask for a dish or browse a menu to get started.</p>
      )}
      <div className="receiptLine d2">
        <span>Total</span>
        <span>{inr(chat.latest?.order?.total ?? cart.total)}</span>
      </div>
      {q && (
        <>
          <p>
            {q.deliver_to} · {q.eta} min · Simulated delivery
          </p>
          {q.over_budget && (
            <b>Above your default budget of {inr(state.profile.budget)}.</b>
          )}
          {q.lines.some((l) => !l.allergens.length) && (
            <p>
              Some allergen lists are missing. Check with the kitchen before
              eating.
            </p>
          )}
        </>
      )}
      {valid ? (
        <>
          <p>
            {q.first_yes
              ? "Above ₹2,000. Confirm this amount again."
              : "Say yes or confirm below."}{" "}
            Price held for {Math.floor(seconds / 60)}:
            {String(seconds % 60).padStart(2, "0")}
          </p>
          <div className="row wrap g16">
            <button
              disabled={offline}
              className="btn big"
              onClick={() => chat.say("yes")}
            >
              {q.first_yes ? "Confirm again" : "Confirm"} {inr(q.total)}
            </button>
            <button className="link" onClick={() => chat.say("no")}>
              No, keep my bag
            </button>
          </div>
        </>
      ) : (
        !chat.latest?.order && (
          <>
            {q && <p role="status">This preview is no longer current.</p>}
            {!!state.cart.lines.length && (
              <button
                className="btn big"
                onClick={() => chat.say("Review my bag")}
              >
                Review my bag
              </button>
            )}
            <button className="link" onClick={() => openBag(true)}>
              Open bag
            </button>
          </>
        )
      )}
    </section>
  );
}

export function SpeechControls({ chat }: { chat: Chat }) {
  const { speech, latest } = chat;
  if (!speech.supported) return null;
  return (
    <div className="speechActions">
      <button
        type="button"
        aria-pressed={speech.enabled}
        onClick={speech.toggle}
      >
        Read replies aloud · {speech.enabled ? "On" : "Off"}
      </button>
      {speech.speaking ? (
        <button onClick={speech.stop}>Stop audio</button>
      ) : (
        latest &&
        !chat.thinking && (
          <button onClick={() => speech.read(latest.message)}>Replay</button>
        )
      )}
      {speech.error && <span>{speech.error}</span>}
      {speech.enabled && <span>Some voices use an online service.</span>}
    </div>
  );
}
