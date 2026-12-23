"use client";
import { useState } from "react";
import { api, type AssistantLimits } from "../lib/api";
import { useTwiggy } from "../order/store";
import { Note, YouTabs } from "../ui/parts";
import { Activity } from "./Activity";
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
      {state.assistant_paused_until && (
        <div role="alert">
          <Note tone="red">
            An assistant repeatedly tried blocked actions. Its writes are paused until{" "}
            {new Date(state.assistant_paused_until * 1000).toLocaleTimeString()}.
            Check your bag and preferences.
          </Note>
        </div>
      )}
      {state.approval_pending && state.quote && (
        <Approval key={state.quote.confirmation_id} />
      )}
      <div className="two">
        <div className="col g32">
          <SignedIn email={state.email} />
          <Limits values={state.profile.assistant_limits} key={JSON.stringify(state.profile.assistant_limits)} />
        </div>
        <div className="col g32">
          <Connect />
          <Activity />
        </div>
      </div>
    </main>
  );
}

function Limits({ values = { hourly: 6, daily: 10000, maximum: 5000 } }: { values?: AssistantLimits }) {
  const { say } = useTwiggy();
  const [busy, setBusy] = useState(false);
  return (
    <section className="col g16" style={{ maxWidth: 460 }}>
      <h2 className="d3">Assistant limits</h2>
      <p>Each token has its own allowance. Each kitchen counts as an order. The daily limit resets at midnight in India.</p>
      <form className="form" onSubmit={async (event) => {
        event.preventDefault();
        const fields = new FormData(event.currentTarget);
        setBusy(true);
        try {
          await api("assistant/limits", {
            hourly: Number(fields.get("hourly")),
            daily: Number(fields.get("daily")),
            maximum: Number(fields.get("maximum")),
          }, "PUT");
          say("Assistant limits saved.");
        } catch (error) {
          say((error as Error).message, true);
        } finally {
          setBusy(false);
        }
      }}>
        <label>Orders per hour
          <input className="field" type="number" name="hourly" min={1} max={100} required defaultValue={values.hourly} />
        </label>
        <label>Daily limit (₹)
          <input className="field" type="number" name="daily" min={1} max={1000000} required defaultValue={values.daily} />
        </label>
        <label>Maximum per bag (₹)
          <input className="field" type="number" name="maximum" min={1} max={1000000} required defaultValue={values.maximum} />
        </label>
        <button className="btn line" disabled={busy}>Save limits</button>
      </form>
    </section>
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
