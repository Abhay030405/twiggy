"use client";
import { useState } from "react";
import { api } from "../lib/api";
import { useTwiggy } from "../order/store";
import { Note, YouTabs } from "../ui/parts";
import { SignIn } from "./SignIn";

export function Account() {
  const { state } = useTwiggy();
  if (!state.email)
    return (
      <main style={{ width: "100%" }}>
        <div className="authTabs">
          <YouTabs />
        </div>
        <SignIn />
      </main>
    );
  return (
    <main className="page enter col g32" style={{ width: "100%" }}>
      <YouTabs />
      {state.approval_pending && state.quote && (
        <Approval key={state.quote.confirmation_id} />
      )}
      <div className="two">
        <SignedIn email={state.email} />
        <Connect />
      </div>
    </main>
  );
}

function Approval() {
  const { state, say } = useTwiggy();
  const [busy, setBusy] = useState(false);
  const quote = state.quote;
  if (!quote) return null;
  const decide = async (accepted: boolean) => {
    setBusy(true);
    try {
      await api("assistant/decision", { confirmation_id: quote.confirmation_id, accepted });
      say(accepted ? "Approved. Ask your assistant to finish this order." : "Declined. Your bag is unchanged.");
    } catch (error) {
      say((error as Error).message, true);
    } finally {
      setBusy(false);
    }
  };
  return (
    <section className="rcpt col g16" aria-label="Assistant approval">
      <h2 className="d3">Approve this simulated order?</h2>
      {state.cart.lines.map((line) => (
        <p key={line.id}>{line.quantity} × {line.name} · {line.restaurant} · ₹{line.price * line.quantity}</p>
      ))}
      <p>Deliver to {state.cart.deliver_to} in about {state.cart.eta} minutes.</p>
      <p>Review by {new Date(quote.expires_at * 1000).toLocaleTimeString()}. Only approve if you requested this order.</p>
      <button className="btn" disabled={busy} onClick={() => decide(true)}>Approve ₹{quote.total}</button>
      <button className="btn line" disabled={busy} onClick={() => decide(false)}>Decline</button>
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
