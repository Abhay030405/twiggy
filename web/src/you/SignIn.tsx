"use client";
import { type FormEvent, type ReactNode, useId, useState } from "react";
import { api, ApiError } from "../lib/api";
import { inr, photo, short } from "../lib/dish";
import { useTwiggy } from "../order/store";
import { Tick } from "../ui/icons";
import { Note } from "../ui/parts";
import "./signin.css";

const MIN = 10;

/** During setup, the page moves on by itself once the account is ready. */
export function SignIn({
  inSetup,
  children,
}: {
  inSetup?: boolean;
  children?: ReactNode;
}) {
  const { state, go, load, renew, pause, say } = useTwiggy();
  const [creating, create] = useState(!!inSetup);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [password, setPassword] = useState("");
  const [visible, show] = useState(false);
  const hint = useId();
  const field = useId();
  const { lines } = state.cart;
  const count = lines.reduce((n, d) => n + d.quantity, 0);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const credentials = {
      email: new FormData(e.currentTarget).get("email"),
      password,
    };
    setBusy(true);
    setError("");
    try {
      const { city, diet, allergens, budget } = state.profile;
      // The guest session ends here, so stop listening to it first.
      pause();
      let dropped = 0;
      if (creating)
        await api("signup", {
          credentials,
          profile: { city, diet, allergens, budget },
        });
      else
        dropped = (await api<{ left_out: number }>("login", credentials))
          .left_out;
      await load();
      renew();
      say(
        dropped
          ? `You’re signed in. ${dropped} ${dropped === 1 ? "dish was" : "dishes were"} left out of your bag, because your saved preferences or city rule them out.`
          : creating
            ? "Account created."
            : "You’re signed in.",
      );
      if (!inSetup) go("browse");
    } catch (e) {
      const { status, message } = e as ApiError;
      renew();
      setError(
        {
          401: "That email and password don’t match. Check them and try again.",
          409: "An account already uses this email. Sign in instead.",
          422: creating
            ? "That email address doesn’t look right. Check it and try again."
            : "That email and password don’t match. Check them and try again.",
        }[status] ?? message,
      );
      setBusy(false);
    }
  }
  const long = password.length >= MIN;
  return (
    <div className="auth">
      <section className="authForm">
        <div className="authBody" key={String(creating)}>
          {children}
          <div className="col g8">
            <h1 className="d1">
              {creating ? "Create your account" : "Welcome back"}
            </h1>
            <p className="lead">
              {count
                ? `The ${count === 1 ? "dish" : count + " dishes"} in your bag will come with you.`
                : creating
                  ? "Save your address, diet and usual orders in one place."
                  : "Sign in to use your saved address, diet and orders."}
            </p>
          </div>
          <form className="form" onSubmit={submit}>
            <label>
              Email
              <input
                className="field"
                type="email"
                name="email"
                required
                autoComplete="email"
              />
            </label>
            <div className="col g8">
              <label className="b" htmlFor={field}>
                Password
              </label>
              <div className="secret">
                <input
                  id={field}
                  className="field"
                  type={visible ? "text" : "password"}
                  required
                  minLength={creating ? MIN : undefined}
                  maxLength={128}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete={creating ? "new-password" : "current-password"}
                  aria-describedby={creating ? hint : undefined}
                />
                <button
                  type="button"
                  aria-label={visible ? "Hide password" : "Show password"}
                  onClick={() => show(!visible)}
                >
                  {visible ? "Hide" : "Show"}
                </button>
              </div>
              {creating && (
                <p id={hint} className={"enough" + (long ? " ok" : "")}>
                  <Tick />
                  At least {MIN} characters
                </p>
              )}
            </div>
            {error && (
              <div role="alert">
                <Note tone="red">{error}</Note>
              </div>
            )}
            <button className="btn big" disabled={busy}>
              {busy ? "One moment…" : creating ? "Create account" : "Sign in"}
            </button>
          </form>
          <div className="authMore">
            <p>
              {creating ? "Already have an account?" : "New to Twiggy?"}{" "}
              <button
                className="link"
                disabled={busy}
                onClick={() => {
                  create(!creating);
                  setError("");
                }}
              >
                {creating ? "Sign in instead" : "Create an account"}
              </button>
            </p>
            <button className="link soft" onClick={() => go("browse")}>
              Keep browsing as a guest
            </button>
          </div>
        </div>
      </section>
      <Table creating={creating} />
    </div>
  );
}

/** What this person is about to order, or a laid table when the bag is empty. */
function Table({ creating }: { creating: boolean }) {
  const { state } = useTwiggy();
  const { lines, total } = state.cart;
  const dish = lines.find((d) => photo(d));
  const src = dish
    ? photo(dish)!
    : `/photos/${creating ? "paneer" : "curries"}.jpg`;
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
