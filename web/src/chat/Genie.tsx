"use client";
import { useEffect, useRef } from "react";
import type { Dish, Match, Option } from "../lib/api";
import { inr, photo, short, size } from "../lib/dish";
import { untouched } from "../order/Browse";
import { calm, useTwiggy } from "../order/store";
import { Mic, Up } from "../ui/icons";
import { Allergens, Stepper } from "../ui/parts";
import { Conversation, ChatBag, SpeechControls } from "./Conversation";
import { MealPlan } from "./MealPlan";
import type { Chat } from "./useChat";

const moods = [
  [
    "Kuch teekha",
    "Spicy, veg, under ₹300",
    "pavbhaji",
    "Kuch teekha, veg, under ₹300",
  ],
  ["Something rich", "A gravy worth the naan", "paneer", "Something rich, veg"],
  ["Halka jain", "Light and Jain-friendly", "vada", "Something light, jain"],
  [
    "Kuch meetha",
    "Dessert, under ₹200",
    "gulab",
    "Kuch meetha, veg, 200 ke andar",
  ],
];
const tone = { ok: "ok", miss: "miss", blocked: "miss", unknown: "ask" };

function Asks({ rows }: { rows: Pick<Match, "label" | "note" | "state">[] }) {
  return (
    <ul className="asks" aria-label="How it matches what you asked for">
      {rows.map((a) => (
        <li key={a.label} className={tone[a.state]}>
          <i aria-hidden="true" />
          <b>{a.label}</b>
          <span>{a.note}</span>
        </li>
      ))}
    </ul>
  );
}

/** Dishes sit on a plate. Without a photo, the plate carries the name. */
function Plate({ dish, big }: { dish: Dish; big?: boolean }) {
  const src = photo(dish);
  if (src) return <img src={src} alt="" />;
  return <span aria-hidden="true">{big ? short(dish) : dish.name[0]}</span>;
}
const plate = (d: Dish) => "dishr" + (photo(d) ? "" : " noph");

export function Genie({ chat }: { chat: Chat }) {
  const { filters, state, openBag } = useTwiggy();
  const { messages, thinking, table, shown, voice, draft, setDraft, say } =
    chat;
  const { listening } = voice;
  const input = useRef<HTMLInputElement>(null);
  const log = useRef<HTMLElement>(null);
  const seen = useRef(messages.length);
  const fresh = !messages.length;

  // Newest message in view. On a phone, a new dish is at the top.
  useEffect(() => {
    if (messages.length === seen.current && !thinking) return;
    const answer = messages.at(-1)?.answer;
    seen.current = messages.length;
    if (log.current) log.current.scrollTop = log.current.scrollHeight;
    if (innerWidth < 1100)
      window.scrollTo({
        top:
          answer?.table || answer?.quote || answer?.plan
            ? 0
            : document.documentElement.scrollHeight,
        behavior: calm() ? "auto" : "smooth",
      });
  }, [messages, thinking]);
  // After speaking, the words are ready to edit.
  const spoke = useRef(false);
  useEffect(() => {
    if (spoke.current && !listening) input.current?.focus();
    spoke.current = listening;
  }, [listening]);

  const { query, cuisine, on } = filters;
  const from = [
    query.trim(),
    cuisine,
    on.price && "under ₹300",
    on.time && "30 minutes or less",
    on.rated && "rated 4.7 and up",
    on.veg && "vegetarian",
  ].filter(Boolean);
  const carried = [
    "Something",
    on.veg && "veg",
    cuisine,
    query.trim(),
    on.price && "under ₹300",
    on.time && "within 30 minutes",
  ].filter(Boolean);

  const quiet = !thinking && !listening;
  const near = table
    ? [...table.others, table.pick].filter(
        (o): o is Option => !!o && o.dish.id !== shown?.dish.id,
      )
    : [];
  const count = state.cart.lines.reduce((n, d) => n + d.quantity, 0);
  const hints = shown
    ? ["Make it two", "Cheaper anywhere else?", "My usual"]
    : ["Kuch meetha", "Something light, jain", "My usual"];
  return (
    <main
      className={
        "genie enter-g" +
        (fresh ? " first" : "") +
        (listening ? " hearing" : "")
      }
    >
      <section
        className="gchat"
        ref={log}
        role="log"
        aria-label="Conversation with Genie"
      >
        {fresh && (
          <div className="col g16">
            <h1 className="d1">What are you hungry for?</h1>
            <p className="lead">
              Say it however it comes out. A craving, a budget, who’s eating,
              what to leave out. Hinglish chalega.
            </p>
            <div className="planAsk">
              <button
                className="link"
                onClick={() => {
                  setDraft(
                    "Dinner for 5 under ₹1500, 2 veg, 1 jain, no peanuts",
                  );
                  input.current?.focus();
                }}
              >
                Feeding a group? Plan one meal for everyone
              </button>
            </div>
            {!untouched(filters) && (
              <div className="carry">
                <span>Still with you from Browse: {from.join(", ")}</span>
                <button className="link" onClick={() => say(carried.join(" "))}>
                  Ask about this
                </button>
              </div>
            )}
          </div>
        )}
        <Conversation chat={chat} />
      </section>

      <section className="gtable" aria-label="Genie’s table">
        {fresh && !listening && (
          <div className="spread">
            {moods.map(([name, sub, image, text]) => (
              <button key={name} className="mood" onClick={() => say(text)}>
                <span className="dishr">
                  <img src={`/photos/${image}.jpg`} alt="" />
                </span>
                <span className="d3">{name}</span>
                <span className="sm soft">{sub}</span>
              </button>
            ))}
          </div>
        )}
        {listening && (
          <div className="hear" role="status">
            <span className="wave" aria-hidden="true">
              {Array.from({ length: 11 }, (_, i) => (
                <i key={i} />
              ))}
            </span>
            <p className="d1">{voice.heard || "Go ahead…"}</p>
            <p className="soft">
              Listening. You can edit the words before you send them.
            </p>
          </div>
        )}
        {thinking && !listening && (
          <div className="pick">
            <div className="dishr empty" aria-hidden="true">
              <i />
            </div>
            <div className="col g16">
              <h2 className="d2">
                {chat.calls.at(-1)?.tool.replaceAll("_", " ") ??
                  "Checking your request"}
              </h2>
            </div>
          </div>
        )}
        {quiet && chat.latest?.plan && <MealPlan chat={chat} />}
        {!fresh && quiet && !table && !chat.latest?.plan && (
          <ChatBag chat={chat} />
        )}
        {quiet && shown && <Pick key={shown.dish.id} option={shown} />}
        {quiet && table && !shown && (
          <div className="pick">
            <div className="dishr empty still" aria-hidden="true">
              <i />
            </div>
            <div className="col g16">
              <h2 className="d1">{table.title}</h2>
              <p className="lead">{table.why}</p>
              <Asks
                rows={table.asks.map((label) =>
                  label.startsWith("No ")
                    ? { label, state: "ok", note: "Kept on" }
                    : { label, state: "miss", note: "None that fit" },
                )}
              />
            </div>
          </div>
        )}
        {quiet && near.length > 0 && (
          <div className="near">
            <p className="b">
              {table?.pick ? "Also worth a look" : "What’s close"}
            </p>
            <ul>
              {near.slice(0, 2).map((o) => (
                <li key={o.dish.id}>
                  <button onClick={() => chat.setFocus(o.dish.id)}>
                    <span className={plate(o.dish)}>
                      <Plate dish={o.dish} />
                    </span>
                    <span className="col">
                      <b className="b">{short(o.dish)}</b>
                      <span className="sm num">
                        {inr(o.dish.price)}, {o.dish.eta} min
                      </span>
                      <span className="sm why2">{o.why}</span>
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            {table?.left_out && <p className="sm soft">{table.left_out}</p>}
          </div>
        )}
      </section>

      <div className="composer">
        {!!count && !fresh && !!table && (
          <div className="gbag">
            <span className="num">
              {count} in your bag, {inr(state.cart.total)}. Not ordered yet.
            </span>
            <button className="link" onClick={() => openBag(true)}>
              Open bag
            </button>
            <button className="link" onClick={() => say("Review my bag")}>
              Review
            </button>
          </div>
        )}
        {!fresh && quiet && !chat.latest?.quote &&
          !chat.latest?.plan &&
          !chat.latest?.order && (
          <div className="hints">
            {hints.map((h) => (
              <button key={h} className="link sm" onClick={() => say(h)}>
                {h}
              </button>
            ))}
          </div>
        )}
        {quiet && <SpeechControls chat={chat} />}
        {listening ? (
          <div className="row">
            <button className="btn big grow" onClick={voice.stop}>
              Stop listening
            </button>
            <button className="link" onClick={voice.cancel}>
              Cancel
            </button>
          </div>
        ) : (
          <form
            className="cbox"
            onSubmit={(e) => {
              e.preventDefault();
              say(draft);
            }}
          >
            <input
              ref={input}
              aria-label="Message Genie"
              placeholder={
                fresh ? "Kuch teekha, veg, 300 se kam…" : "Ask for a change"
              }
              maxLength={500}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
            />
            <button
              type="button"
              className="ic"
              aria-label="Speak your request"
              onClick={() => {
                chat.speech.stop();
                voice.start();
              }}
            >
              <Mic />
            </button>
            <button disabled={thinking} className="ic go" aria-label="Send">
              <Up />
            </button>
          </form>
        )}
      </div>
    </main>
  );
}

function Pick({ option }: { option: Option }) {
  const { openSheet, quantity, step } = useTwiggy();
  const { dish, match } = option;
  const count = quantity(dish.id);
  const unlisted =
    !dish.allergens.length && match.some((m) => m.state === "unknown");
  return (
    <div className="pick">
      <button
        className={plate(dish)}
        aria-label={"See details for " + dish.name}
        onClick={() => openSheet(dish)}
      >
        <Plate dish={dish} big />
      </button>
      <div className="col g16">
        <span className={count ? "stage ink" : "stage"}>
          {count ? "In your bag, not ordered yet" : "Suggestion"}
        </span>
        <div className="col g4">
          <h2 className="d1">{short(dish)}</h2>
          <p className="soft">
            {size(dish) ? `${size(dish)}, from ` : "From "}
            {dish.restaurant}
          </p>
        </div>
        <p className="gfacts num">
          <strong>{inr(dish.price)}</strong>
          <span>{dish.eta} min</span>
          <span>★ {dish.rating.toFixed(1)}</span>
        </p>
        {!!match.length && <Asks rows={match} />}
        {!unlisted && <Allergens dish={dish} />}
        <div className="row wrap g16">
          {count ? (
            <Stepper dish={dish} />
          ) : (
            <button
              className="btn big"
              onClick={(e) => step(dish, 1, e.currentTarget)}
            >
              Add to bag
            </button>
          )}
          <button className="link" onClick={() => openSheet(dish)}>
            Dish details
          </button>
        </div>
      </div>
    </div>
  );
}
