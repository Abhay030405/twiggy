"use client";
import { useEffect, useRef, useState } from "react";
import { transcribe, useSarvam } from "./sarvam";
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

  const available = useSarvam();
  const pending = useRef<AbortController | null>(null);
  const recorder = useRef<MediaRecorder | null>(null);

  function start() {
    if (available && typeof navigator.mediaDevices?.getUserMedia === "function" && typeof MediaRecorder !== "undefined" &&
        window.confirm("Send this recording to Sarvam for transcription? Cancel to use browser dictation.")) {
      void record();
      return;
    }
    browserDictation();
  }

  async function record() {
    const control = new AbortController();
    pending.current = control;
    setHeard("");
    setListening(true);
    let stream: MediaStream | undefined;
    const release = () => stream?.getTracks().forEach(track => track.stop());
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      if (control.signal.aborted) { release(); return; }
      const engine = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      recorder.current = engine;
      engine.ondataavailable = event => chunks.push(event.data);
      const timer = window.setTimeout(() => {
        if (engine.state === "recording") engine.stop();
      }, 20000);
      control.signal.addEventListener("abort", () => {
        clearTimeout(timer);
        if (engine.state === "recording") engine.stop();
        release();
      }, { once: true });
      engine.onerror = () => {
        if (!control.signal.aborted) { cancel(); say("Recording failed. Try browser dictation.", true); }
      };
      engine.onstop = async () => {
        clearTimeout(timer);
        release();
        if (control.signal.aborted) return;
        recorder.current = null;
        setHeard("Transcribing…");
        try {
          const text = await transcribe(new Blob(chunks, { type: engine.mimeType }), control.signal);
          if (!control.signal.aborted) finish(text);
        } catch {
          if (!control.signal.aborted) say("Try browser dictation or type your message.", true);
        } finally {
          if (!control.signal.aborted) { pending.current = null; setListening(false); }
        }
      };
      engine.start();
    } catch {
      release();
      if (!control.signal.aborted) { cancel(); say("Allow microphone access or try browser dictation.", true); }
    }
  }

  function browserDictation() {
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
  function stop() {
    if (recorder.current?.state === "recording") recorder.current.stop();
    else if (pending.current && !recorder.current) cancel();
    else active.current?.stop();
  }
  function cancel() {
    pending.current?.abort();
    pending.current = null;
    recorder.current = null;
    const engine = active.current;
    active.current = null;
    engine?.abort();
    setListening(false);
  }
  useEffect(
    () => () => {
      pending.current?.abort();
      active.current?.abort();
      active.current = null;
    },
    [],
  );
  return { listening, heard, start, stop, cancel };
}
