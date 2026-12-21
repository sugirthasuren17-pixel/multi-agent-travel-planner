import { money } from "../lib/format";

export default function Itinerary({ days, currency, onAsk }) {
  return (
    <div className="space-y-4">
      {days.map((day) => (
        <article key={day.day_number} className="rounded-2xl border border-white/10 bg-ink-900/70 p-5">
          <header className="flex flex-wrap items-baseline justify-between gap-2">
            <div>
              <p className="font-mono text-[11px] uppercase tracking-wider text-saffron-400">Day {day.day_number} · {day.day_date}</p>
              <h3 className="font-display text-xl font-bold">{day.theme}</h3>
            </div>
            <p className="text-xs text-sand-400">{day.weather_note}</p>
          </header>
          <ul className="mt-4 divide-y divide-white/5">
            {day.activities.map((a, i) => (
              <li key={`${a.title}-${i}`} className="flex items-start gap-4 py-3">
                <span className="w-20 shrink-0 font-mono text-[11px] uppercase tracking-wider text-sand-400">{a.time_slot}</span>
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium">{a.title}</p>
                  <p className="mt-0.5 text-xs text-sand-400">
                    {a.duration_hours} h · {a.indoor ? "indoor" : "outdoor"}
                    {a.travel_minutes_from_previous > 0 && ` · ${a.travel_minutes_from_previous} min travel${a.travel_source?.startsWith("computed") ? " (from map)" : ""}`}
                    {a.place_name && " · real place"}
                  </p>
                </div>
                <span className="shrink-0 font-mono text-xs text-sand-200">{a.cost_per_person > 0 ? money(a.cost_per_person, currency) : "free"}</span>
              </li>
            ))}
          </ul>
          <footer className="mt-3 flex flex-wrap items-center justify-between gap-2 border-t border-white/5 pt-3 text-xs text-sand-400">
            <span>Food {money(day.food_cost_per_person, currency)} pp · local transport {money(day.local_transport_cost_total, currency)}</span>
            {onAsk && (
              <button onClick={() => onAsk(`change day ${day.day_number} to be more relaxed`)} className="rounded-full border border-white/10 px-3 py-1 text-sand-200 hover:border-white/30">
                Ask to change this day
              </button>
            )}
          </footer>
        </article>
      ))}
    </div>
  );
}
