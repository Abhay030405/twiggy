"use client";
import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useTwiggy } from "../order/store";
import { Note } from "../ui/parts";

type Entry = { at: number; tool: string; decision: string; rule: string };

export function Activity() {
  const { state } = useTwiggy();
  const [rows, show] = useState<Entry[]>([]);
  const [message, report] = useState("");
  const [refresh, reload] = useState(0);
  const [failed, fail] = useState(false);
  useEffect(() => {
    let current = true;
    api<{ entries: Entry[] }>("assistant/activity")
      .then(({ entries }) => {
        if (current) { show(entries); fail(false); }
      })
      .catch(() => { if (current) fail(true); });
    return () => { current = false; };
  }, [state, refresh]);

  async function check() {
    report("Checking history…");
    reload(n => n + 1);
    try {
      const result = await api<{ valid: boolean; count: number }>("assistant/activity?verify=true");
      report(result.valid ? `Verified ${result.count} decisions.` : "History check failed. Review your connected assistants.");
    } catch {
      report("Couldn’t check history. Try again.");
    }
  }
  const blocked = rows.filter(row => row.decision === "blocked");
  return (
    <section className="col g16" aria-label="Security activity">
      <h2 className="d3">Blocked for your safety</h2>
      {failed ? <Note tone="red">Couldn’t load recent activity.</Note> :
        !blocked.length ? <p>No refusals in the last 25 decisions.</p> :
        blocked.slice(0, 5).map(row => (
          <div key={row.at} className="col g8">
            <strong>{row.tool.replaceAll("_", " ")} · {row.rule.replaceAll("_", " ")}</strong>
            <time className="sm soft">{new Date(row.at * 1000).toLocaleString()}</time>
          </div>
        ))}
      <button className="btn line" onClick={check}>Check history</button>
      <p role="status" className="sm">{message}</p>
    </section>
  );
}
