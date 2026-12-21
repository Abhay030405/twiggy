"use client";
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
  return (
    <Dialog label="Start a new bag?" className="dlg" close={close}>
      <h2 className="d2">Start a new bag?</h2>
      <p>
        Your bag has dishes from{" "}
        <b className="b">{state.cart.lines[0]?.restaurant}</b>. {clash.name}{" "}
        comes from <b className="b">{clash.restaurant}</b>, and one order can
        only come from one kitchen.
      </p>
      <button
        className="btn big full"
        onClick={async () => {
          close();
          if (await refill(clash.lines, true)) openBag(true);
        }}
      >
        Empty bag and add this
      </button>
      <button className="btn line full" onClick={close}>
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
