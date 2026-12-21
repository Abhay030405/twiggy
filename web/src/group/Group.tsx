"use client";
import { useEffect, useState } from "react";

type Line = { id: string; name: string; price: number; quantity: number };
type Member = {
  name: string;
  you: boolean;
  host: boolean;
  lines: Line[];
  subtotal: number;
  blocked: string[];
};
export type GroupState = {
  id: string;
  join_code: string;
  city: string;
  restaurant: string | null;
  status: "open" | "locked" | "ordered";
  members: Member[];
  total: number;
  eta: number;
  is_host: boolean;
  expires_at: number;
  quote: null | {
    confirmation_id: string;
    total: number;
    requires_high_value_ack: boolean;
  };
  order: null | { order_id: string; status: string; total: number };
};
type Props = {
  group: GroupState | null;
  busy: boolean;
  act: (path: string, body?: object) => void;
};

export function Group({ group, busy, act }: Props) {
  const [name, setName] = useState(""),
    [code, setCode] = useState(""),
    [approved, approve] = useState(""),
    [copied, copy] = useState(false);
  // Invitations use the URL fragment, which browsers never send to the server.
  useEffect(() => {
    const invited = new URLSearchParams(location.hash.slice(1)).get("join");
    if (invited) setCode(invited);
  }, []);

  if (!group)
    return (
      <div className="item group">
        <h3>Order with friends</h3>
        <p>Everyone picks their own dishes from one restaurant.</p>
        <input
          aria-label="Your name"
          placeholder="Your name"
          maxLength={40}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <input
          aria-label="Group code"
          placeholder="Group code, if you have one"
          maxLength={64}
          value={code}
          onChange={(e) => setCode(e.target.value.trim())}
        />
        <button
          disabled={busy || !name.trim()}
          onClick={() =>
            code
              ? act("groups/join", { name: name.trim(), code })
              : act("groups", { name: name.trim() })
          }
        >
          {code ? "Join group" : "Start a group"}
        </button>
      </div>
    );

  const { quote } = group;
  const again =
    !!quote?.requires_high_value_ack && approved === quote.confirmation_id;
  return (
    <div className="item group">
      <div className="line">
        <h3>Group order</h3>
        <button disabled={busy} onClick={() => act("groups/leave", {})}>
          {group.is_host && group.status !== "ordered" ? "Close" : "Leave"}
        </button>
      </div>
      {group.status === "open" && (
        <p>
          <button
            onClick={async () => {
              const link = `${location.origin}/#join=${group.join_code}`;
              await navigator.clipboard?.writeText(link).then(
                () => copy(true),
                () => copy(false),
              );
            }}
          >
            {copied ? "Link copied" : "Copy invite link"}
          </button>
          <code> {group.join_code}</code>
        </p>
      )}
      {group.restaurant && <p>{group.restaurant}</p>}
      {group.members.map((m, i) => (
        <div key={i}>
          <div className="line">
            <b>
              {m.name}
              {m.host && " · host"}
              {m.you && " (you)"}
            </b>
            <span>₹{m.subtotal}</span>
          </div>
          {m.lines.map((d) => (
            <div className="line" key={d.id}>
              <small>
                {d.quantity} × {d.name}
                {m.blocked.includes(d.id) && " · conflicts with preferences"}
              </small>
              {m.you && group.status === "open" && (
                <span>
                  {[-1, 1].map((v) => (
                    <button
                      key={v}
                      aria-label={(v < 0 ? "Remove one " : "Add one ") + d.name}
                      disabled={busy || d.quantity + v > 20}
                      onClick={() =>
                        act("groups/items", {
                          dish_id: d.id,
                          quantity: d.quantity + v,
                        })
                      }
                    >
                      {v < 0 ? "−" : "+"}
                    </button>
                  ))}
                </span>
              )}
            </div>
          ))}
        </div>
      ))}
      <div className="line">
        <h3>Group total</h3>
        <h3>₹{group.total}</h3>
      </div>
      {group.order ? (
        <p>
          {group.order.status.replaceAll("_", " ")} · {group.order.order_id}
        </p>
      ) : !group.is_host ? (
        <p>
          {group.status === "open"
            ? "Use “+ Group” on any dish. The host places the order."
            : "The host is checking out."}
        </p>
      ) : group.status === "open" ? (
        <button
          className="primary"
          disabled={busy || !group.total}
          onClick={() => act("groups/lock", { locked: true })}
        >
          Lock and review
        </button>
      ) : (
        <>
          <button
            className="primary"
            disabled={busy}
            onClick={() => {
              if (!quote) act("groups/preview", {});
              else if (quote.requires_high_value_ack && !again)
                approve(quote.confirmation_id);
              else
                act("groups/place", {
                  confirmation_id: quote.confirmation_id,
                  acknowledge_high_value: again,
                });
            }}
          >
            {!quote
              ? "Get group quote"
              : (again ? "Confirm again" : "Place group order") +
                " · ₹" +
                quote.total}
          </button>
          <button
            disabled={busy}
            onClick={() => act("groups/lock", { locked: false })}
          >
            Unlock to edit
          </button>
        </>
      )}
    </div>
  );
}
