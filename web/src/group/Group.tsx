"use client";
import { useEffect, useState } from "react";
import { api, type GroupOrder, type Member, type Profile, type Quote } from "../lib/api";
import { allergens, inr, words } from "../lib/dish";
import { useNow, useTwiggy } from "../order/store";
import { Note } from "../ui/parts";

const colours = ["#BF3B1D", "#3F5D34", "#8A5A00", "#4A5F78", "#7A3B5E", "#22362A"];

function rule({ diet, allergens }: Profile) {
  const eats = {
    veg: "Vegetarian",
    jain: "Jain",
    eggetarian: "Eggetarian",
    nonveg: "Eats everything",
  }[diet];
  return [eats, ...allergens.map((a) => "no " + words(a))].join(", ");
}
function remaining(seconds: number) {
  const minutes = Math.max(0, Math.floor(seconds / 60));
  const h = Math.floor(minutes / 60);
  return (h ? `${h} h ` : "") + `${minutes % 60} min left`;
}

export function Group() {
  const { state } = useTwiggy();
  return (
    <main className="page enter col g32" style={{ width: "100%" }}>
      {state.group ? <Live group={state.group} /> : <Start />}
    </main>
  );
}

function Start() {
  const { state, go, run, commit, invite } = useTwiggy();
  const [name, setName] = useState("");
  const [code, setCode] = useState(invite);
  const [busy, setBusy] = useState(false);
  useEffect(() => setCode(invite), [invite]);
  const send = async (path: string, body: object) => {
    setBusy(true);
    await run(async () => commit({ group: await api<GroupOrder>(path, body) }));
    setBusy(false);
  };
  // People paste the whole link as often as the code.
  const clean = code.trim().replace(/^.*#join=/, "");
  const who = name.trim();
  return (
    <div className="two" style={{ alignItems: "center" }}>
      <section className="col g24">
        <h1 className="d1">Everyone picks. One person confirms.</h1>
        <p className="lead">
          Start a shared order and send the link. Up to 20 people can add their
          own dishes from one kitchen for the next two hours.
        </p>
        <div className="form" style={{ maxWidth: 440 }}>
          <label>
            Your name
            <input
              className="field"
              autoComplete="given-name"
              maxLength={40}
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          </label>
          <button
            className={"btn big" + (invite ? " line" : "")}
            disabled={busy || (!state.needs && !who)}
            onClick={() =>
              state.needs ? go("setup", "group") : send("groups", { name: who })
            }
          >
            {state.needs ? "Set up your account to host" : "Start a group order"}
          </button>
          {state.needs && (
            <p className="sm soft">
              The host needs an account and a delivery address. Friends can join
              without one.
            </p>
          )}
          <div className="row soft">
            <span
              className="grow"
              style={{ borderTop: "1px solid var(--line)" }}
            />
            or join one
            <span
              className="grow"
              style={{ borderTop: "1px solid var(--line)" }}
            />
          </div>
          <label>
            Invite code
            <input
              className="field"
              placeholder="Paste the code you were sent"
              maxLength={200}
              value={code}
              onChange={(e) => setCode(e.target.value)}
            />
          </label>
          <button
            className={"btn" + (invite ? "" : " line")}
            disabled={busy || !who || !clean}
            onClick={() => send("groups/join", { name: who, code: clean })}
          >
            Join group
          </button>
        </div>
      </section>
      <div className="ph" style={{ height: 560 }}>
        <img
          src="/photos/curries.jpg"
          alt="Curries and rice shared across a table"
        />
      </div>
    </div>
  );
}

function Live({ group }: { group: GroupOrder }) {
  const { state, run, commit, load, go, say, setPicking, kitchens } =
    useTwiggy();
  const now = useNow(15000);
  const [copied, setCopied] = useState(false);
  const [busy, setBusy] = useState(false);
  const [second, setSecond] = useState<Quote | null>(null);
  const { status, members, total, is_host } = group;
  const host = members.find((m) => m.host)?.name ?? "The host";
  const open = status === "open";
  const locked = status === "locked";
  const ordered = status === "ordered";
  const picked = members.filter((m) => m.lines.length).length;
  const waiting = members.filter((m) => !m.lines.length);
  const blocked = members.filter((m) => m.blocked.length);
  const count = members
    .flatMap((m) => m.lines)
    .reduce((n, d) => n + d.quantity, 0);

  const act = async (job: () => Promise<unknown>) => {
    setBusy(true);
    await run(job);
    setBusy(false);
  };
  const send = (path: string, body: object = {}) =>
    act(async () => {
      setSecond(null);
      commit({ group: await api<GroupOrder>(path, body) });
      await load();
    });
  /** Leaving answers with a receipt, not a group, so read the state again. */
  const leave = () =>
    act(async () => {
      await api("groups/leave", {});
      setPicking(false);
      await load();
    });
  const place = () =>
    act(async () => {
      const quote = second ?? (await preview());
      if (quote.total !== total) {
        say("The total changed. Check it again before you confirm.", true);
        setSecond(null);
        return load();
      }
      // The first press on a large order only asks the question.
      if (quote.requires_high_value_ack && !second) return setSecond(quote);
      setSecond(null);
      await api("groups/place", {
        confirmation_id: quote.confirmation_id,
        acknowledge_high_value: !!second,
      });
      await load();
    });
  async function preview() {
    const reply = await api<GroupOrder | Quote>("groups/preview", {});
    return "confirmation_id" in reply ? reply : (reply.quote as Quote);
  }
  function pick() {
    const venue =
      members.flatMap((m) => m.lines)[0]?.restaurant_id ??
      kitchens.find((k) => k.name === group.restaurant)?.id;
    setPicking(true);
    if (venue) go("kitchen", venue);
    else go("browse");
  }

  const lead = ordered
    ? `One order for the group. It’s ${words(group.order?.status ?? "placed").toLowerCase()}.`
    : locked
      ? is_host
        ? "No one can change their dishes now. Confirm when the total looks right."
        : `${host} is checking the total now.`
      : !is_host
        ? "Add your dishes. Your own diet and exclusions apply to what you pick."
        : members.length === 1
          ? "Send the link, then add your own dishes."
          : `${picked} of ${members.length} people have picked.${
              waiting.length === 1
                ? ` ${waiting[0].name} is still choosing.`
                : ""
            }`;
  return (
    <div className="col g32">
      <div className="col g16" role="status">
        <span
          className={ordered ? "stage ok" : locked ? "stage red" : "stage"}
        >
          {ordered
            ? "Order confirmed"
            : locked
              ? "Locked, not ordered yet"
              : "Open for picks, " + remaining(group.expires_at - now)}
        </span>
        <h1 className="d1">
          {ordered
            ? "Ordered for everyone"
            : locked && is_host
              ? "Check it for everyone"
              : `${host}’s group order`}
        </h1>
        <p className="lead">{lead}</p>
      </div>
      <div className="two">
        <section className="col g16">
          <div className="split" aria-hidden="true">
            {members.map((m, i) => (
              <i
                key={i}
                style={{
                  width: total ? `${(100 * m.subtotal) / total}%` : 0,
                  background: colours[i % colours.length],
                }}
              />
            ))}
          </div>
          <div>
            {members.map((m, i) => (
              <Person
                key={i}
                member={m}
                colour={colours[i % colours.length]}
                open={open}
                profile={state.profile}
                pick={pick}
              />
            ))}
          </div>
        </section>
        <aside className="rcpt col g16">
          <div className="row between base">
            <h2 className="d3">{group.restaurant ?? "No kitchen yet"}</h2>
            <span className="soft num">
              {count} {count === 1 ? "dish" : "dishes"}
            </span>
          </div>
          <div className="sum row between base" style={{ display: "flex" }}>
            <span className="t1">Group total</span>
            <strong className="d2 num">{inr(total)}</strong>
          </div>
          {!!count && (
            <p className="row between">
              <span className="soft">Arrives in about</span>
              <b className="b num">{group.eta} min</b>
            </p>
          )}
          {group.deliver_to && (
            <p className="row between top">
              <span className="soft">Deliver to</span>
              <b className="b" style={{ textAlign: "right" }}>
                {group.deliver_to}
              </b>
            </p>
          )}
          {open && (
            <div className="col g8">
              <p className="lab">Invite code</p>
              <p className="code">{group.join_code}</p>
              <button
                className="btn line full"
                onClick={() =>
                  navigator.clipboard
                    .writeText(
                      `${location.origin}/order/#join=${group.join_code}`,
                    )
                    .then(() => {
                      setCopied(true);
                      setTimeout(() => setCopied(false), 1800);
                    })
                    .catch(() =>
                      say("Couldn’t copy. Select the code instead.", true),
                    )
                }
              >
                {copied ? "Copied" : "Copy invite link"}
              </button>
            </div>
          )}
          {open && is_host && (
            <div className="col g8">
              <button
                className="btn big full"
                disabled={busy || !count}
                onClick={() => send("groups/lock", { locked: true })}
              >
                Lock and review
              </button>
              <p className="sm soft">
                Locking stops new picks so the total can’t change while you check
                it.
              </p>
            </div>
          )}
          {locked && is_host && !second && (
            <div className="col g8">
              {!!blocked.length && (
                <Note tone="red">
                  Something {blocked.map((m) => m.name).join(" and ")} picked no
                  longer fits their preferences. Unlock so they can change it.
                </Note>
              )}
              <button
                key="first"
                className="btn big full"
                disabled={busy || (!state.needs && !!blocked.length)}
                onClick={() => (state.needs ? go("setup", "group") : place())}
              >
                {state.needs
                  ? "Finish your details"
                  : `Place order for everyone · ${inr(total)}`}
              </button>
              <button
                className="btn line full"
                disabled={busy}
                onClick={() => send("groups/lock", { locked: false })}
              >
                Unlock to edit
              </button>
              <p className="sm soft">
                You’re confirming for the whole group. Orders over ₹2,000 ask you
                to confirm twice.
              </p>
            </div>
          )}
          {locked && is_host && second && (
            <div className="col g16" style={{ animation: "linein .4s" }}>
              <Note tone="red">
                <b className="b">This order is {inr(second.total)}.</b> Orders
                over ₹2,000 need a second yes. Is the amount right?
              </Note>
              <button
                key="second"
                className="btn big full"
                disabled={busy}
                onClick={place}
              >
                Yes, order for {inr(second.total)}
              </button>
              <button
                className="btn line full"
                disabled={busy}
                onClick={() => setSecond(null)}
              >
                No, not yet
              </button>
            </div>
          )}
          {!is_host && !ordered && (
            <Note>
              {host} is hosting. Only the host can place this order, and you’ll
              see it here when they do.
            </Note>
          )}
          {ordered && is_host && state.order && (
            <button className="btn line full" onClick={() => go("track")}>
              Follow the order
            </button>
          )}
          {(!locked || is_host) && (
            <button
              className="link"
              style={{ width: "max-content" }}
              disabled={busy}
              onClick={leave}
            >
              {ordered
                ? "Close this page"
                : is_host
                  ? "Close group order"
                  : "Leave group"}
            </button>
          )}
        </aside>
      </div>
    </div>
  );
}

function Person({
  member: m,
  colour,
  open,
  profile,
  pick,
}: {
  member: Member;
  colour: string;
  open: boolean;
  profile: Profile;
  pick: () => void;
}) {
  return (
    <div className="person">
      <span className="av" style={{ background: colour }} aria-hidden="true">
        {m.name[0].toUpperCase()}
      </span>
      <div className="col g4">
        <p className="t1">
          {m.name}
          {m.host && " · host"}
          {m.you && " (you)"}
        </p>
        {m.lines.map((d) => (
          <p key={d.id}>
            {d.quantity} × {d.name}{" "}
            <span className={d.allergens.length ? "al" : "al miss"}>
              {allergens(d)}
            </span>
          </p>
        ))}
        {!m.lines.length && open && (
          <p className="soft">Joined, still choosing</p>
        )}
        {m.you && <p className="sm soft">{rule(profile)}</p>}
        {m.you && open && (
          <button
            className="link"
            style={{ width: "max-content" }}
            onClick={pick}
          >
            Add or change my dishes
          </button>
        )}
      </div>
      <strong className="t1 num">{m.subtotal ? inr(m.subtotal) : ""}</strong>
    </div>
  );
}
