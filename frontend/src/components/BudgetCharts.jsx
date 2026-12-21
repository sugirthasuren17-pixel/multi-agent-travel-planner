import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { money } from "../lib/format";

const SLICES = [
  ["transport", "Transport", "#ffb347"],
  ["accommodation", "Stay", "#3dd6c6"],
  ["food", "Food", "#ff6b6b"],
  ["activities", "Activities", "#a78bfa"],
  ["local_transport", "Local travel", "#7ee787"],
  ["miscellaneous", "Margin", "#60a5fa"],
];

const tooltipStyle = { background: "#111a2e", border: "1px solid rgba(255,255,255,0.12)", borderRadius: 10, color: "#faf5eb", fontSize: 12 };

export default function BudgetCharts({ budget }) {
  const currency = budget.currency;
  const slices = SLICES.map(([key, label, color]) => ({ key, name: label, value: Math.max(0, budget[key] || 0), color }))
    .filter((s) => s.value > 0);
  const spent = Math.min(budget.total_estimated, budget.total_budget);
  const used = budget.total_budget ? Math.min(100, (budget.total_estimated / budget.total_budget) * 100) : 0;

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <section className="rounded-2xl border border-white/10 bg-ink-900/70 p-5">
        <h3 className="font-mono text-[11px] uppercase tracking-[0.18em] text-sand-400">Where the money goes</h3>
        <div className="mt-3 grid items-center gap-4 sm:grid-cols-2">
          <div className="h-48">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie data={slices} dataKey="value" nameKey="name" innerRadius="58%" outerRadius="92%" paddingAngle={2} stroke="none">
                  {slices.map((s) => <Cell key={s.key} fill={s.color} />)}
                </Pie>
                <Tooltip contentStyle={tooltipStyle} formatter={(v) => money(v, currency)} />
              </PieChart>
            </ResponsiveContainer>
          </div>
          <ul className="space-y-1.5 text-xs">
            {slices.map((s) => (
              <li key={s.key} className="flex items-center justify-between gap-3">
                <span className="flex items-center gap-2 text-sand-200"><span className="h-2 w-2 rounded-full" style={{ background: s.color }} />{s.name}</span>
                <span className="font-mono text-sand-400">{money(s.value, currency)}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <section className="rounded-2xl border border-white/10 bg-ink-900/70 p-5">
        <h3 className="font-mono text-[11px] uppercase tracking-[0.18em] text-sand-400">Budget used</h3>
        <p className="mt-3 font-display text-3xl font-bold">
          {money(budget.total_estimated, currency)}
          <span className="text-base font-normal text-sand-400"> of {money(budget.total_budget, currency)}</span>
        </p>
        <div className="mt-4 h-3 overflow-hidden rounded-full bg-ink-700" role="progressbar" aria-valuenow={Math.round(used)} aria-valuemin={0} aria-valuemax={100}>
          <div
            className={`h-full rounded-full transition-all ${budget.over_budget ? "bg-red-400" : "bg-saffron-400"}`}
            style={{ width: `${used}%` }}
          />
        </div>
        <p className={`mt-2 text-sm ${budget.over_budget ? "text-red-300" : "text-emerald-300"}`}>
          {budget.over_budget
            ? `Over budget by ${money(budget.total_estimated - budget.total_budget, currency)}`
            : `${money(budget.remaining, currency)} remaining (estimate)`}
        </p>
        <p className="mt-1 text-xs text-sand-400">Spent so far in estimates: {money(spent, currency)}</p>

        {budget.daily_costs?.length > 0 && (
          <div className="mt-5 h-36">
            <p className="mb-1 font-mono text-[10px] uppercase tracking-wider text-sand-400">Cost per day</p>
            <ResponsiveContainer width="100%" height="85%">
              <BarChart data={budget.daily_costs.map((d) => ({ day: `D${d.day_number}`, total: d.total }))}>
                <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis dataKey="day" stroke="#b9a888" fontSize={11} tickLine={false} axisLine={false} />
                <YAxis hide />
                <Tooltip contentStyle={tooltipStyle} formatter={(v) => money(v, currency)} cursor={{ fill: "rgba(255,255,255,0.04)" }} />
                <Bar dataKey="total" fill="#ffb347" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>

      <section className="rounded-2xl border border-white/10 bg-ink-900/70 p-5 lg:col-span-2">
        <h3 className="font-mono text-[11px] uppercase tracking-[0.18em] text-sand-400">Price scenarios for this itinerary (estimates)</h3>
        <div className="mt-3 grid gap-3 md:grid-cols-3">
          {budget.alternatives.map((s) => (
            <div key={s.label} className={`rounded-xl border p-4 ${s.fits_budget ? "border-emerald-400/30" : "border-red-400/30"}`}>
              <p className="font-display text-lg font-bold">{s.label}</p>
              <p className="mt-1 text-xs text-sand-400">{s.transport_mode} + {s.stay_type}</p>
              <p className="mt-3 font-mono text-sm">{money(s.total_estimated, currency)}</p>
              <p className={`mt-1 text-xs ${s.fits_budget ? "text-emerald-300" : "text-red-300"}`}>
                {s.fits_budget ? "Fits your budget" : "Over your budget"}
                {s.difference_vs_selected !== 0 && ` · ${s.difference_vs_selected > 0 ? "+" : ""}${money(s.difference_vs_selected, currency)} vs plan`}
              </p>
            </div>
          ))}
        </div>
        {budget.what_if?.length > 0 && (
          <ul className="mt-4 space-y-1 text-xs text-sand-200/80">
            {budget.what_if.map((line) => <li key={line}>• {line}</li>)}
          </ul>
        )}
      </section>
    </div>
  );
}
