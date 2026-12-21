import {
  api,
  type Reply,
  type Quote,
  type Cart,
  type Order,
  type MealPlan,
} from "../lib/api";
export type Trace = { tool: string; ms?: number; outcome?: number | string };
export type Answer = Reply & {
  turn_id: string;
  trace: Trace[];
  quote?: Quote & Cart & { deliver_to: string };
  order?: Order;
  plan?: MealPlan;
  /** Set when a dish comes from another kitchen and Genie asks what to do. */
  /** Set when something must be finished before Genie can place the order. */
  setup?: import("../lib/api").Needs;
  clash?: { dish_id: string; quantity: number; restaurant: string };
  choice?: { ids: string[]; version: number };
};
export type RequestTurn = {
  text: string;
  web: true;
  conversation_id: string;
  turn_id: string;
  focus?: string | null;
  reply_to?: string;
  choice_id?: string;
  order_id?: string;
};

export async function streamChat(
  body: RequestTurn,
  signal: AbortSignal,
  progress: (calls: Trace[], text: string) => void,
) {
  const response = await fetch("/api/chat", {
    method: "POST",
    signal,
    headers: {
      "Content-Type": "application/json",
      "X-Twiggy": "web",
      Accept: "text/event-stream",
    },
    body: JSON.stringify({ ...body, suggest: true }),
  });
  if (!response.ok || !response.body) throw Error("Unable to reach Genie");
  if (!response.headers.get("content-type")?.includes("text/event-stream"))
    return (await response.json()) as Answer;
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "",
    text = "",
    seen = 0;
  const calls: Trace[] = [];
  try {
    while (true) {
      const chunk = await reader.read();
      if (chunk.done) break;
      buffer = (buffer + chunk.value).replace(/\r\n/g, "\n");
      const frames = buffer.split("\n\n");
      buffer = frames.pop() ?? "";
      for (const frame of frames) {
        const lines = frame.split("\n");
        const kind = lines
          .find((l) => l.startsWith("event:"))
          ?.slice(6)
          .trim();
        const raw = lines
          .filter((l) => l.startsWith("data:"))
          .map((l) => l.slice(5))
          .join("\n");
        if (!kind || !raw) continue;
        const data = JSON.parse(raw);
        if (data.turn_id !== body.turn_id || data.seq <= seen) continue;
        seen = data.seq;
        if (kind === "final") return data as Answer;
        if (kind === "error") throw Error("Turn interrupted");
        if (kind === "text-delta") text += data.text;
        if (kind === "tool-start" || kind === "tool-end")
          calls[data.call - 1] = data;
        progress([...calls], text);
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
  }
  if (signal.aborted) throw Error("Session ended");
  // The connection ended without a terminal frame. Reuse this exact turn.
  return api<Answer>("chat", { ...body, suggest: true });
}
