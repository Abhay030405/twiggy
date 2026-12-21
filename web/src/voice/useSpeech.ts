"use client";
import { useCallback, useEffect, useRef, useState } from "react";

export function useSpeech(active: boolean) {
  const [supported, support] = useState(false);
  const [enabled, enable] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState("");
  const current = useRef<SpeechSynthesisUtterance | null>(null);
  const allowed = useRef(false);
  const stop = useCallback(() => {
    if (current.current) {
      current.current = null;
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  }, []);
  useEffect(() => {
    support(Boolean(window.speechSynthesis && window.SpeechSynthesisUtterance));
    if (!active) stop();
    return stop;
  }, [active, stop]);
  const read = useCallback(
    (message: string) => {
      if (!supported || !active) return;
      stop();
      setError("");
      const phrase = new SpeechSynthesisUtterance(
        message.replace(/₹([0-9,]+)/g, "$1 rupees"),
      );
      phrase.lang = /[ऀ-ॿ]/.test(message) ? "hi-IN" : "en-IN";
      const voices = speechSynthesis
        .getVoices()
        .filter((v) => v.lang === phrase.lang);
      phrase.voice = voices.find((v) => v.localService) ?? voices[0] ?? null;
      current.current = phrase;
      phrase.onend = () => {
        if (current.current === phrase) {
          current.current = null;
          setSpeaking(false);
        }
      };
      phrase.onerror = () => {
        if (current.current === phrase) {
          stop();
          setError("Playback unavailable. Try Replay.");
        }
      };
      setSpeaking(true);
      speechSynthesis.speak(phrase);
    },
    [active, supported, stop],
  );
  const last = useRef("");
  function announce(id: string, message: string) {
    if (!allowed.current || id === last.current) return;
    last.current = id;
    read(message);
  }
  function toggle() {
    allowed.current = !enabled;
    enable(!enabled);
    if (enabled) stop();
  }
  return { supported, enabled, toggle, read, stop, speaking, error, announce };
}
