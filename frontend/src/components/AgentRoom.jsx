import { Check, CircleAlert, Loader2, Minus } from "lucide-react";

const TONE = {
  started: { dot: "bg-saffron-400 animate-pulse", text: "text-sand-200", label: "working" },
  completed: { dot: "bg-emerald-400", text: "text-sand-200", label: "done" },
  fallback: { dot: "bg-amber-300", text: "text-amber-200", label: "fallback" },
  failed: { dot: "bg-red-400", text: "text-red-200", label: "failed" },
};

export function AgentLog({ logs }) {
  if (!logs.length) {
    return <p className="font-mono text-xs text-sand-400">Waiting for the first agent…</p>;
  }
  return (
    <ol className="space-y-2" aria-label="Agent steps">
      {logs.map((entry, i) => {
        const tone = TONE[entry.status] ?? TONE.completed;
        return (
          <li key={`${entry.timestamp}-${i}`} className="flex gap-3 rounded-xl border border-white/5 bg-ink-950/60 px-3.5 py-2.5">
            <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${tone.dot}`} />
            <div className="min-w-0 flex-1">
              <p className="flex flex-wrap items-baseline gap-x-2 text-xs">
                <span className="font-medium text-sand-50">{entry.agent}</span>
                <span className="font-mono text-[10px] uppercase tracking-wider text-sand-400">{tone.label}</span>
                {entry.duration_ms >= 1000 && <span className="font-mono text-[10px] text-sand-400">{Math.round(entry.duration_ms / 1000)}s</span>}
              </p>
              <p className={`mt-0.5 text-sm leading-snug ${tone.text}`}>{entry.message}</p>
              {entry.data_source && <p className="mt-1 font-mono text-[10px] text-sand-400/80">source: {entry.data_source}</p>}
            </div>
          </li>
        );
      })}
    </ol>
  );
}

// The roster: every agent, shown as waiting, working, done, or needing attention, from the real log.
const ROSTER = [
  { name: "Orchestrator", match: ["Orchestrator"] },
  { name: "Destination", match: ["Destination Research"] },
  { name: "Weather", match: ["Weather Intelligence"] },
  { name: "Places", match: ["Places Lookup"] },
  { name: "Transport", match: ["Transportation"] },
  { name: "Stay", match: ["Accommodation"] },
  { name: "Itinerary", match: ["Itinerary Planning"] },
  { name: "Budget", match: ["Budget Optimization"] },
  { name: "Critic", match: ["Travel Critic"] },
];

export function rosterState(logs, match) {
  const mine = logs.filter((l) => match.includes(l.agent));
  if (!mine.length) return "waiting";
  const last = mine[mine.length - 1];
  if (last.status === "started") return "working";
  if (last.status === "failed") return "failed";
  if (last.status === "fallback") return "fallback";
  return "done";
}

const ICON = {
  waiting: <Minus className="h-3.5 w-3.5" />,
  working: <Loader2 className="h-3.5 w-3.5 animate-spin" />,
  done: <Check className="h-3.5 w-3.5" />,
  fallback: <CircleAlert className="h-3.5 w-3.5" />,
  failed: <CircleAlert className="h-3.5 w-3.5" />,
};
const STYLE = {
  waiting: "border-white/10 text-sand-400",
  working: "border-saffron-400/60 bg-saffron-400/10 text-saffron-400",
  done: "border-emerald-400/40 bg-emerald-400/10 text-emerald-300",
  fallback: "border-amber-300/50 bg-amber-300/10 text-amber-200",
  failed: "border-red-400/50 bg-red-400/10 text-red-200",
};

export function AgentRoster({ logs }) {
  return (
    <ul className="grid grid-cols-3 gap-2 sm:grid-cols-5 lg:grid-cols-3 xl:grid-cols-5" aria-label="Agents">
      {ROSTER.map((agent) => {
        const state = rosterState(logs, agent.match);
        return (
          <li key={agent.name} className={`flex items-center gap-2 rounded-xl border px-2.5 py-2 text-xs ${STYLE[state]}`} data-state={state}>
            {ICON[state]}
            <span className="truncate">{agent.name}</span>
          </li>
        );
      })}
    </ul>
  );
}
