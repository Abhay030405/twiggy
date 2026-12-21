"use client";
import { useEffect } from "react";

/** Group invites sent before the app moved to /order/ still open the group. */
export function InviteRedirect() {
  useEffect(() => {
    if (new URLSearchParams(location.hash.slice(1)).get("join"))
      location.replace("/order/" + location.hash);
  }, []);
  return null;
}
