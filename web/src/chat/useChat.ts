"use client";
import { useState } from "react";
import { api, type Reply, type Table } from "../lib/api";
import { turn } from "../lib/turn";
import { calm, useTwiggy } from "../order/store";
import { useVoice } from "../voice/useVoice";

export type Message = { me?: boolean; text: string; table?: Table };

export function useChat() {
  const { go, run, load, openSheet } = useTwiggy();
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [thinking, setThinking] = useState(false);
  const [asks, setAsks] = useState<string[]>([]);
  const [focus, setFocus] = useState<string | null>(null);
  const voice = useVoice(setDraft);

  const table = messages.findLast((m) => m.table)?.table ?? null;
  const shown = table
    ? ([table.pick, ...table.others].find((o) => o && o.dish.id === focus) ??
      table.pick)
    : null;

  async function say(raw: string) {
    const text = raw.trim().slice(0, 500);
    if (!text || thinking) return;
    go("genie");
    openSheet(null);
    setDraft("");
    setAsks([]);
    setThinking(true);
    setMessages((m) => [...m, { me: true, text }]);
    const add = (m: Message) => setMessages((all) => [...all, m]);
    // Queued with bag changes, so “make it two” sees what was just added.
    await run(async () => {
      try {
        const reply = await api<Reply>("chat", {
          text,
          turn_id: turn(),
          suggest: true,
          focus: shown?.dish.id ?? null,
        });
        if (reply.table?.asks.length && !calm()) {
          // Show what was understood before the answer replaces it.
          setAsks(reply.table.asks);
          await new Promise((done) => setTimeout(done, 750));
        }
        if (reply.table) setFocus(null);
        add({ text: reply.message, table: reply.table });
        await load();
      } catch (e) {
        add({ text: `${(e as Error).message} Your bag is as you left it.` });
      }
    });
    setThinking(false);
  }

  return {
    messages,
    draft,
    setDraft,
    thinking,
    asks,
    table,
    shown,
    setFocus,
    voice,
    say,
  };
}
export type Chat = ReturnType<typeof useChat>;
