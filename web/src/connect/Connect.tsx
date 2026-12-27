"use client";

import { type FormEvent, useCallback, useEffect, useState } from "react";
import { api, ApiError } from "../lib/api";
import { Mark, Wordmark } from "../ui/Logo";
import { Note } from "../ui/parts";

type Ask = {
  client: string;
  redirect_host: string;
  scope: "read" | "cart" | "order";
};

const can: Record<Ask["scope"], string[]> = {
  read: ["See menus, your bag, your preferences and your orders"],
  cart: [
    "See menus, your bag, your preferences and your orders",
    "Add and remove dishes in your bag",
  ],
  order: [
    "See menus, your bag, your preferences and your orders",
    "Add and remove dishes in your bag",
    "Place, track and cancel simulated orders",
  ],
};

/** OAuth consent for a remote MCP client such as a claude.ai connector. */
export function Connect() {
  const [request, setRequest] = useState("");
  const [ask, setAsk] = useState<Ask | null>(null);
  const [needsSignIn, setNeedsSignIn] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async (id: string) => {
    setError("");
    try {
      setAsk(await api<Ask>("oauth/requests/" + encodeURIComponent(id)));
      setNeedsSignIn(false);
    } catch (e) {
      const { status, message } = e as ApiError;
      if (status === 401 || status === 403) setNeedsSignIn(true);
      else setError(message);
    }
  }, []);

  useEffect(() => {
    const id = new URLSearchParams(location.search).get("request") ?? "";
    setRequest(id);
    if (id) load(id);
    else
      setError(
        "This link is incomplete. Start connecting again from your assistant.",
      );
  }, [load]);

  async function signIn(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      await api("login", {
        email: form.get("email"),
        password: form.get("password"),
      });
      await load(request);
    } catch (err) {
      const { status, message } = err as ApiError;
      setError(
        status === 401 || status === 422
          ? "That email and password don’t match. Check them and try again."
          : message,
      );
    }
    setBusy(false);
  }

  async function decide(allow: boolean) {
    setBusy(true);
    setError("");
    try {
      const { redirect } = await api<{ redirect: string }>(
        "oauth/requests/" + encodeURIComponent(request),
        { allow },
      );
      location.assign(redirect);
    } catch (e) {
      setError((e as ApiError).message);
      setBusy(false);
    }
  }

  return (
    <div className="tw" style={{ minHeight: "100vh" }}>
      <header className="head land-head">
        <div className="head-in">
          <a className="brand" href="/" aria-label="Twiggy Genie home">
            <Mark />
            <Wordmark />
          </a>
        </div>
      </header>
      <main className="authForm">
        <div className="authBody">
          {needsSignIn ? (
            <>
              <div className="col g8">
                <h1 className="d1">Sign in to connect</h1>
                <p className="lead">
                  An assistant wants to use your Twiggy account. Sign in first,
                  then choose whether to allow it.
                </p>
              </div>
              <form className="form" onSubmit={signIn}>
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
                <label>
                  Password
                  <input
                    className="field"
                    type="password"
                    name="password"
                    required
                    maxLength={128}
                    autoComplete="current-password"
                  />
                </label>
                {error && (
                  <div role="alert">
                    <Note tone="red">{error}</Note>
                  </div>
                )}
                <button className="btn big full" disabled={busy}>
                  {busy ? "Signing in…" : "Sign in"}
                </button>
              </form>
              <p className="soft">
                New to Twiggy?{" "}
                <a href="/order/#/account" target="_blank" rel="noopener">
                  Create an account
                </a>
                , add your address, then{" "}
                <button className="link" onClick={() => load(request)}>
                  continue here
                </button>
                .
              </p>
            </>
          ) : ask ? (
            <>
              <div className="col g8">
                <h1 className="d1">Connect {ask.client}?</h1>
                <p className="lead">
                  {ask.client} at {ask.redirect_host} wants to use your Twiggy
                  account.
                </p>
              </div>
              <div className="col g8">
                <p className="b">It will be able to:</p>
                <ul className="col g8" style={{ margin: 0, paddingLeft: 20 }}>
                  {can[ask.scope].map((line) => (
                    <li key={line}>{line}</li>
                  ))}
                </ul>
              </div>
              <Note>
                Your diet and allergy rules still apply to everything it does.
                Orders above ₹2,000 wait for your approval in Account, and you
                can disconnect it there at any time.
              </Note>
              {error && (
                <div role="alert">
                  <Note tone="red">{error}</Note>
                </div>
              )}
              <div className="row g16">
                <button
                  className="btn"
                  disabled={busy}
                  onClick={() => decide(true)}
                >
                  Allow
                </button>
                <button
                  className="btn line"
                  disabled={busy}
                  onClick={() => decide(false)}
                >
                  Cancel
                </button>
              </div>
            </>
          ) : (
            <div className="col g8">
              <h1 className="d1">Connect an assistant</h1>
              {error ? (
                <div role="alert">
                  <Note tone="red">{error}</Note>
                </div>
              ) : (
                <p className="lead">Checking the request…</p>
              )}
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
