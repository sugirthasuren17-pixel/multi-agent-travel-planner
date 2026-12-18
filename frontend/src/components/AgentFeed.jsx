import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import {
  Compass,
  Search,
  CloudSun,
  Train,
  BedDouble,
  Map as MapIcon,
  Wallet,
  ShieldCheck,
  Check,
} from "lucide-react";

const AGENTS = [
  { name: "Orchestrator", icon: Compass, task: "Splitting the request into subtasks" },
  { name: "Destination", icon: Search, task: "Ranking regions against your interests" },
  { name: "Weather", icon: CloudSun, task: "Reading forecast, flagging rain risk" },
  { name: "Transport", icon: Train, task: "Comparing train, flight and road options" },
  { name: "Stay", icon: BedDouble, task: "Matching stays to budget and location" },
  { name: "Itinerary", icon: MapIcon, task: "Routing days to cut travel time" },
  { name: "Budget", icon: Wallet, task: "Trimming costs to fit your limit" },
  { name: "Critic", icon: ShieldCheck, task: "Validating plan, checking conflicts" },
];

export default function AgentFeed() {
  const [active, setActive] = useState(0);

  useEffect(() => {
    const id = setInterval(() => {
      setActive((a) => (a + 1) % (AGENTS.length + 2));
    }, 1500);
    return () => clearInterval(id);
  }, []);

  return (
    <div
      id="agents"
      className="rounded-2xl border border-white/10 bg-ink-900/70 p-6 shadow-2xl shadow-black/40 backdrop-blur-xl"
    >
      <div className="mb-5 flex items-center justify-between">
        <h2 className="font-mono text-xs uppercase tracking-[0.2em] text-sand-400">
          Agent control room
        </h2>
        <span className="rounded-full bg-saffron-400/10 px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider text-saffron-400">
          Demo preview
        </span>
      </div>

      <ul className="space-y-1.5">
        {AGENTS.map((agent, i) => {
          const status = i < active ? "done" : i === active ? "active" : "pending";
          const Icon = agent.icon;
          return (
            <motion.li
              key={agent.name}
              animate={{ opacity: status === "pending" ? 0.35 : 1 }}
              className={`flex items-center gap-3 rounded-xl px-3 py-2.5 transition-colors ${
                status === "active" ? "bg-saffron-400/10" : ""
              }`}
            >
              <div
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
                  status === "active"
                    ? "bg-saffron-400 text-ink-950"
                    : "bg-ink-700 text-sand-200"
                }`}
              >
                {status === "done" ? (
                  <Check className="h-4 w-4" />
                ) : (
                  <Icon className="h-4 w-4" />
                )}
              </div>
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{agent.name}</p>
                {status === "active" && (
                  <p className="truncate font-mono text-xs text-saffron-400">{agent.task}</p>
                )}
              </div>
              {status === "active" && (
                <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-saffron-400" />
              )}
            </motion.li>
          );
        })}
      </ul>
    </div>
  );
}