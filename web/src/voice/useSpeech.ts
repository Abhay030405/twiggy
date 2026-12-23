"use client";
import { audioReply, useSarvam } from "./sarvam";
import { useCallback, useEffect, useRef, useState } from "react";

export function useSpeech(active: boolean) {
  const [supported, support] = useState(false);
  const [enabled, enable] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [error, setError] = useState("");
  const current = useRef<SpeechSynthesisUtterance | null>(null);
  const allowed = useRef(false);
  const available = useSarvam();
  const remote = useRef(false);
  const playback = useRef<AbortController | null>(null);
  const language = useRef("en-IN");
  const stop = useCallback(() => {
    playback.current?.abort();
    playback.current = null;
    if (current.current) {
      current.current = null;
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  }, []);
  useEffect(() => {
    support(available || Boolean(window.speechSynthesis && window.SpeechSynthesisUtterance));
    if (!active) stop();
    return stop;
  }, [active, stop, available]);
  const read = useCallback(
    (message: string) => {
      if (!supported || !active) return;
      stop();
      setError("");
      if (remote.current && available) {
        const control = new AbortController();
        playback.current = control;
        setSpeaking(true);
        audioReply(message, language.current, control.signal).then(async blob => {
          if (control.signal.aborted) return;
          const url = URL.createObjectURL(blob);
          const audio = new Audio(url);
          control.signal.addEventListener("abort", () => {
            audio.pause();
            URL.revokeObjectURL(url);
          }, { once: true });
          audio.onended = () => { if (!control.signal.aborted) stop(); };
          audio.onerror = () => {
            if (!control.signal.aborted) { stop(); setError("Playback unavailable. Try Replay."); }
          };
          await audio.play();
        }).catch(() => {
          if (!control.signal.aborted) { stop(); setError("Playback unavailable. Try Replay."); }
        });
        return;
      }
      if (!window.speechSynthesis || !window.SpeechSynthesisUtterance) {
        setError("Browser playback unavailable.");
        return;
      }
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
    [active, supported, stop, available],
  );
  const last = useRef("");
  function announce(id: string, message: string, input: string) {
    language.current = /[ऀ-ॿ]|\b(ek|do|kuch|chahiye|mujhe|bina|haan|nahi|teekha|jaldi|bhai|karo|karna|mein|kam|sasta|wala|mangao)\b/i.test(input) ? "hi-IN" : "en-IN";
    if (!allowed.current || id === last.current) return;
    last.current = id;
    read(message);
  }
  function toggle() {
    remote.current = !enabled && available && window.confirm("Send new Genie replies to Sarvam for speech? Cancel to use browser playback.");
    allowed.current = !enabled;
    enable(!enabled);
    if (enabled) stop();
  }
  return { supported, enabled, toggle, read, stop, speaking, error, announce };
}
