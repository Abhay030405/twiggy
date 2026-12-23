"use client";
import { useEffect, useState } from "react";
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

type Connection = { id: string; name: string; scope: string; expires: number; last_used: number | null };

function Connect() {
  const { say, state } = useTwiggy();
  const [name, setName] = useState("My assistant");
  const [scope, setScope] = useState("read");
  const [connections, list] = useState<Connection[]>([]);
  const [revision, refresh] = useState(0);
  const [busy, setBusy] = useState(false);
  const [failed, fail] = useState(false);
  const limits = state.profile.assistant_limits ?? { hourly: 6, daily: 10000, maximum: 5000 };
  useEffect(() => {
    let active = true;
    api<{ assistants: Connection[] }>("assistant/tokens").then(res => {
      if (active) { list(res.assistants); fail(false); }
    }).catch(() => { if (active) fail(true); });
    return () => { active = false; };
  }, [revision, state]);
  async function revoke(id: string) {
    setBusy(true);
    try {
      await api("assistant/tokens/" + id, {}, "DELETE");
      setToken("");
      setCopied(false);
      refresh(n => n + 1);
      say("Assistant access revoked.");
    } catch (e) { say((e as Error).message, true); }
    finally { setBusy(false); }
  }
  const [token, setToken] = useState("");
  const [copied, setCopied] = useState(false);
  return (
    <aside className="rcpt col g16">
      <h2 className="d3">Use Twiggy from another assistant</h2>
      <p>
        Choose the access you want to share. A token expires after seven days.
      </p>
      {!token ? (
        <form className="form" onSubmit={async event => {
          event.preventDefault();
          setBusy(true);
          try {
            const result = await api<{ token: string }>("token", { name: name.trim(), scope });
            setToken(result.token);
            refresh(n => n + 1);
          } catch (e) { say((e as Error).message, true); }
          finally { setBusy(false); }
        }}>
          <label>Assistant name
            <input className="field" required maxLength={40} value={name} onChange={e => setName(e.target.value)} />
          </label>
          <label>Access
            <select className="field" value={scope} onChange={e => setScope(e.target.value)}>
              <option value="read">Read only</option>
              <option value="cart">Read and edit bag</option>
              <option value="order">Edit bag, order and cancel</option>
            </select>
          </label>
          <button className="btn line full" disabled={!name.trim() || busy}>Create token</button>
        </form>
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
            Anyone with this token has the selected access. Keep it private.
          </Note>
          <button className="btn line" onClick={() => { setToken(""); setCopied(false); }}>Hide token</button>
        </div>
      )}
      <h3 className="d3">Connected assistants</h3>
      <p className="sm soft">Each token allows up to {limits.hourly} orders per hour, ₹{limits.maximum} per bag and ₹{limits.daily} per day.</p>
      {failed ? <Note tone="red">Couldn’t retrieve assistants.</Note> : !connections.length && <p>No connected assistants.</p>}
      {connections.map(c => (
        <div className="col g8" key={c.id}>
          <strong style={{ overflowWrap: "anywhere" }}>{c.name} · {c.scope}</strong>
          <span className="sm soft">Last used {c.last_used ? new Date(c.last_used * 1000).toLocaleString() : "never"} · expires {new Date(c.expires * 1000).toLocaleDateString()}</span>
          <button className="btn line" disabled={busy} onClick={() => revoke(c.id)}>Revoke {c.name}</button>
        </div>
      ))}
    </aside>
  );
}
