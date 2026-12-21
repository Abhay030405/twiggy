"use client";
import { byKitchen, inr, short } from "../lib/dish";
import { useTwiggy } from "../order/store";
import { Allergens, Note, Stepper, useDialog } from "../ui/parts";

export function Bag() {
  const { state, bagOpen, openBag, undo, setUndo, refill, go, step, lead } =
    useTwiggy();
  const { lines, total, eta, over_budget } = state.cart;
  const several = byKitchen(lines).length > 1;
  const close = () => openBag(false);
  const box = useDialog<HTMLElement>(bagOpen, close);
  return (
    <>
      {bagOpen && (
        <button
          className="scrim"
          tabIndex={-1}
          aria-label="Close bag"
          onClick={close}
        />
      )}
      <aside
        ref={box}
        className={"bag" + (bagOpen ? " open" : "")}
        role="dialog"
        aria-modal={bagOpen}
        aria-label="Your bag"
      >
        <div className="bag-in">
          <div className="row between">
            <h2 className="d2" style={{ fontSize: 31 }}>
              Your bag
            </h2>
            <button className="link" onClick={close}>
              Close
            </button>
          </div>
          {undo && (
            <div className="undo" role="status">
              <span>Removed {undo.name}</span>
              <button
                onClick={() => {
                  setUndo(null);
                  refill([undo], false);
                }}
              >
                Undo
              </button>
            </div>
          )}
          {!lines.length ? (
            <div className="col g16">
              <p className="soft">
                Nothing in here yet. Whatever you add while browsing or talking to
                Genie lands in this one bag.
              </p>
              {lead ? (
                <button className="btn line" onClick={() => step(lead, 1)}>
                  Start with {short(lead).toLowerCase()}
                </button>
              ) : (
                <button className="btn line" onClick={() => go("genie")}>
                  Ask Genie for an idea
                </button>
              )}
            </div>
          ) : (
            <div className="col g16">
              {byKitchen(lines).map((k) => (
                <section key={k.id} aria-label={"From " + k.name}>
                  <p className="soft">
                    From{" "}
                    <button
                      className="b plink"
                      style={{ textDecoration: "underline" }}
                      onClick={() => go("kitchen", k.id)}
                    >
                      {k.name}
                    </button>
                    {several && `, about ${k.eta} min`}
                  </p>
                  {k.lines.map((d) => (
                    <div className="bline" key={d.id}>
                      <p className="b">{d.name}</p>
                      <p className="num b">{inr(d.price * d.quantity)}</p>
                      <div style={{ gridColumn: "1/-1" }}>
                        <Allergens dish={d} />
                      </div>
                      <Stepper dish={d} named />
                      <button
                        className="link sm"
                        aria-label={"Remove " + short(d)}
                        onClick={() => step(d, -d.quantity)}
                      >
                        Remove
                      </button>
                    </div>
                  ))}
                </section>
              ))}
              {several && (
                <p className="sm soft">
                  Each kitchen delivers separately. You confirm once.
                </p>
              )}
              <div className="sum">
                <div className="row between">
                  <span>Delivery</span>
                  <span>Free</span>
                </div>
                <div className="row between">
                  <span>{several ? "All here in about" : "Arrives in about"}</span>
                  <span className="b num">{eta} min</span>
                </div>
                <div className="row between t1">
                  <span>Total</span>
                  <span key={total} className="count num">
                    {inr(total)}
                  </span>
                </div>
              </div>
              {over_budget && (
                <Note tone="warn">
                  That’s over your usual {inr(state.profile.budget)}. You can
                  still order.
                </Note>
              )}
              <button className="btn big full" onClick={() => go("checkout")}>
                Review order
              </button>
              <p className="sm soft">
                Nothing is ordered until you confirm on the next screen.
              </p>
            </div>
          )}
        </div>
      </aside>
    </>
  );
}
