import { BedDouble, Clock, Landmark, Route as RouteIcon, Ruler } from "lucide-react";
import { dayColor, formatDuration, formatKm } from "../../lib/mapUtils";

const LAYER_OPTIONS = [
  { key: "route", label: "Trip route", icon: RouteIcon },
  { key: "attractions", label: "Attractions", icon: Landmark },
  { key: "lodging", label: "Lodging", icon: BedDouble },
  { key: "legs", label: "Distances", icon: Ruler },
];

export function LayerToggles({ layers, onToggle }) {
  return (
    <div className="flex flex-wrap gap-2">
      {LAYER_OPTIONS.map(({ key, label, icon: Icon }) => (
        <button
          key={key}
          onClick={() => onToggle(key)}
          aria-pressed={layers[key]}
          className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs transition ${
            layers[key]
              ? "border-saffron-400/60 bg-saffron-400/10 text-saffron-400"
              : "border-white/10 text-sand-400 hover:text-sand-50"
          }`}
        >
          <Icon className="h-3.5 w-3.5" />
          {label}
        </button>
      ))}
    </div>
  );
}

export default function DayPanel({ data, selectedDay, activeStop, onSelectDay, onSelectStop }) {
  if (!data.days.length) {
    return <p className="px-5 py-6 text-sm text-sand-400">This plan has no itinerary days to show.</p>;
  }

  return (
    <ul className="space-y-2 px-4 pb-6">
      {data.days.map((day) => {
        const color = dayColor(day.day_number);
        const open = selectedDay === day.day_number;
        return (
          <li key={day.day_number} className={`rounded-2xl border transition ${open ? "border-white/20 bg-white/[0.04]" : "border-white/5"}`}>
            <button onClick={() => onSelectDay(day.day_number)} className="flex w-full items-center gap-3 px-3 py-3 text-left" aria-expanded={open}>
              <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl font-display text-lg font-bold text-ink-950" style={{ background: color }}>
                {day.day_number}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block truncate text-sm font-medium">{day.theme}</span>
                <span className="block font-mono text-[11px] text-sand-400">
                  {day.date} · {day.stops.length} stop{day.stops.length === 1 ? "" : "s"}
                  {day.route ? ` · ${formatKm(day.route.distance_km)} · ${formatDuration(day.route.duration_min)}` : ""}
                </span>
              </span>
            </button>

            {open && (
              <div className="px-3 pb-3">
                <ol className="space-y-1">
                  {day.stops.map((stop) => {
                    const active = activeStop && activeStop.day === day.day_number && activeStop.order === stop.order;
                    return (
                      <li key={stop.order}>
                        <button
                          onClick={() => onSelectStop(day.day_number, stop.order)}
                          className={`flex w-full items-center gap-3 rounded-xl px-2.5 py-2 text-left text-sm transition ${active ? "bg-white/10" : "hover:bg-white/5"}`}
                        >
                          <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-bold text-ink-950" style={{ background: color }}>
                            {stop.order}
                          </span>
                          <span className="min-w-0 flex-1">
                            <span className="block truncate">{stop.title}</span>
                            <span className="flex items-center gap-1 font-mono text-[11px] text-sand-400">
                              <Clock className="h-3 w-3" />
                              {stop.time_slot}
                              {stop.cost_per_person > 0 ? ` · ~${Math.round(stop.cost_per_person)} pp` : " · free"}
                            </span>
                          </span>
                        </button>
                      </li>
                    );
                  })}
                </ol>
                {day.unmapped > 0 && (
                  <p className="mt-2 rounded-lg bg-saffron-400/5 px-3 py-2 text-xs text-sand-200/80">
                    {day.unmapped} more activit{day.unmapped === 1 ? "y has" : "ies have"} no map location because{" "}
                    {day.unmapped === 1 ? "it" : "they"} did not match a real place.
                  </p>
                )}
                {day.route && day.route.data_quality === "estimate" && (
                  <p className="mt-2 text-xs text-sand-400">Dashed line: straight-line estimate, not a road route.</p>
                )}
              </div>
            )}
          </li>
        );
      })}
    </ul>
  );
}
