"use client";
import { useEffect, useRef, useState } from "react";
import { useTwiggy } from "../order/store";

type Recognition = {
  lang: string;
  interimResults: boolean;
  continuous: boolean;
  onresult: (e: {
    results: ArrayLike<ArrayLike<{ transcript: string }>>;
  }) => void;
  onerror: (e: { error: string }) => void;
  onend: () => void;
  start(): void;
  stop(): void;
  abort(): void;
};

/** Browser speech input. Words land in the message box and are never auto-sent. */
export function useVoice(finish: (text: string) => void) {
  const { say } = useTwiggy();
  const [listening, setListening] = useState(false);
  const [heard, setHeard] = useState("");
  const words = useRef("");
  const active = useRef<Recognition | null>(null);

  function start() {
    const scope = window as unknown as Record<string, new () => Recognition>;
    const Engine = scope.SpeechRecognition ?? scope.webkitSpeechRecognition;
    if (!Engine) {
      say("This browser can’t listen yet. You can type it instead.", true);
      return;
    }
    const engine = new Engine();
    engine.lang = "en-IN";
    engine.interimResults = true;
    engine.continuous = true;
    engine.onresult = (e) => {
      words.current = Array.from(e.results, (r) => r[0].transcript)
        .join(" ")
        .replace(/\s+/g, " ")
        .trim();
      setHeard(words.current);
    };
    engine.onerror = (e) => {
      if (e.error === "aborted") return;
      say(
        e.error === "not-allowed" || e.error === "service-not-allowed"
          ? "Microphone access is off. Allow it in your browser, or type instead."
          : e.error === "no-speech"
            ? "I didn’t catch anything. Try again, or type it."
            : "Listening stopped. Try again, or type it.",
        true,
      );
    };
    engine.onend = () => {
      if (active.current !== engine) return;
      active.current = null;
      setListening(false);
      if (words.current) finish(words.current);
    };
    words.current = "";
    setHeard("");
    active.current = engine;
    setListening(true);
    try {
      engine.start();
    } catch {
      cancel();
    }
  }
  /** Keep the words. The engine may still add the last one before it ends. */
  const stop = () => active.current?.stop();
  function cancel() {
    const engine = active.current;
    active.current = null;
    engine?.abort();
    setListening(false);
  }
  useEffect(
    () => () => {
      active.current?.abort();
      active.current = null;
    },
    [],
  );
  return { listening, heard, start, stop, cancel };
}
