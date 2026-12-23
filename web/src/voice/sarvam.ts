"use client";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useTwiggy } from "../order/store";

export function useSarvam() {
  const { session } = useTwiggy();
  const [available, set] = useState(false);
  useEffect(() => {
    let active = true;
    set(false);
    if (session) api<{ enabled: boolean }>("voice")
      .then(r => { if (active) set(r.enabled); })
      .catch(() => {});
    return () => { active = false; };
  }, [session]);
  return available;
}

export async function transcribe(recording: Blob, signal: AbortSignal) {
  const response = await fetch("/api/voice/transcribe", {
    method: "POST", body: recording, signal, headers: { "X-Twiggy": "web" },
  });
  if (!response.ok) throw new Error("Couldn’t transcribe this recording.");
  return (await response.json()).text as string;
}

export async function audioReply(text: string, language: string, signal: AbortSignal) {
  const response = await fetch("/api/voice/speak", {
    method: "POST", signal,
    headers: { "Content-Type": "application/json", "X-Twiggy": "web" },
    body: JSON.stringify({ text, language }),
  });
  if (!response.ok) throw new Error("Playback unavailable");
  return response.blob();
}
