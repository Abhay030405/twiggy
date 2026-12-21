"use client";
import { useTwiggy } from "./store";

/** Shown while dishes go to a group order instead of the bag. */
export function PickingBar() {
  const { picking, state, go } = useTwiggy();
  if (!picking) return null;
  const host = state.group?.members.find((m) => m.host);
  return (
    <div
      className="note"
      style={{
        background: "var(--sage)",
        alignItems: "center",
        justifyContent: "space-between",
      }}
    >
      <b className="b">Picking for {host?.name}’s group order</b>
      <button className="btn" onClick={() => go("group")}>
        Done picking
      </button>
    </div>
  );
}
