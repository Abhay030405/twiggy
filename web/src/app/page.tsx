import type { CSSProperties } from "react";
import { Check, Info } from "../ui/icons";
import { InviteRedirect } from "../ui/InviteRedirect";
import { Mark, Wordmark } from "../ui/Logo";

const plain = { textDecoration: "none" };
const panel = { padding: "clamp(40px,6vw,88px) clamp(16px,5vw,76px)" };
const wide = { maxWidth: 1160, margin: "auto" };
const tint = (c: string) => ({ "--c": c }) as CSSProperties;
const bubble = { background: "#F4F6EC", color: "var(--ink)" };

export default function Landing() {
  return (
    <div className="tw">
      <InviteRedirect />
      <header className="head land-head">
        <div className="head-in">
          <a className="brand" href="/" aria-label="Twiggy Genie home">
            <Mark />
            <Wordmark />
          </a>
          <nav className="row hide-s" aria-label="Main">
            <a className="navb" style={plain} href="/order/">
              Browse
            </a>
            <a className="navb" style={plain} href="/order/#/genie">
              Genie
            </a>
            <a className="navb" style={plain} href="/order/#/group">
              Group orders
            </a>
          </nav>
          <div className="row head-r">
            <a className="navb hide-s" style={plain} href="/order/#/account">
              Sign in
            </a>
            <a className="btn" href="/order/">
              Start an order
            </a>
          </div>
        </div>
      </header>

      <main className="land">
        <section className="hero">
          <div className="col g24" style={{ position: "relative", zIndex: 1 }}>
            <h1 className="d1" style={{ fontSize: "clamp(44px,6.3vw,88px)" }}>
              Know what you want? Or only sort of?
            </h1>
            <p className="lead" style={{ maxWidth: 480 }}>
              Browse nearby menus yourself, or tell Genie what you’re in the mood
              for. It all goes in the same bag.
            </p>
            <div className="row wrap">
              <a className="btn big" href="/order/">
                Browse food
              </a>
              <a className="btn big line" href="/order/#/genie">
                Ask Genie
              </a>
            </div>
            <p className="sm soft">
              A simulated ordering experience in six Indian cities.
            </p>
          </div>
          <div className="plate">
            <div className="disc">
              <img
                src="/photos/dosa.jpg"
                alt="A crisp rolled dosa with chutneys and sambar on a teal plate"
              />
            </div>
          </div>
        </section>

        <section className="band" style={{ background: "var(--sage)" }}>
          <div className="col g48" style={wide}>
            <p className="phrase">
              “Something <mark>spicy</mark> and{" "}
              <mark style={tint("#3F5D34")}>vegetarian</mark>,{" "}
              <mark style={tint("#8A5A00")}>under ₹300</mark>, with{" "}
              <mark style={tint("#22362A")}>no peanuts</mark>. Can it get here in{" "}
              <mark style={tint("#BF3B1D")}>30 minutes</mark>?”
            </p>
            <div className="rec">
              <div className="ph" style={{ minHeight: 380 }}>
                <img src="/photos/dosa.jpg" alt="Mysore masala dosa" />
              </div>
              <div
                className="rec-b"
                style={{
                  padding: "clamp(20px,3vw,40px)",
                  justifyContent: "center",
                }}
              >
                <span className="stage">Suggestion</span>
                <div className="col g4">
                  <h2 className="d2">Mysore Masala Dosa</h2>
                  <p className="soft">Sweet Corner 85, Bengaluru</p>
                </div>
                <ul className="why" style={{ fontSize: 18 }}>
                  {[
                    "Spicy, 4 out of 5 for heat",
                    "Vegetarian",
                    "₹272",
                    "About 19 minutes away",
                  ].map((reason) => (
                    <li key={reason}>
                      <Check />
                      <span>{reason}</span>
                    </li>
                  ))}
                </ul>
                <div className="note warn">
                  <Info />
                  <span>
                    <b className="b">No allergens listed.</b> The kitchen hasn’t
                    told us, so Genie says so instead of promising it’s
                    peanut-free.
                  </span>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="half" style={{ alignItems: "stretch" }}>
          <div className="col g24" style={panel}>
            <h2 className="d2">Browse, when you’d like to look around</h2>
            <p className="lead">
              Search a craving or a kitchen. Narrow by cuisine, price, rating or
              time. Every dish shows its price, delivery estimate and listed
              allergens before you open it.
            </p>
            <a className="link" style={{ width: "max-content" }} href="/order/">
              See what’s near you
            </a>
            <div
              className="ph"
              style={{ aspectRatio: "3/2", marginTop: "auto" }}
            >
              <img
                src="/photos/thali.jpg"
                alt="A steel thali with paratha and curries"
              />
            </div>
          </div>
          <div
            className="col g24"
            style={{ ...panel, background: "var(--herb-d)", color: "#F4F6EC" }}
          >
            <h2 className="d2">Genie, when you’d rather just say it</h2>
            <p className="lead" style={{ color: "#CBD6C4" }}>
              Type or talk, in English or Hinglish. Genie tells you why a dish
              fits. When nothing does, it says what got in the way.
            </p>
            <div className="col g16" style={{ paddingTop: 20 }}>
              <p className="me" style={bubble}>
                Kuch meetha, 200 ke andar
              </p>
              <p className="gsay">
                Warm gulab jamun, then. ₹187 from Biryani Express 31, about 45
                minutes. It contains dairy and gluten.
              </p>
              <div className="ph" style={{ height: 200 }}>
                <img
                  src="/photos/gulab.jpg"
                  alt="Gulab jamun lifted from the pan"
                />
              </div>
              <p className="me" style={bubble}>
                make it two
              </p>
              <p className="gsay">
                Two in your bag, ₹374. Nothing’s ordered until you confirm.
              </p>
            </div>
          </div>
        </section>

        <section className="band">
          <div className="col g32" style={wide}>
            <h2 className="d1" style={{ maxWidth: 760 }}>
              You always know where your order stands
            </h2>
            <div className="three">
              <div
                className="col g8"
                style={{ borderTop: "3px dashed #B9AD9A", paddingTop: 18 }}
              >
                <h3 className="d3">Suggested</h3>
                <p className="soft">
                  An idea from Genie. Nothing is saved until you add it.
                </p>
              </div>
              <div
                className="col g8"
                style={{ borderTop: "3px solid var(--ink)", paddingTop: 18 }}
              >
                <h3 className="d3">In your bag</h3>
                <p className="soft">
                  Yours to change. The full price is there, and nothing has been
                  sent to a kitchen.
                </p>
              </div>
              <div
                className="col g8"
                style={{ borderTop: "10px solid var(--herb)", paddingTop: 11 }}
              >
                <h3 className="d3">Ordered</h3>
                <p className="soft">
                  Only after you confirm. Over ₹2,000, we ask a second time. You
                  can cancel until the kitchen starts preparing.
                </p>
              </div>
            </div>
          </div>
        </section>

        <section className="half" style={{ background: "var(--blush)" }}>
          <div className="ph" style={{ borderRadius: 0, minHeight: 460 }}>
            <img
              src="/photos/curries.jpg"
              alt="Bowls of curry and rice laid out for sharing"
              style={{ position: "absolute", inset: 0 }}
            />
          </div>
          <div className="col g24" style={{ ...panel, justifyContent: "center" }}>
            <h2 className="d2">One table, everyone’s own order</h2>
            <p className="lead" style={{ color: "#5C4A40" }}>
              Send a link. Each person adds their own dishes, and their diet
              applies to what they pick. The host checks the shared total and
              confirms for everyone.
            </p>
            <a
              className="btn"
              style={{ alignSelf: "flex-start" }}
              href="/order/#/group"
            >
              Start a group order
            </a>
          </div>
        </section>

        <section
          className="band"
          style={{ background: "var(--herb-d)", color: "#F4F6EC" }}
        >
          <div className="col g32" style={wide}>
            <h2 className="d2">Now in six cities</h2>
            <ul className="cities">
              {[
                "Bengaluru",
                "Mumbai",
                "Delhi",
                "Hyderabad",
                "Chennai",
                "Pune",
              ].map((city) => (
                <li key={city}>{city}</li>
              ))}
            </ul>
            <div className="row wrap between" style={{ paddingTop: 24 }}>
              <p className="lead" style={{ color: "#CBD6C4", maxWidth: 560 }}>
                Twiggy Genie is a simulation. No money is taken and no food is
                sent, so order whatever you like.
              </p>
              <a className="btn big" href="/order/">
                Start an order
              </a>
            </div>
          </div>
        </section>
      </main>
      <footer
        className="row wrap between"
        style={{ padding: "28px clamp(16px,5vw,76px)" }}
      >
        <Wordmark />
        <p className="sm soft">
          Simulated ordering. Photos show the dish, not a specific kitchen’s
          plate. <a href="/photos/CREDITS.txt">Photo credits</a>.{" "}
          <a href="/evals/">Ordering checks</a>.
        </p>
      </footer>
    </div>
  );
}
