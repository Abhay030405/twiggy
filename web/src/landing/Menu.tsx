import {
  motion,
  AnimatePresence,
  useReducedMotion,
  useScroll,
  useTransform,
} from "motion/react";
import { useEffect, useRef, useState } from "react";
import { Mark, Wordmark } from "../ui/Logo";
import { BagIcon, Pin, Sprig } from "../ui/icons";
import { api, type Dish } from "../lib/api";
import { distinct, photo, short, inr, base } from "../lib/dish";
import { useTwiggy } from "../order/store";
import { Stepper } from "../ui/parts";

const ease = [0.22, 0.8, 0.23, 1] as const;
export function Arrow({ back = false }: { back?: boolean }) {
  return (
    <svg
      width="22"
      height="22"
      aria-hidden="true"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
      style={{ rotate: back ? "180deg" : undefined }}
    >
      <path d="M3 12h17m-7-7 7 7-7 7" />
    </svg>
  );
}

export function Count({ value }: { value: string | number }) {
  return (
    <span className="roll">
      <AnimatePresence initial={false} mode="popLayout">
        <motion.span
          key={value}
          initial={{ y: "100%" }}
          animate={{ y: 0 }}
          exit={{ y: "-100%" }}
          transition={{ duration: 0.26, ease }}
        >
          {value}
        </motion.span>
      </AnimatePresence>
    </span>
  );
}

export function Header() {
  const { state, openBag, ready, down, boot } = useTwiggy();
  const [menu, toggle] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const items = state?.cart.lines.reduce((n, d) => n + d.quantity, 0) ?? 0;
  const account = state?.email ? "Account" : "Sign in";
  const links = (
    <>
      <a href="/order/">Browse</a>
      <a href="/order/#/genie">Ask Genie</a>
      <a href="/order/#/group">Group orders</a>
    </>
  );
  return (
    <header
      className="mast"
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          toggle(false);
          trigger.current?.focus();
        }
      }}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) toggle(false);
      }}
    >
      <div className="frame mastInner">
        <a className="lockup" href="/" aria-label="Twiggy Genie home">
          <Mark size={43} />
          <Wordmark width={151} />
        </a>
        <nav className="mastNav" aria-label="Main">
          {links}
        </nav>
        <div className="tools">
          <a className="login" href="/order/#/account">
            {account}
          </a>
          <button
            className="bagb pocket"
            disabled={!ready && !down}
            aria-label={
              down ? "Reconnect to your bag" : "Open bag, " + items + " items"
            }
            onClick={() => {
              toggle(false);
              if (down) boot();
              else openBag(true);
            }}
          >
            <BagIcon />
            Bag <Count value={items} />
          </button>
          <button
            className="menuTrigger"
            ref={trigger}
            aria-label={menu ? "Close menu" : "Open menu"}
            aria-expanded={menu}
            aria-controls="mobile-links"
            onClick={() => toggle(!menu)}
          >
            <svg
              width="24"
              height="24"
              viewBox="0 0 24 24"
              stroke="currentColor"
              strokeWidth="2"
            >
              <path d={menu ? "M5 5L19 19M19 5L5 19" : "M2 8H22M2 16H22"} />
            </svg>
          </button>
        </div>
      </div>
      <nav id="mobile-links" aria-label="Mobile" hidden={!menu}>
        {links}
        <a href="/order/#/prefs">Preferences</a>
        <a href="/order/#/account">{account}</a>
      </nav>
    </header>
  );
}

export function Choices({ footer = false }: { footer?: boolean }) {
  return (
    <div className="choices">
      <a href="/order/" className="action">
        {footer ? "Explore menus" : "Browse food"}
        <Arrow />
      </a>
      <a href="/order/#/genie" className="action outline">
        <Sprig />
        Ask Genie
      </a>
    </div>
  );
}

function useMenu(cuisine: string, query = "", sort = "rating") {
  const { state } = useTwiggy();
  const p = state?.profile;
  const profile = JSON.stringify([p?.city, p?.diet, p?.allergens]);
  const key = p ? JSON.stringify([profile, cuisine, query, sort]) : "";
  const [result, set] = useState<{
    profile: string;
    key: string;
    dishes: Dish[];
    failed?: boolean;
  }>();
  useEffect(() => {
    if (!key) return;
    let active = true;
    api<{ dishes: Dish[] }>("tools/search_restaurants", {
      query,
      cuisine,
      sort_by: sort,
      limit: 50,
    })
      .then(({ dishes }) => {
        if (active) set({ profile, key, dishes });
      })
      .catch(() => {
        if (active) set({ profile, key, dishes: [], failed: true });
      });
    return () => {
      active = false;
    };
  }, [profile, key, cuisine, query, sort]);
  return result?.profile === profile
    ? { ...result, pending: result.key !== key }
    : undefined;
}

export function Hero() {
  const { state, openSheet } = useTwiggy();
  const offer = useMenu("South Indian", "Masala Dosa")?.dishes.find(
    (d) => base(d) === "Masala Dosa",
  );
  const target = useRef<HTMLElement>(null);
  const { scrollYProgress } = useScroll({
    target,
    offset: ["start start", "end start"],
  });
  const turn = useTransform(scrollYProgress, [0, 1], [0, 12]);
  const depth = useTransform(scrollYProgress, [0, 1], [0, 65]);
  const reduced = useReducedMotion();
  return (
    <section className="cover" ref={target}>
      <div className="frame coverFrame">
        <div className="coverText">
          <a href="/order/#/prefs" className="locator">
            <Pin />
            {state?.profile.city || "Bengaluru"}
            <svg width="14" height="12" aria-hidden="true" viewBox="0 0 14 12">
              <path
                d="m2 4 5 5 5-5"
                stroke="currentColor"
                strokeWidth="1.8"
                fill="none"
              />
            </svg>
          </a>
          <h1>
            <span className="lineMask">
              <span>You pick.</span>
            </span>{" "}
            <span className="lineMask">
              <span>
                Or ask <em>Genie.</em>
              </span>
            </span>
            <svg className="swash" aria-hidden="true" viewBox="0 0 310 26">
              <motion.path
                d="M4 21Q125 -4 303 10 Q174 5 78 19"
                stroke="currentColor"
                fill="none"
                strokeWidth="4"
                strokeLinecap="round"
                initial={{ pathLength: 0 }}
                animate={{ pathLength: 1 }}
                transition={{
                  duration: reduced ? 0 : 0.56,
                  delay: reduced ? 0 : 0.48,
                  ease,
                }}
              />
            </svg>
          </h1>
          <p>
            Browse menus when you know what you want. Tell Genie what you’re
            craving when you don’t.
          </p>
          <Choices />
          <div className="fine">
            <BagIcon /> One bag, whichever way you order.
          </div>
        </div>
        <div className="setting" data-serving>
          <motion.div
            className="platter"
            style={reduced ? {} : { rotate: turn, y: depth }}
          >
            <svg
              aria-hidden="true"
              viewBox="0 0 1000 750"
              width="0"
              height="0"
              style={{ position: "absolute" }}
            >
              <defs>
                <clipPath id="plate-edge" clipPathUnits="objectBoundingBox">
                  <path
                    transform="scale(.001 .001333333)"
                    d="M419 43L430 22 469 30C618 -5 769 61 847 228L927 262 886 340C896 490 833 604 719 667L688 726 642 701C459 757 255 656 205 461C163 297 237 112 419 43Z"
                  />
                </clipPath>
              </defs>
            </svg>
            <div className="platterMask">
              <img
                fetchPriority="high"
                src="/photos/masaladosa.jpg"
                alt="Crisp golden masala dosa on a banana leaf with sambar and coconut chutney"
              />
            </div>
          </motion.div>
          <svg aria-hidden="true" className="rays" viewBox="0 0 80 78">
            <path
              d="M51 27Q48 10 46 5M33 41L8 24M27 60Q16 59 5 61"
              stroke="currentColor"
              strokeWidth="5"
              strokeLinecap="round"
              fill="none"
            />
          </svg>
          {offer ? (
            <motion.button
              className="ticket"
              onClick={() => openSheet(offer)}
              whileHover={{ rotate: 0, y: -4 }}
              initial={{ rotate: -4 }}
              animate={{ rotate: -4 }}
              aria-label={"View " + offer.name}
            >
              <span>
                <strong>{short(offer)}</strong>
                <span>
                  {inr(offer.price)} <i /> {offer.eta} min
                </span>
              </span>
              <span className="ticketArrow">
                <Arrow />
              </span>
            </motion.button>
          ) : (
            <span className="ticket plainTicket">Masala dosa</span>
          )}
        </div>
      </div>
    </section>
  );
}

const categories = [
  "All",
  "South Indian",
  "North Indian",
  "Street Food",
  "Biryani",
  "Chinese",
  "Desserts",
];
export function OrderButton({ dish }: { dish: Dish }) {
  const { quantity, step } = useTwiggy();
  return quantity(dish.id) ? (
    <Stepper dish={dish} named />
  ) : (
    <button
      className="serve"
      aria-label={"Add " + dish.name + " to bag"}
      onClick={(e) => step(dish, 1, e.currentTarget)}
    >
      +
    </button>
  );
}

function Serving({ dish: d }: { dish: Dish }) {
  const { openSheet } = useTwiggy();
  const src = photo(d);
  return (
    <motion.li
      layout="position"
      transition={{ duration: 0.44, ease }}
      className="serving"
      data-serving
    >
      <button className="dishLink" onClick={() => openSheet(d)}>
        <span className="crop">
          {src ? (
            <motion.img
              key={src}
              initial={{ clipPath: "inset(0 100% 0 0)" }}
              animate={{ clipPath: "inset(0 0% 0 0)" }}
              transition={{ duration: 0.48, ease }}
              src={src}
              alt=""
              loading="lazy"
            />
          ) : (
            <span className="noPhoto">{short(d)}</span>
          )}
        </span>
        <span className="byline">
          <span>{d.restaurant}</span>
          <span>★ {d.rating.toFixed(1)}</span>
        </span>
        <strong>{short(d)}</strong>
      </button>
      <div className="dishBottom">
        <span>
          {inr(d.price)} <i /> {d.eta} min
        </span>
        <OrderButton dish={d} />
      </div>
    </motion.li>
  );
}

export function Discovery() {
  const { down, boot } = useTwiggy();
  const [tab, select] = useState("All");
  const [sort, sortBy] = useState("rating");
  const [offset, page] = useState(0);
  const result = useMenu(tab === "All" ? "" : tab, "", sort);
  const dishes = distinct(result?.dishes || []);
  const shown = dishes.filter(photo);
  const options = shown.length >= 4 ? shown : dishes;
  const next = (step: number) =>
    page((offset + step + options.length) % options.length);
  return (
    <section
      className="frame discovery"
      aria-busy={!down && (!result || result.pending)}
      aria-label="Discover food"
    >
      <div className="sectionTitle">
        <h2>On the menu</h2>
        <a className="under" href="/order/">
          Browse all <Arrow />
        </a>
      </div>
      <div className="filterRow">
        <div className="filters" role="group" aria-label="Cuisine">
          {categories.map((c) => (
            <button
              aria-pressed={c === tab}
              key={c}
              onClick={(e) => {
                select(c);
                page(0);
                e.currentTarget.scrollIntoView({
                  block: "nearest",
                  inline: "nearest",
                });
              }}
            >
              {c}
              {c === tab && <motion.span layoutId="filterMarker" />}
            </button>
          ))}
        </div>
        <select
          aria-label="Sort dishes"
          value={sort}
          onChange={(e) => {
            sortBy(e.target.value);
            page(0);
          }}
        >
          <option value="rating">Top rated</option>
          <option value="price">Lowest price</option>
          <option value="eta">Fastest</option>
        </select>
      </div>
      {options.length ? (
        <>
          <motion.ul layout inert={result?.pending} className="shelf">
            {options
              .concat(options)
              .slice(offset, offset + Math.min(options.length, 4))
              .map((d) => (
                <Serving dish={d} key={d.id} />
              ))}
          </motion.ul>
          {options.length > 4 && (
            <div inert={result?.pending} className="paging">
              <button aria-label="Previous dish" onClick={() => next(-1)}>
                <Arrow back />
              </button>
              <button aria-label="Next dish" onClick={() => next(1)}>
                <Arrow />
              </button>
            </div>
          )}
        </>
      ) : (
        <p role="status" className="emptyShelf">
          {down ? (
            <button className="under" onClick={boot}>
              Reconnect to the kitchens <Arrow />
            </button>
          ) : result?.failed ? (
            "Couldn’t load the menu. Try another category."
          ) : result ? (
            "No matches here. Try a different cuisine or check your preferences."
          ) : (
            "Finding nearby dishes…"
          )}
        </p>
      )}
    </section>
  );
}

export function Footer() {
  return (
    <footer className="closing">
      <div className="frame">
        <div className="lastCall">
          <h2>What’s for dinner?</h2>
          <Choices footer />
        </div>
        <p className="places">
          {["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"].map(
            (c) => (
              <span key={c}>{c}</span>
            ),
          )}
        </p>
        <div className="credits">
          <a href="/" className="lockup">
            <Mark />
            <Wordmark />
          </a>
          <p>Simulated orders only. No payments or actual deliveries.</p>
          <a href="/photos/CREDITS.txt">Photo credits</a>
          <a href="/evals/">Ordering checks</a>
        </div>
      </div>
    </footer>
  );
}
