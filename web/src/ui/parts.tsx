"use client";
import { type ReactNode, useEffect, useRef } from "react";
import type { Dish } from "../lib/api";
import { allergens, diet, photo, short } from "../lib/dish";
import { useTwiggy } from "../order/store";
import { Info, NonVegMark, VegMark } from "./icons";

export function Diet({ dish }: { dish: Dish }) {
  const kind = { veg: "", egg: "egg", nonveg: "non" }[dish.veg_type];
  return (
    <span className={"mk " + kind}>
      {dish.veg_type === "veg" ? <VegMark /> : <NonVegMark />}
      {diet(dish)}
    </span>
  );
}

export function Allergens({ dish }: { dish: Dish }) {
  return (
    <p className={dish.allergens.length ? "al" : "al miss"}>{allergens(dish)}</p>
  );
}

export function Picture({ dish, alt = "" }: { dish: Dish; alt?: string }) {
  const src = photo(dish);
  return src ? (
    <span className="ph" style={{ display: "block" }}>
      <img src={src} alt={alt} />
    </span>
  ) : (
    <span className="ph noph" aria-hidden="true">
      {short(dish)}
    </span>
  );
}

export function Stepper({ dish, named }: { dish: Dish; named?: boolean }) {
  const { quantity, step } = useTwiggy();
  const suffix = named ? " " + dish.name : "";
  return (
    <span className="qty">
      <button aria-label={"Remove one" + suffix} onClick={() => step(dish, -1)}>
        −
      </button>
      <span className="num b">{quantity(dish.id)}</span>
      <button
        aria-label={"Add one" + suffix}
        disabled={quantity(dish.id) >= 20}
        onClick={() => step(dish, 1)}
      >
        +
      </button>
    </span>
  );
}

export function AddOrStep({ dish }: { dish: Dish }) {
  const { quantity, step } = useTwiggy();
  return quantity(dish.id) ? (
    <Stepper dish={dish} />
  ) : (
    <button
      className="add"
      aria-label={`Add ${dish.name} to bag`}
      onClick={(e) => step(dish, 1, e.currentTarget)}
    >
      Add
    </button>
  );
}

export function Note({
  tone = "",
  children,
}: {
  tone?: "" | "warn" | "red";
  children: ReactNode;
}) {
  return (
    <div className={"note " + tone}>
      <Info />
      <span>{children}</span>
    </div>
  );
}

/** Keeps focus inside while open, closes on Escape and returns focus after. */
export function useDialog<T extends HTMLElement>(open: boolean, close: () => void) {
  const box = useRef<T>(null);
  const closing = useRef(close);
  closing.current = close;
  useEffect(() => {
    if (!open || !box.current) return;
    const before = document.activeElement as HTMLElement | null;
    const inside = () =>
      [
        ...box.current!.querySelectorAll<HTMLElement>(
          "button:not(:disabled),input,select,a[href]",
        ),
      ].filter((e) => e.offsetParent !== null || e.getClientRects().length);
    inside()[0]?.focus({ preventScroll: true });
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") closing.current();
      if (e.key !== "Tab") return;
      const all = inside();
      const last = all[all.length - 1];
      if (e.shiftKey && document.activeElement === all[0]) {
        e.preventDefault();
        last?.focus();
      } else if (!e.shiftKey && document.activeElement === last) {
        e.preventDefault();
        all[0]?.focus();
      }
    };
    // Keep the scrollbar's space, so the page doesn't shift when it goes.
    const bar = innerWidth - document.documentElement.clientWidth;
    document.body.style.paddingRight = bar ? bar + "px" : "";
    document.documentElement.classList.add("locked");
    addEventListener("keydown", key);
    return () => {
      removeEventListener("keydown", key);
      document.documentElement.classList.remove("locked");
      document.body.style.paddingRight = "";
      before?.focus({ preventScroll: true });
    };
  }, [open]);
  return box;
}

export function Dialog({
  label,
  className,
  close,
  children,
}: {
  label: string;
  className: string;
  close: () => void;
  children: ReactNode;
}) {
  const box = useDialog<HTMLElement>(true, close);
  return (
    <div className="veil" onMouseDown={(e) => e.target === e.currentTarget && close()}>
      <section
        ref={box}
        className={"sheet " + className}
        role="dialog"
        aria-modal="true"
        aria-label={label}
      >
        {children}
      </section>
    </div>
  );
}

export function YouTabs() {
  const { route, go } = useTwiggy();
  return (
    <div
      className="tabs only-s"
      role="group"
      aria-label="Your pages"
      style={{ alignSelf: "stretch" }}
    >
      {(
        [
          ["prefs", "Preferences"],
          ["orders", "Orders"],
          ["account", "Account"],
        ] as const
      ).map(([screen, name]) => (
        <button
          key={screen}
          className={route.screen === screen ? "on" : ""}
          onClick={() => go(screen)}
        >
          {name}
        </button>
      ))}
    </div>
  );
}
