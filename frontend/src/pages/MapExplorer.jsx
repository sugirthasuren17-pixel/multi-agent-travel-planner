import { useEffect, useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { ArrowLeft, Info, Loader2, Sparkles } from "lucide-react";
import TripMap from "../components/map/TripMap";
import DayPanel, { LayerToggles } from "../components/map/DayPanel";
import { defaultTripRequest, getTripMap, startJob } from "../lib/api";
import { formatDuration, formatKm, pointsForView, routeViewPoints, tripTotals } from "../lib/mapUtils";
import sampleTrip from "../lib/sampleTrip.json";

const DEFAULT_LAYERS = { route: true, attractions: true, lodging: true, legs: true };

export default function MapExplorer() {
  const [params, setParams] = useSearchParams();
  const navigate = useNavigate();
  const [data, setData] = useState(sampleTrip);
  const [source, setSource] = useState("sample");
  const [selectedDay, setSelectedDay] = useState(null);
  const [activeStop, setActiveStop] = useState(null);
  const [layers, setLayers] = useState(DEFAULT_LAYERS);
  const [focus, setFocus] = useState({ points: pointsForView(sampleTrip, null) });
  const [status, setStatus] = useState({ kind: "idle" });
  const [planIdInput, setPlanIdInput] = useState(params.get("plan") ?? "");
  const [showLegend, setShowLegend] = useState(false);

  const showData = (next, src) => {
    setData(next);
    setSource(src);
    setSelectedDay(null);
    setActiveStop(null);
    setFocus({ points: pointsForView(next, null) });
  };

  const loadPlan = async (id) => {
    const planId = id.trim();
    if (!planId) return;
    setStatus({ kind: "loading" });
    try {
      const result = await getTripMap(planId);
      showData(result, "live");
      setParams({ plan: planId });
      setStatus({ kind: "idle" });
    } catch (error) {
      setStatus({ kind: "error", message: error.message });
    }
  };

  // Planning runs as a background job, so the browser never waits on one long request.
  const planLive = async () => {
    setStatus({ kind: "planning" });
    try {
      const { job_id } = await startJob(defaultTripRequest());
      navigate(`/plan/${job_id}`);
    } catch (error) {
      setStatus({ kind: "error", message: error.message });
    }
  };

  useEffect(() => {
    if (params.get("plan")) loadPlan(params.get("plan"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const selectDay = (dayNumber) => {
    const next = selectedDay === dayNumber ? null : dayNumber;
    setSelectedDay(next);
    setActiveStop(null);
    setFocus({ points: pointsForView(data, next) });
  };

  const selectStop = (dayNumber, order) => {
    const stop = data.days.find((d) => d.day_number === dayNumber)?.stops.find((s) => s.order === order);
    if (!stop) return;
    setSelectedDay(dayNumber);
    setActiveStop({ day: dayNumber, order });
    setFocus({ points: [[stop.latitude, stop.longitude]], zoom: 16 });
  };

  const totals = tripTotals(data);
  const busy = status.kind === "planning" || status.kind === "loading";
  const routeQuality = data.trip_route?.data_quality ?? data.days.find((d) => d.route)?.route.data_quality;

  return (
    <div className="flex h-screen flex-col bg-ink-950 text-sand-50 lg:flex-row">
      <aside className="flex max-h-[58vh] w-full shrink-0 flex-col border-b border-white/10 bg-ink-900 lg:max-h-none lg:h-full lg:w-[410px] lg:border-b-0 lg:border-r">
        <div className="space-y-4 px-5 pb-4 pt-5">
          <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-sand-400 transition hover:text-sand-50">
            <ArrowLeft className="h-3.5 w-3.5" /> Back
          </Link>
          <div className="flex items-start justify-between gap-3">
            <div>
              <h1 className="font-display text-3xl font-bold leading-tight">
                {data.destination ? data.destination.name.split(",")[0] : "Trip map"}
              </h1>
              <p className="mt-1 font-mono text-[11px] uppercase tracking-[0.18em] text-sand-400">Interactive trip map</p>
            </div>
            <span
              className={`shrink-0 rounded-full px-2.5 py-1 font-mono text-[10px] uppercase tracking-wider ${
                source === "live" ? "bg-emerald-400/10 text-emerald-300" : "bg-saffron-400/10 text-saffron-400"
              }`}
            >
              {source === "live" ? "Live plan" : "Sample data"}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={planLive}
              disabled={busy}
              className="inline-flex items-center gap-2 rounded-full bg-saffron-400 px-4 py-2 text-xs font-bold text-ink-950 transition hover:bg-saffron-500 disabled:opacity-50"
            >
              <Sparkles className="h-3.5 w-3.5" /> Plan a live trip
            </button>
            <button
              onClick={() => {
                showData(sampleTrip, "sample");
                setParams({});
                setStatus({ kind: "idle" });
              }}
              className="rounded-full border border-white/10 px-4 py-2 text-xs text-sand-200 transition hover:border-white/30"
            >
              Sample trip
            </button>
          </div>

          <div className="flex gap-2">
            <input
              value={planIdInput}
              onChange={(e) => setPlanIdInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && loadPlan(planIdInput)}
              placeholder="Plan ID from /trips/plan"
              className="min-w-0 flex-1 rounded-full border border-white/10 bg-ink-950 px-4 py-2 font-mono text-xs placeholder:text-sand-400/60 focus:border-saffron-400/60 focus:outline-none"
            />
            <button
              onClick={() => loadPlan(planIdInput)}
              disabled={busy || !planIdInput.trim()}
              className="rounded-full border border-white/10 px-4 py-2 text-xs transition hover:border-white/30 disabled:opacity-40"
            >
              Load
            </button>
          </div>

          {busy && (
            <div className="flex items-start gap-3 rounded-xl border border-saffron-400/20 bg-saffron-400/5 px-3.5 py-3 text-xs text-sand-200">
              <Loader2 className="mt-0.5 h-4 w-4 shrink-0 animate-spin text-saffron-400" />
              <span>
                {status.kind === "planning"
                  ? "Starting the agents… you'll follow their progress on the next page."
                  : "Loading routes. The first load takes a few seconds."}
              </span>
            </div>
          )}
          {status.kind === "error" && (
            <div className="rounded-xl border border-red-400/30 bg-red-400/5 px-3.5 py-3 text-xs text-red-200" role="alert">
              {status.message}
            </div>
          )}

          <dl className="grid grid-cols-3 gap-3 border-t border-white/10 pt-4">
            <div>
              <dt className="font-mono text-[10px] uppercase tracking-wider text-sand-400">Stops</dt>
              <dd className="mt-1 font-display text-xl font-bold">
                {totals.stops}
                <span className="text-sm text-sand-400">/{totals.activities}</span>
              </dd>
            </div>
            <div>
              <dt className="font-mono text-[10px] uppercase tracking-wider text-sand-400">Day routes</dt>
              <dd className="mt-1 font-display text-xl font-bold">{formatKm(totals.km)}</dd>
            </div>
            <div>
              <dt className="font-mono text-[10px] uppercase tracking-wider text-sand-400">Driving</dt>
              <dd className="mt-1 font-display text-xl font-bold">{formatDuration(totals.minutes)}</dd>
            </div>
          </dl>

          <LayerToggles layers={layers} onToggle={(key) => setLayers((l) => ({ ...l, [key]: !l[key] }))} />

          <div className="flex gap-2 text-xs">
            <button onClick={() => setFocus({ points: routeViewPoints(data) })} className="rounded-full border border-white/10 px-3 py-1.5 text-sand-200 transition hover:border-white/30">
              Whole route
            </button>
            <button onClick={() => setFocus({ points: pointsForView(data, selectedDay) })} className="rounded-full border border-white/10 px-3 py-1.5 text-sand-200 transition hover:border-white/30">
              Zoom to {selectedDay ? `day ${selectedDay}` : "destination"}
            </button>
          </div>

          {data.notes.map((note) => (
            <p key={note} className="flex gap-2 text-xs leading-relaxed text-sand-400">
              <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              {note}
            </p>
          ))}
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          <DayPanel data={data} selectedDay={selectedDay} activeStop={activeStop} onSelectDay={selectDay} onSelectStop={selectStop} />
        </div>
      </aside>

      <main className="relative min-h-[42vh] flex-1">
        <TripMap data={data} selectedDay={selectedDay} activeStop={activeStop} layers={layers} focus={focus} onSelectStop={selectStop} />

        <div className="absolute left-4 top-4 z-[1000]">
          <button
            type="button"
            onClick={() => setShowLegend((v) => !v)}
            className="rounded-full border border-white/15 bg-ink-900/90 px-3 py-1.5 text-[11px] font-medium text-sand-200 backdrop-blur hover:border-white/35"
          >
            {showLegend ? "Hide legend" : "Legend"}
          </button>

          {showLegend && (
            <div className="pointer-events-none mt-2 space-y-2 rounded-xl border border-white/10 bg-ink-900/90 px-3.5 py-3 text-[11px] text-sand-200 backdrop-blur">
              <p className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full border border-sand-200 bg-sand-400" /> Attraction (OpenStreetMap)
              </p>
              <p className="flex items-center gap-2">
                <span className="h-2.5 w-2.5 rounded-full border-2 border-sky-300 bg-ink-900" /> Lodging, location only
              </p>
              <p className="flex items-center gap-2">
                <span className="h-0.5 w-5 bg-saffron-400" /> {routeQuality === "routed" ? "Road route (OSRM)" : "Estimated route"}
              </p>
            </div>
          )}
        </div>
      </main>
    </div>
  );
}