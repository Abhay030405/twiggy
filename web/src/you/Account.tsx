"use client";
import { type FormEvent, useState } from "react";
import { api, ApiError } from "../lib/api";
import { useTwiggy } from "../order/store";
import { Note, YouTabs } from "../ui/parts";

export function Account() {
  const { state } = useTwiggy();
  return (
    <main className="page enter col g32" style={{ width: "100%" }}>
      <YouTabs />
      <div className="two">
        {state.email ? <SignedIn email={state.email} /> : <SignIn />}
        <Connect />
      </div>
    </main>
  );
}

function SignIn() {
  const { state, go, load, renew, say } = useTwiggy();
  const [creating, create] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const fields = new FormData(e.currentTarget);
    const credentials = {
      email: fields.get("email"),
      password: fields.get("password"),
    };
    setBusy(true);
    setError("");
    try {
      const { city, diet, allergens, budget } = state.profile;
      if (creating)
        await api("signup", {
          credentials,
          profile: { city, diet, allergens, budget },
        });
      else await api("login", credentials);
      await load();
      renew();
      say(creating ? "Account created." : "You’re signed in.");
      go("browse");
    } catch (e) {
      const { status, message } = e as ApiError;
      setError(
        status === 422
          ? "Check the email address, and use at least 10 characters for the password."
          : message,
      );
      setBusy(false);
    }
  }
  const tab = (name: string, value: boolean) => (
    <button
      className={creating === value ? "on" : ""}
      aria-pressed={creating === value}
      onClick={() => {
        create(value);
        setError("");
      }}
    >
      {name}
    </button>
  );
  return (
    <section className="col g24" style={{ maxWidth: 460 }}>
      <div className="tabs" role="group" aria-label="Sign in or create account">
        {tab("Sign in", false)}
        {tab("Create account", true)}
      </div>
      <h1 className="d1">{creating ? "Keep your preferences" : "Welcome back"}</h1>
      <p className="lead">
        {creating
          ? "We’ll save your city, diet and exclusions. You’ll start with a new bag."
          : "Pick up with your saved preferences and bag."}
      </p>
      <form className="form" onSubmit={submit}>
        <label>
          Email
          <input
            className="field"
            type="email"
            name="email"
            required
            autoComplete="email"
            placeholder="you@example.com"
          />
        </label>
        <label>
          Password
          <input
            className="field"
            type="password"
            name="password"
            required
            minLength={10}
            maxLength={128}
            autoComplete={creating ? "new-password" : "current-password"}
            placeholder="At least 10 characters"
          />
        </label>
        {error && (
          <div role="alert">
            <Note tone="red">{error}</Note>
          </div>
        )}
        <button className="btn big" disabled={busy}>
          {creating ? "Create account" : "Sign in"}
        </button>
        <button
          type="button"
          className="link"
          style={{ justifyContent: "center" }}
          onClick={() => go("browse")}
        >
          Keep browsing as a guest
        </button>
      </form>
    </section>
  );
}

function SignedIn({ email }: { email: string }) {
  const { go, say } = useTwiggy();
  return (
    <section className="col g24" style={{ maxWidth: 460 }}>
      <h1 className="d1">You’re signed in</h1>
      <p className="lead" style={{ overflowWrap: "anywhere" }}>
        {email}. Your preferences, bag and orders are saved to this account.
      </p>
      <div className="form">
        <button className="btn big" onClick={() => go("prefs")}>
          See what Genie remembers
        </button>
        <button
          className="btn line"
          onClick={() =>
            api("logout", {})
              // A full load clears everything this account left in memory.
              .then(() => location.replace("/"))
              .catch((e) => say(e.message, true))
          }
        >
          Sign out
        </button>
      </div>
    </section>
  );
}

function Connect() {
  const { say } = useTwiggy();
  const [token, setToken] = useState("");
  const [copied, setCopied] = useState(false);
  return (
    <aside className="rcpt col g16">
      <h2 className="d3">Use Twiggy from another assistant</h2>
      <p>
        Create a private token and a compatible MCP assistant can search, fill
        this same bag and place orders you approve.
      </p>
      {!token ? (
        <button
          className="btn line full"
          onClick={() =>
            api<{ token: string }>("token", {})
              .then((r) => setToken(r.token))
              .catch((e) => say(e.message, true))
          }
        >
          Create token
        </button>
      ) : (
        <div className="col g8">
          <p className="lab">Your token, shown once</p>
          <p className="code" data-token>
            {token}
          </p>
          <button
            className="btn line full"
            onClick={() =>
              navigator.clipboard
                .writeText(token)
                .then(() => {
                  setCopied(true);
                  setTimeout(() => setCopied(false), 1800);
                })
                .catch(() => say("Couldn’t copy. Select the token instead.", true))
            }
          >
            {copied ? "Copied" : "Copy"}
          </button>
          <Note tone="red">
            Anyone with this token can order as you for seven days. Don’t share
            it.
          </Note>
        </div>
      )}
      <p className="sm soft">Tokens stop working after seven days.</p>
    </aside>
  );
}
