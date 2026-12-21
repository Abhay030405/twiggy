import {
  AnimatePresence,
  motion,
  useInView,
  useReducedMotion,
  useScroll,
  useTransform,
  useMotionValueEvent,
} from "motion/react";
import { useRef, useState, useEffect } from "react";
import { api, type Reply } from "../lib/api";
import { photo, inr, short, allergens } from "../lib/dish";
import { turn } from "../lib/turn";
import { useVoice } from "../voice/useVoice";
import { useTwiggy } from "../order/store";
import { Mic, Up, People, BagIcon } from "../ui/icons";
import { Mark } from "../ui/Logo";
import { Arrow, OrderButton, Count } from "./Menu";

const examples = [
  {
    text: "Kuch meetha, ₹200 ke andar",
    reply:
      "Gulab jamun from Biryani Express 31 is ₹187. The menu lists dairy and gluten.",
    pic: "gulab",
    name: "Gulab jamun",
  },
  {
    text: "Something spicy and vegetarian",
    reply:
      "Try the ₹272 Mysore masala dosa from Sweet Corner 85. It’s a 4 out of 5 for spice.",
    pic: "dosa",
    name: "Mysore masala dosa",
  },
  {
    text: "A quick lunch with rice",
    reply:
      "How about egg fried rice? I’ll look for a nearby kitchen and check the delivery time.",
    pic: "friedrice",
    name: "Egg fried rice",
  },
];
export function GenieStory() {
  const { ready, openSheet, load, run } = useTwiggy();
  const [sample, pick] = useState(0),
    [draft, write] = useState(""),
    [busy, wait] = useState(false);
  const [answer, setAnswer] = useState<{ text: string; result: Reply } | null>(
    null,
  );
  const voice = useVoice(write);
  const target = useRef<HTMLElement>(null);
  const visible = useInView(target, { once: true, amount: 0.3 });
  const reduced = useReducedMotion();
  const item = examples[sample];
  const match = answer?.result.table?.pick?.dish;
  const selected = match
    ? photo(match)
    : answer
      ? null
      : "/photos/" + item.pic + ".jpg";
  const label = answer ? (match ? short(match) : "Genie") : item.name;
  async function submit() {
    const text = draft.trim();
    if (!ready || !text || busy) return;
    wait(true);
    await run(async () => {
      const result = await api<Reply>("chat", {
        text,
        turn_id: turn(),
        suggest: true,
        readonly: true,
        focus: match?.id ?? null,
      });
      setAnswer({ text, result });
      write("");
      await load();
    });
    wait(false);
  }
  return (
    <section className="tasting" ref={target}>
      <div className="frame tastingGrid">
        <div>
          <div className="kicker">Meet Genie</div>
          <h2>Say it your way.</h2>
          <p className="intro">
            Type or talk in English or Hinglish. Start with a craving, a budget
            or the time you have.
          </p>
          <div className="conversation" aria-live="polite">
            <p className="exampleLabel">
              {answer
                ? "Your conversation"
                : "Example conversation · Bengaluru"}
            </p>
            <motion.div
              key={answer?.text ?? sample}
              initial="waiting"
              animate={visible || reduced ? "shown" : "waiting"}
              variants={{
                waiting: {},
                shown: { transition: { staggerChildren: reduced ? 0 : 0.48 } },
              }}
            >
              <motion.p
                variants={{
                  waiting: { opacity: 0, x: 18 },
                  shown: { opacity: 1, x: 0 },
                }}
                className="question"
              >
                {answer?.text ?? item.text}
              </motion.p>
              <motion.div
                variants={{
                  waiting: { opacity: 0, clipPath: "inset(0 0 100% 0)" },
                  shown: { opacity: 1, clipPath: "inset(0 0 0% 0)" },
                }}
                className="response"
              >
                <Mark size={32} />
                <p>{answer?.result.message ?? item.reply}</p>
              </motion.div>
            </motion.div>
          </div>
          <form
            className="prompt"
            onSubmit={(e) => {
              e.preventDefault();
              submit();
            }}
          >
            {voice.listening ? (
              <span className="voiceOn">
                <span className="wave">
                  {Array.from({ length: 8 }, (_, i) => (
                    <i key={i} />
                  ))}
                </span>
                {voice.heard || "Listening…"}
              </span>
            ) : (
              <input
                maxLength={500}
                placeholder="Tell Genie what you’re craving"
                aria-label="Message Genie"
                value={draft}
                onChange={(e) => write(e.target.value)}
              />
            )}
            <button
              type="button"
              aria-label={voice.listening ? "Stop listening" : "Speak to Genie"}
              onClick={voice.listening ? voice.stop : voice.start}
            >
              {voice.listening ? "Stop" : <Mic />}
            </button>
            <button
              className="submit"
              disabled={!ready || busy || !draft.trim() || voice.listening}
              aria-label="Send request"
            >
              {busy ? "…" : <Up />}
            </button>
          </form>
          <a href="/order/#/genie" className="under">
            Open Genie <Arrow />
          </a>
        </div>
        <div className="plating" data-serving>
          <div className="vignette">
            <AnimatePresence initial={false}>
              {selected ? (
                <motion.img
                  key={selected}
                  alt={label}
                  src={selected}
                  loading="lazy"
                  initial={{ clipPath: "inset(100% 0 0 0)" }}
                  animate={{ clipPath: "inset(0% 0 0 0)" }}
                  exit={{ opacity: 0 }}
                  transition={{ duration: reduced ? 0 : 0.55 }}
                />
              ) : (
                <motion.div key="no-image" className="blankPlate">
                  <Mark size={100} />
                  {label}
                </motion.div>
              )}
            </AnimatePresence>
          </div>
          <div className="caption">
            {match ? (
              <>
                <button onClick={() => openSheet(match)}>
                  {label} · {inr(match.price)}
                </button>
                <OrderButton dish={match} />
              </>
            ) : (
              <>
                <span>{answer ? "Try another craving" : label}</span>
                <button
                  aria-label="Next conversation example"
                  onClick={() => {
                    pick((sample + 1) % examples.length);
                    setAnswer(null);
                  }}
                >
                  <Arrow />
                </button>
              </>
            )}
          </div>
          {match && <p>{allergens(match)}</p>}
        </div>
      </div>
    </section>
  );
}

export function Sharing() {
  const { state } = useTwiggy();
  const profile = state?.profile;
  const filters = [
    profile?.diet === "nonveg" ? "All diets" : (profile?.diet ?? "All diets"),
    "Budget " + inr(profile?.budget ?? 800),
    profile?.allergens.length
      ? "Exclude " + profile.allergens.join(", ")
      : "Ingredient exclusions",
  ];
  const target = useRef<HTMLElement>(null);
  const reduced = useReducedMotion();
  const { scrollYProgress } = useScroll({
    target,
    offset: ["start end", "end start"],
  });
  const y = useTransform(scrollYProgress, [0, 1], ["-8%", "8%"]);
  return (
    <>
      <section className="frame tastes">
        <div>
          <div className="kicker">Your preferences</div>
          <h2>Just how you like it.</h2>
        </div>
        <div>
          <p className="intro">
            Set your diet, budget and ingredients to avoid. Missing allergen
            information? Check with the kitchen before deciding.
          </p>
          <div className="settings">
            {filters.map((f, i) => (
              <a key={i} href="/order/#/prefs">
                {f.replaceAll("_", " ")} <span>↗</span>
              </a>
            ))}
          </div>
        </div>
      </section>
      <section className="tableFor" ref={target}>
        <div className="spreadPhoto">
          <motion.img
            src="/photos/curries.jpg"
            alt="Shared spread of curries and rice"
            loading="lazy"
            style={reduced ? {} : { y }}
          />
        </div>
        <div className="inviteText">
          <div className="kicker">
            <People />
            Group orders
          </div>
          <h2>
            One kitchen.
            <br />
            Every craving.
          </h2>
          <p className="intro">
            Share a link with the table. Everyone picks their own dishes, with
            their own preferences. The host checks the total and confirms for
            the group.
          </p>
          <a className="action" href="/order/#/group">
            Start a group order <Arrow />
          </a>
        </div>
      </section>
    </>
  );
}

const steps = [
  {
    heading: "One bag, both ways.",
    body: "Add a dish while browsing, then ask Genie for a side. Switch back and your bag is right where you left it.",
    status: "In the bag",
  },
  {
    heading: "A final look.",
    body: "Check quantities, the total and the delivery estimate. You always confirm before ordering. Over ₹2,000, we ask twice.",
    status: "Review order",
  },
  {
    heading: "Follow your order.",
    body: "Watch your simulated order move from accepted to preparing to delivered. You can cancel until preparation begins.",
    status: "Order progress",
  },
];

export function Journey() {
  const { state, openBag, ready } = useTwiggy();
  const area = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({
    target: area,
    offset: ["start start", "end end"],
  });
  const reduced = useReducedMotion();
  const [stage, set] = useState(0);
  const [manual, choose] = useState<number | null>(null);
  useMotionValueEvent(scrollYProgress, "change", (v) => {
    if (reduced || matchMedia("(max-width:820px), (max-height:680px)").matches)
      return;
    const n = Math.min(2, Math.max(0, Math.floor(v * 3)));
    if (n !== stage) {
      set(n);
      choose(null);
    }
  });
  const current = manual ?? (reduced ? 0 : stage);
  const [number, quantity] = useState(1);
  const [tick, advance] = useState(0);
  useEffect(() => {
    if (current !== 2 || reduced) {
      advance(0);
      return;
    }
    const timers = [1, 2, 3].map((n) => setTimeout(() => advance(n), n * 850));
    return () => timers.forEach(clearTimeout);
  }, [current, reduced]);
  const cart = state?.cart;
  return (
    <section className="journey" ref={area} aria-label="From bag to delivery">
      <div className="pinScene">
        <div className="frame sceneGrid">
          <div className="storyIndex">
            <div className="kicker">From bag to doorstep</div>
            {steps.map((s, i) => (
              <div className="chapter" key={i}>
                <h2>
                  <button
                    aria-expanded={i === current}
                    aria-controls={"step" + i}
                    onClick={() => choose(i)}
                  >
                    <span>0{i + 1}</span>
                    {s.heading}
                  </button>
                </h2>
                <motion.div
                  id={"step" + i}
                  initial={false}
                  animate={{ height: i === current ? "auto" : 0 }}
                  aria-hidden={i !== current}
                >
                  <p>{s.body}</p>
                </motion.div>
              </div>
            ))}
            {ready ? (
              <button className="under" onClick={() => openBag(true)}>
                <BagIcon /> Open your bag {cart?.total ? inr(cart.total) : ""}
              </button>
            ) : (
              <a href="/order/" className="under">
                Start an order <Arrow />
              </a>
            )}
          </div>
          <div className="receiptWrap">
            <div className="receipt">
              <div className="exampleLabel">
                Interactive example · {steps[current].status}
              </div>
              <AnimatePresence mode="wait" initial={false}>
                <motion.div
                  key={current}
                  initial={{ x: 30, opacity: 0 }}
                  animate={{ x: 0, opacity: 1 }}
                  exit={{ x: -30, opacity: 0 }}
                  transition={{ duration: reduced ? 0 : 0.24 }}
                >
                  {current === 2 ? (
                    <ol className="road">
                      {[
                        "Accepted",
                        "Preparing",
                        "Out for delivery",
                        "Delivered",
                      ].map((s, i) => (
                        <li
                          className={i <= (reduced ? 3 : tick) ? "done" : ""}
                          key={s}
                        >
                          {s}
                        </li>
                      ))}
                    </ol>
                  ) : (
                    <>
                      <div className="exampleFood">
                        <img loading="lazy" src="/photos/dosa.jpg" alt="" />
                        <div>
                          <h3>Mysore masala dosa</h3>
                          <p>Sweet Corner 85 · Bengaluru</p>
                        </div>
                      </div>
                      <div className="lineItem">
                        <span className="qty">
                          <button
                            onClick={() => quantity(number - 1)}
                            disabled={number === 1}
                            aria-label="Remove an example portion"
                          >
                            −
                          </button>
                          <Count value={number} />
                          <button
                            disabled={number >= 20}
                            onClick={() => quantity(number + 1)}
                            aria-label="Add an example portion"
                          >
                            +
                          </button>
                        </span>
                        <span>₹272 each</span>
                      </div>
                      <div className="lineItem">
                        <span>Estimated arrival</span>
                        <span>19 min</span>
                      </div>
                      <div className="lineItem totalLine">
                        Total <Count value={inr(272 * number)} />
                      </div>
                      <p className="receiptNote">
                        {current === 0
                          ? "Try changing the quantity. Your own bag stays the same."
                          : number * 272 > 2000
                            ? "This amount requires a second confirmation."
                            : "Nothing is ordered until you confirm."}
                      </p>
                    </>
                  )}
                </motion.div>
              </AnimatePresence>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
