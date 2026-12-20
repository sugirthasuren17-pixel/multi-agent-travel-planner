import { motion } from "framer-motion";
import { ArrowRight, Map as MapIcon } from "lucide-react";
import { Link } from "react-router-dom";
import Navbar from "../components/Navbar";
import RouteArt from "../components/RouteArt";
import AgentFeed from "../components/AgentFeed";
import ApiStatus from "../components/ApiStatus";

const STATS = [
  ["8", "specialised agents"],
  ["1", "shared plan state"],
  ["0", "bookings without your approval"],
];

export default function Landing() {
  return (
    <div className="relative min-h-screen overflow-hidden bg-ink-950">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_20%_10%,rgba(255,179,71,0.14),transparent_50%),radial-gradient(ellipse_at_90%_80%,rgba(61,214,198,0.08),transparent_45%)]" />
      <RouteArt />
      <Navbar />

      <main className="relative mx-auto grid max-w-7xl items-center gap-14 px-6 pb-24 pt-12 lg:grid-cols-2 lg:pt-24">
        <motion.div
          initial={{ opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8 }}
        >
          <ApiStatus />

          <h1 className="mt-8 font-display text-5xl font-bold leading-[1.05] tracking-tight md:text-7xl">
            Eight AI agents.
            <br />
            One trip,{" "}
            <span className="italic text-saffron-400">planned properly.</span>
          </h1>

          <p className="mt-6 max-w-xl text-lg leading-relaxed text-sand-200/80">
            Research, budgeting, routing and weather checks run in parallel, then a
            critic agent challenges the plan before you ever see it. Every estimate is
            labelled, and nothing is booked without your say-so.
          </p>

          <div className="mt-9 flex flex-wrap gap-3">
            <Link
              to="/map"
              className="inline-flex items-center gap-2 rounded-full bg-saffron-400 px-6 py-3.5 text-sm font-bold text-ink-950 transition hover:bg-saffron-500"
            >
              <MapIcon className="h-4 w-4" />
              Open the trip map
              <ArrowRight className="h-4 w-4" />
            </Link>
            <a
              href="#agents"
              className="inline-flex items-center gap-2 rounded-full border border-white/15 px-6 py-3.5 text-sm font-medium text-sand-200 transition hover:border-white/40"
            >
              Watch the agents work
            </a>
          </div>

          <dl className="mt-14 flex gap-10 border-t border-white/10 pt-6">
            {STATS.map(([value, label]) => (
              <div key={label}>
                <dt className="font-display text-3xl font-bold text-sand-50">{value}</dt>
                <dd className="mt-1 max-w-[9rem] text-xs text-sand-400">{label}</dd>
              </div>
            ))}
          </dl>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 24 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.8, delay: 0.2 }}
        >
          <AgentFeed />
        </motion.div>
      </main>
    </div>
  );
}
