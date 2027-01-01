
import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Download, Loader2, Map as MapIcon } from "lucide-react";
import BudgetCharts from "../components/BudgetCharts";
import ChatPanel from "../components/ChatPanel";
import Itinerary from "../components/Itinerary";
import { AgentLog } from "../components/AgentRoom";
import { downloadPdf, getCompare, getExplain, getPlan } from "../lib/api";
import { money, STATUS_LABEL } from "../lib/format";

const TABS = [
  ["overview", "Overview"],
  ["itinerary", "Itinerary"],
  ["compare", "Compare"],
  ["why", "Why"],
  ["steps", "Agent steps"],
];

export default function TripDashboard() {
  const { planId } = useParams();
  const [plan, setPlan] = useState(null);
  const [tab, setTab] = useState("overview");
  const [extra, setExtra] = useState({});
  const [error, setError] = useState(null);
  const [downloadingPdf, setDownloadingPdf] = useState(false);
  const [pdfError, setPdfError] = useState(null);

  const load = useCallback(async () => {
    try {
      setPlan(await getPlan(planId));
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, [planId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    // Comparison and explanations are fetched once per plan version, and refreshed after each change.
    setExtra({});
    if (!plan) return;
    if (tab === "compare" && !extra.compare) getCompare(planId).then((c) => setExtra((e) => ({ ...e, compare: c }))).catch(() => {});
    if (tab === "why" && !extra.why) getExplain(planId).then((w) => setExtra((e) => ({ ...e, why: w }))).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tab, plan?.budget, planId]);

  const handleDownloadPdf = async () => {
    setDownloadingPdf(true);
    setPdfError(null);
    try {
      const title = plan?.selected_destination?.name?.split(",")[0] || plan?.title || "";
      await downloadPdf(planId, title);
    } catch (err) {
      setPdfError(err.message);
    } finally {
      setDownloadingPdf(false);
    }
  };

  if (error) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-ink-950 p-6 text-center text-sand-50">
        <div>
          <p role="alert" className="text-red-200">{error}</p>
          <Link to="/plan" className="mt-4 inline-block text-sm text-saffron-400 underline">Plan a new trip</Link>
        </div>
      </div>
    );
  }
  if (!plan) {
    return <div className="flex min-h-screen items-center justify-center bg-ink-950 text-sand-400"><Loader2 className="h-5 w-5 animate-spin" /></div>;
  }

  const req = plan.request;
  const dest = plan.selected_destination;
  const budget = plan.budget;
  const cur = req.currency;

  return (
    <div className="min-h-screen bg-ink-950 text-sand-50">
      <header className="border-b border-white/10 px-6 py-5">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4">
          <div>
            <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-sand-400 hover:text-sand-50"><ArrowLeft className="h-3.5 w-3.5" /> Home</Link>
            <h1 className="mt-2 font-display text-4xl font-bold">{dest ? dest.name.split(",")[0] : "Your trip"}</h1>
            <p className="mt-1 font-mono text-[11px] uppercase tracking-[0.16em] text-sand-400">
              {req.start_date} → {req.end_date} · {req.duration_days} days · {req.travellers} traveller(s) · {STATUS_LABEL[plan.final_status] ?? plan.final_status}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link to="/trips" className="inline-flex items-center gap-2 rounded-full border border-white/15 px-4 py-2 text-xs text-sand-200 hover:border-white/40">
              My trips
            </Link>
            <Link to={`/map?plan=${planId}`} className="inline-flex items-center gap-2 rounded-full border border-white/15 px-4 py-2 text-xs text-sand-200 hover:border-white/40">
              <MapIcon className="h-3.5 w-3.5" /> Map
            </Link>
            <button
              type="button"
              disabled={downloadingPdf}
              onClick={handleDownloadPdf}
              className="inline-flex items-center gap-2 rounded-full bg-saffron-400 px-4 py-2 text-xs font-bold text-ink-950 hover:bg-saffron-500 disabled:opacity-50"
            >
              {downloadingPdf ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />} PDF
            </button>
          </div>
        </div>
        {pdfError && (
          <div className="mx-auto mt-3 max-w-7xl">
            <p role="alert" className="rounded-xl border border-red-400/30 bg-red-400/5 px-4 py-2 text-xs text-red-200">{pdfError}</p>
          </div>
        )}
      </header>

      <div className="mx-auto grid max-w-7xl gap-6 px-6 py-6 lg:grid-cols-[1fr_380px]">
        <main className="min-w-0 space-y-6">
          <nav className="flex flex-wrap gap-2" role="tablist" aria-label="Trip sections">
            {TABS.map(([key, name]) => (
              <button
                key={key}
                role="tab"
                aria-selected={tab === key}
                onClick={() => setTab(key)}
                className={`rounded-full px-4 py-2 text-xs transition ${tab === key ? "bg-saffron-400 font-bold text-ink-950" : "border border-white/10 text-sand-200 hover:border-white/30"}`}
              >
                {name}
              </button>
            ))}
          </nav>

          {tab === "overview" && (
            <section className="space-y-6">
              {budget && (
                <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
                  <Stat label="Estimated total" value={money(budget.total_estimated, cur)} />
                  <Stat label="Your budget" value={money(budget.total_budget, cur)} />
                  <Stat
                    label="Destination fit"
                    value={
                      !dest
                        ? "-"
                        : dest.data_quality === "fallback"
                          ? "Not scored"
                          : `${dest.suitability_score}/10`
                    }
                  />
                  <Stat label="Critic reviews" value={String(plan.critic_history?.length ?? 1)} />
                </dl>
              )}
              {budget && <BudgetCharts budget={budget} />}
              <div className="rounded-2xl border border-white/10 bg-ink-900/70 p-5">
                <h2 className="font-mono text-[11px] uppercase tracking-[0.18em] text-sand-400">Disclaimers</h2>
                <ul className="mt-3 space-y-1.5 text-sm text-sand-200/85">
                  {(plan.summary?.disclaimers ?? []).map((d) => <li key={d}>• {d}</li>)}
                </ul>
              </div>
            </section>
          )}

          {tab === "itinerary" && <Itinerary days={plan.itinerary} currency={cur} />}

          {tab === "compare" && (
            <section className="rounded-2xl border border-white/10 bg-ink-900/70 p-5">
              {!extra.compare ? (
                <p className="text-sm text-sand-400">Loading comparison…</p>
              ) : (
                <>
                  <ul className="space-y-1.5 text-sm">{extra.compare.highlights.map((h) => <li key={h}>• {h}</li>)}</ul>
                  <div className="mt-5 overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="text-sand-400">
                        <tr>
                          <th className="py-2 pr-4 font-normal">Destination</th>
                          <th className="py-2 pr-4 font-normal">Fit</th>
                          <th className="py-2 pr-4 font-normal">Per day pp (est.)</th>
                          <th className="py-2 pr-4 font-normal">Road</th>
                          <th className="py-2 pr-4 font-normal">Rain</th>
                        </tr>
                      </thead>
                      <tbody>
                        {extra.compare.rows.map((r) => (
                          <tr key={r.name} className={`border-t border-white/5 ${r.is_selected ? "text-saffron-400" : ""}`}>
                            <td className="py-2.5 pr-4">{r.name}{r.is_selected && " ★"}</td>
                            <td className="py-2.5 pr-4 font-mono">
                              {r.data_quality === "fallback"
                                ? "Not scored"
                                : `${r.suitability_score}/10`}
                            </td>
                            <td className="py-2.5 pr-4 font-mono">{money(r.daily_cost_per_person, cur)}</td>
                            <td className="py-2.5 pr-4 font-mono">{r.distance_km != null ? `${Math.round(r.distance_km)} km` : "-"}</td>
                            <td className="py-2.5 pr-4 font-mono">{r.total_rain_mm != null ? `${r.total_rain_mm} mm` : "-"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <ul className="mt-4 space-y-1 text-xs text-sand-400">{extra.compare.notes.map((n) => <li key={n}>{n}</li>)}</ul>
                </>
              )}
            </section>
          )}

          {tab === "why" && (
            <section className="space-y-4">
              {!extra.why ? (
                <p className="text-sm text-sand-400">Loading explanations…</p>
              ) : (
                extra.why.map((item) => (
                  <article key={item.topic} className="rounded-2xl border border-white/10 bg-ink-900/70 p-5">
                    <p className="font-mono text-[11px] uppercase tracking-wider text-saffron-400">{item.title}</p>
                    <p className="mt-1 font-display text-lg font-bold">{item.summary}</p>
                    <ul className="mt-3 space-y-1.5 text-sm text-sand-200/85">
                      {item.evidence.map((e, i) => <li key={i}>• {e}</li>)}
                    </ul>
                  </article>
                ))
              )}
            </section>
          )}

          {tab === "steps" && (
            <section className="rounded-2xl border border-white/10 bg-ink-900/70 p-5">
              <AgentLog logs={plan.agent_log ?? []} />
            </section>
          )}
        </main>

        <aside className="lg:sticky lg:top-6 lg:h-[calc(100vh-3rem)]">
          <ChatPanel planId={planId} onChanged={load} />
        </aside>
      </div>
    </div>
  );
}

function Stat({ label, value }) {
  return (
    <div className="rounded-2xl border border-white/10 bg-ink-900/70 p-4">
      <dt className="font-mono text-[10px] uppercase tracking-wider text-sand-400">{label}</dt>
      <dd className="mt-1.5 font-display text-2xl font-bold">{value}</dd>
    </div>
  );
}
