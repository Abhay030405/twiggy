"use client";
import { inr, short, size } from "../lib/dish";
import { useTwiggy } from "../order/store";
import type { Chat } from "./useChat";

/** One order that suits everyone, with who each dish is for. */
export function MealPlan({ chat }: { chat: Chat }) {
  const { offline, openSheet } = useTwiggy();
  const plan = chat.latest?.plan;
  if (!plan) return null;
  return (
    <section className="genieReceipt mealPlan col g16" aria-label="Meal plan">
      <span className="stage">Plan for {plan.size}, not in your bag yet</span>
      <div className="col g4">
        <h2 className="d2">One meal for everyone</h2>
        <p className="soft">
          {plan.restaurant}, here in about {plan.eta} min
        </p>
      </div>
      <ul className="planRows">
        {plan.items.map(({ dish, quantity, people }) => (
          <li key={dish.id} className="receiptLine">
            <button onClick={() => openSheet(dish)}>
              <b>
                {quantity} × {short(dish)}
              </b>
              <span className="soft">
                {size(dish) && size(dish) + ". "}For {people.join(", ")}
              </span>
            </button>
            <b className="num">{inr(dish.price * quantity)}</b>
          </li>
        ))}
      </ul>
      <div className="receiptLine d2">
        <span>Total</span>
        <span className="num">{inr(plan.total)}</span>
      </div>
      <p>
        About {inr(plan.per_person)} each. Your own saved diet and allergies apply
        to every dish.
      </p>
      {!!plan.unlisted.length && (
        <p>
          No allergens listed for {plan.unlisted.join(", ")}. That means the
          information is missing, so ask the kitchen.
        </p>
      )}
      <div className="row wrap g16">
        <button
          className="btn big"
          disabled={offline}
          onClick={() => chat.say(plan.replaces ? "Replace my bag" : "Add it")}
        >
          {plan.replaces ? "Replace my bag" : "Add this meal"}
        </button>
        <button className="link" onClick={() => chat.say("no")}>
          No thanks
        </button>
      </div>
    </section>
  );
}
