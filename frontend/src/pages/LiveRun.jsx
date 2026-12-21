import { useEffect } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ArrowRight, Loader2, Radio } from "lucide-react";
import { AgentLog, AgentRoster } from "../components/AgentRoom";
import { useJob } from "../lib/useJob";

export default function LiveRun() {
  const { jobId } = useParams();
  const navigate = useNavigate();
  const { job, error } = useJob(jobId);

  useEffect(() => {
    if (job?.status === "done" && job.plan_id) {
      const timer = setTimeout(() => navigate(`/trips/${job.plan_id}`), 1200);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [job, navigate]);

  const running = !job || job.status === "running";
  const failed = job?.status === "failed";

  return (
    <div className="min-h-screen bg-ink-950 px-6 py-10 text-sand-50">
      <div className="mx-auto max-w-5xl">
        <p className="inline-flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.2em] text-saffron-400">
          <Radio className="h-3.5 w-3.5" /> Agent control room · live
        </p>
        <h1 className="mt-3 font-display text-4xl font-bold">
          {running && "The agents are planning your trip"}
          {job?.status === "done" && "Plan ready"}
          {failed && "Planning stopped"}
        </h1>
        <p className="mt-2 font-mono text-xs text-sand-400">
          {job ? `${job.elapsed_seconds}s elapsed · latest step: ${job.stage}` : "Connecting…"}
        </p>

        {error && <p className="mt-4 rounded-xl border border-amber-300/30 bg-amber-300/5 px-4 py-3 text-xs text-amber-200">Connection hiccup, retrying: {error}</p>}

        <div className="mt-8 grid gap-6 lg:grid-cols-[1fr_340px]">
          <section className="rounded-2xl border border-white/10 bg-ink-900/70 p-5">
            <h2 className="mb-3 font-mono text-[11px] uppercase tracking-[0.18em] text-sand-400">Live steps</h2>
            <AgentLog logs={job?.logs ?? []} />
            {running && (
              <p className="mt-4 flex items-center gap-2 text-xs text-sand-400"><Loader2 className="h-3.5 w-3.5 animate-spin" /> Waiting for the next step…</p>
            )}
          </section>
          <aside className="space-y-4">
            <AgentRoster logs={job?.logs ?? []} />
            {job?.status === "done" && (
              <Link to={`/trips/${job.plan_id}`} className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-saffron-400 px-5 py-3 text-sm font-bold text-ink-950">
                Open your trip <ArrowRight className="h-4 w-4" />
              </Link>
            )}
            {failed && (
              <div role="alert" className="rounded-xl border border-red-400/30 bg-red-400/5 p-4 text-sm text-red-200">
                {job.error}
                <Link to="/plan" className="mt-3 block text-xs text-sand-200 underline">Try again with a different plan</Link>
              </div>
            )}
            <p className="text-xs leading-relaxed text-sand-400">
              Each step is a real agent action. Prices are estimates, availability is not checked, and nothing is booked.
            </p>
          </aside>
        </div>
      </div>
    </div>
  );
}
