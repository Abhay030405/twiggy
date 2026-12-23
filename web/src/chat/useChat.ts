"use client";
import { useEffect, useRef, useState } from "react";
import { api } from "../lib/api";
import { turn } from "../lib/turn";
import { useTwiggy } from "../order/store";
import { useVoice } from "../voice/useVoice";
import { useSpeech } from "../voice/useSpeech";
import {
  streamChat,
  type Answer,
  type Trace,
  type RequestTurn,
} from "./stream";

type Message = { me?: boolean; text: string; answer?: Answer };
const message = (answer: Answer): Message => ({ text: answer.message, answer });

export function useChat() {
  const { go, run, load, openSheet, session, route, picking } = useTwiggy();
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [thinking, setThinking] = useState(false);
  const [calls, setCalls] = useState<Trace[]>([]);
  const [partial, setPartial] = useState("");
  const [focus, setFocus] = useState<string | null>(null);
  const [retry, setRetry] = useState<RequestTurn | null>(null);
  const voice = useVoice(setDraft);
  const speech = useSpeech(
    route.screen === "genie" && !voice.listening && !!session,
  );
  const speechRef = useRef(speech);
  speechRef.current = speech;
  const controller = useRef<AbortController | null>(null);
  const conversation = useRef("");
  const busy = useRef(false);
  useEffect(() => {
    const control = new AbortController();
    controller.current = control;
    busy.current = false;
    setMessages([]);
    setDraft("");
    setFocus(null);
    setThinking(false);
    setRetry(null);
    speechRef.current.stop();
    if (!session) return;
    const key = "twiggy.chat";
    const id = sessionStorage.getItem(key) ?? turn();
    sessionStorage.setItem(key, id);
    conversation.current = id;
    api<{ replies: Answer[] }>("chat/" + encodeURIComponent(id))
      .then(({ replies }) => {
        if (!control.signal.aborted)
          setMessages((m) => (m.length ? m : replies.map(message)));
      })
      .catch(() => {});
    return () => control.abort();
  }, [session]);
  const latest = messages.at(-1)?.answer;
  const table = latest?.table ?? null;
  const shown = table
    ? ([table.pick, ...table.others].find((o) => o && o.dish.id === focus) ??
      table.pick)
    : null;
  async function submit(body: RequestTurn) {
    const signal = controller.current?.signal;
    if (!signal || signal.aborted || busy.current || !session) return;
    busy.current = true;
    speech.stop();
    setThinking(true);
    setCalls([]);
    setPartial("");
    setRetry(null);
    await run(async () => {
      if (signal.aborted) return;
      let reply: Answer | null = null;
      try {
        reply = await streamChat(body, signal, (trace, text) => {
          if (!signal.aborted) {
            setCalls(trace);
            setPartial(text);
          }
        });
      } catch {
        if (!signal.aborted) setRetry(body);
      }
      if (signal.aborted) return;
      // The bag loads first, so the saved reply replaces the live one in a
      // single step and its preview is already current.
      try {
        await load();
      } finally {
        if (reply && !signal.aborted) {
          const answer = reply;
          setMessages((m) => [...m, message(answer)]);
          setFocus(null);
          setThinking(false);
          speechRef.current.announce(answer.turn_id, answer.message, body.text);
        }
      }
    });
    if (!signal.aborted) {
      busy.current = false;
      setThinking(false);
    }
  }
  async function say(raw: string, choice?: string) {
    const text = raw.trim().slice(0, 500);
    if (!text || busy.current || !session) return;
    if (picking) {
      setMessages((m) => [
        ...m,
        {
          text: "Finish picking for the group before changing your personal bag.",
        },
      ]);
      return;
    }
    if (!choice && latest?.choice) {
      const ids = latest.choice.ids;
      const index = ["first", "second", "third", "fourth"].indexOf(
        text.toLowerCase().replace(/^the /, "").replace(/ one$/, ""),
      );
      choice = ids[index] ?? ids.find((id) => id === text.toUpperCase());
    }
    go("genie");
    openSheet(null);
    setDraft("");
    setMessages((m) => [...m, { me: true, text }]);
    const lastOrder = messages.findLast((m) => m.answer?.order)?.answer?.order;
    return submit({
      text,
      web: true,
      turn_id: turn(),
      conversation_id: conversation.current,
      focus: choice ?? shown?.dish.id ?? null,
      choice_id: choice ? latest?.turn_id : undefined,
      reply_to:
        latest?.quote || latest?.plan || latest?.clash
          ? latest.turn_id
          : undefined,
      order_id: lastOrder?.order_id,
    });
  }
  return {
    messages,
    latest,
    draft,
    setDraft,
    thinking,
    calls,
    partial,
    table,
    shown,
    setFocus,
    voice,
    speech,
    say,
    retry: retry ? () => submit(retry) : null,
  };
}
export type Chat = ReturnType<typeof useChat>;
