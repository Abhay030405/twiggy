"use client";
import type { ReactNode } from "react";
import { inr, photo, short } from "../lib/dish";
import { useTwiggy } from "../order/store";
import "./signin.css";

/** One step on the left, with a picture of the food or the map beside it. */
export function Split({
  panel,
  children,
}: {
  panel: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="auth">
      <section className="authForm">
        <div className="authBody">{children}</div>
      </section>
      {panel}
    </div>
  );
}

/** What this person is about to order, or a laid table when the bag is empty. */
export function BagPanel({ empty }: { empty: string }) {
  const { state } = useTwiggy();
  const { lines, total } = state.cart;
  const dish = lines.find((d) => photo(d));
  const src = dish
    ? photo(dish)!
    : `/photos/${empty}.jpg`;
  return (
    <aside className="authTable" aria-label={lines.length ? "Your bag" : undefined}>
      <img key={src} src={src} alt="" />
      {!!lines.length && (
        <div className="slip">
          <h2 className="d3">In your bag</h2>
          <ul>
            {lines.slice(0, 3).map((d) => (
              <li key={d.id}>
                <span>
                  {d.quantity} × {short(d)}
                </span>
                <span className="num">{inr(d.price * d.quantity)}</span>
              </li>
            ))}
            {lines.length > 3 && (
              <li className="soft">and {lines.length - 3} more</li>
            )}
          </ul>
          <p className="row between b">
            <span>Total</span>
            <span className="num">{inr(total)}</span>
          </p>
        </div>
      )}
    </aside>
  );
}
