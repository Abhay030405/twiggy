"use client";
import { allergens, heat, inr, km, photo, short } from "../lib/dish";
import { Dialog, Diet, Note, Stepper } from "../ui/parts";
import { useTwiggy } from "./store";

export function DishSheet() {
  const { sheet: d, openSheet, quantity, step, picking, kitchens } = useTwiggy();
  if (!d) return null;
  const close = () => openSheet(null);
  const src = photo(d);
  const listed = d.allergens.length > 0;
  const open = kitchens.find((k) => k.id === d.restaurant_id)?.is_open;
  return (
    <Dialog label={d.name} className="dish" close={close}>
      {src ? (
        <div className="ph">
          <img src={src} alt={d.name} />
        </div>
      ) : (
        <div className="ph noph" style={{ fontSize: 44 }}>
          {short(d)}
        </div>
      )}
      <div className="dish-b">
        <div className="row between top">
          <div className="col g4">
            <h2 className="d2">{d.name}</h2>
            <p className="soft">
              {d.restaurant}, {km(d.distance_km)} away
            </p>
          </div>
          <button className="link" onClick={close}>
            Close
          </button>
        </div>
        <div className="meta" style={{ fontSize: 17 }}>
          <Diet dish={d} />
          {d.veg_type === "veg" && !d.jain_friendly && (
            <span>Not marked Jain-friendly</span>
          )}
        </div>
        <dl className="facts">
          <div>
            <dt>Arrives in</dt>
            <dd className="num">{d.eta} min</dd>
          </div>
          <div>
            <dt>Rating</dt>
            <dd className="num">{d.rating.toFixed(1)} of 5</dd>
          </div>
          <div>
            <dt>Heat</dt>
            <dd>{heat(d)}</dd>
          </div>
        </dl>
        <p className="sm soft num" style={{ whiteSpace: "normal" }}>
          {d.prep_minutes} minutes to cook, {d.eta - d.prep_minutes} minutes on
          the road
        </p>
        <Note tone={listed ? "" : "warn"}>
          <b className="b">
            {listed ? allergens(d) + "." : "No allergens listed."}
          </b>{" "}
          {listed
            ? "That’s everything this kitchen has listed. Preparation may involve others."
            : "That means the information is missing, not that the dish is allergen-free. Ask the kitchen if it matters."}
        </Note>
        <div className="row between" style={{ marginTop: "auto" }}>
          <strong className="d2 num">{inr(d.price)}</strong>
          {quantity(d.id) ? (
            <span className="row">
              <span className="b">{picking ? "Your picks" : "In your bag"}</span>
              <Stepper dish={d} />
            </span>
          ) : open === false ? (
            <span className="stage red">Kitchen closed</span>
          ) : (
            <button
              className="btn big"
              onClick={(e) => step(d, 1, e.currentTarget)}
            >
              {picking ? "Add to my picks" : "Add to bag"}
            </button>
          )}
        </div>
        <p className="sm soft">
          {src
            ? "Photo shows the dish, not this kitchen’s exact plate."
            : "We don’t have a photo of this dish yet."}
        </p>
      </div>
    </Dialog>
  );
}
