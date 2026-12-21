"use client";
import { byKitchen } from "../lib/dish";
import { Dialog } from "../ui/parts";
import { Bag } from "../cart/Bag";
import { DishSheet } from "./DishSheet";
import { useTwiggy } from "./store";

export function Overlays() {
  if (!useTwiggy().ready) return null;
  return (
    <>
      <Bag />
      <DishSheet />
      <Clash />
      <Toasts />
    </>
  );
}

function Clash() {
  const { clash, setClash, state, refill, openBag } = useTwiggy();
  if (!clash) return null;
  const close = () => setClash(null);
  const names = byKitchen(state.cart.lines).map((k) => k.name);
  const full = names.length >= 3;
  return (
    <Dialog label="Another kitchen" className="dlg" close={close}>
      <h2 className="d2">Order from {full ? "a new kitchen" : "both"}?</h2>
      <p>
        Your bag has dishes from{" "}
        <b className="b">{names.join(" and ")}</b>. {clash.name} comes from{" "}
        <b className="b">{clash.restaurant}</b>.{" "}
        {full
          ? "A bag can hold up to 3 kitchens."
          : "You can have both. Each kitchen delivers separately, and you confirm once."}
      </p>
      {!full && (
        <button
          className="btn big full"
          onClick={async () => {
            close();
            if (await refill(clash.lines, false, true)) openBag(true);
          }}
        >
          Order from both
        </button>
      )}
      <button
        className={full ? "btn big full" : "btn line full"}
        onClick={async () => {
          close();
          if (await refill(clash.lines, true)) openBag(true);
        }}
      >
        Empty bag and add this
      </button>
      <button className="link" onClick={close}>
        Keep my bag
      </button>
    </Dialog>
  );
}

function Toasts() {
  const { undo, setUndo, notice, setNotice, bagOpen, refill } = useTwiggy();
  if (notice)
    return (
      <div
        className={"undo toast" + (notice.bad ? " bad" : "")}
        style={{ zIndex: 61 }}
        role={notice.bad ? "alert" : "status"}
      >
        <span>{notice.text}</span>
        <button onClick={() => setNotice(null)}>Close</button>
      </div>
    );
  if (undo && !bagOpen)
    return (
      <div className="undo toast" role="status">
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
    );
  return null;
}
