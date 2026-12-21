import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, ArrowRight, Loader2 } from "lucide-react";
import { defaultTripForm, startJob } from "../lib/api";
import { INTEREST_OPTIONS, toTripRequest, validateTripForm } from "../lib/format";

const field = "w-full rounded-xl border border-white/10 bg-ink-950 px-4 py-2.5 text-sm placeholder:text-sand-400/60 focus:border-saffron-400/60 focus:outline-none";
const label = "mb-1.5 block font-mono text-[11px] uppercase tracking-[0.16em] text-sand-400";

export default function PlanTrip() {
  const navigate = useNavigate();
  const [form, setForm] = useState(defaultTripForm);
  const [errors, setErrors] = useState({});
  const [submitting, setSubmitting] = useState(false);
  const [serverError, setServerError] = useState(null);

  const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));
  const toggleInterest = (name) =>
    setForm((f) => ({ ...f, interests: f.interests.includes(name) ? f.interests.filter((i) => i !== name) : [...f.interests, name] }));

  const submit = async (e) => {
    e.preventDefault();
    const found = validateTripForm(form);
    setErrors(found);
    setServerError(null);
    if (Object.keys(found).length) return;
    setSubmitting(true);
    try {
      const { job_id } = await startJob(toTripRequest(form));
      navigate(`/plan/${job_id}`);
    } catch (err) {
      setServerError(err.message);
      setSubmitting(false);
    }
  };

  return (
    <div className="min-h-screen bg-ink-950 px-6 py-10 text-sand-50">
      <div className="mx-auto max-w-3xl">
        <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-sand-400 hover:text-sand-50"><ArrowLeft className="h-3.5 w-3.5" /> Home</Link>
        <h1 className="mt-4 font-display text-5xl font-bold leading-tight">Plan a trip</h1>
        <p className="mt-3 max-w-xl text-sand-200/80">Tell the agents what you want. Leave the destination blank to let them suggest three.</p>

        <form onSubmit={submit} noValidate className="mt-10 space-y-7 rounded-3xl border border-white/10 bg-ink-900/70 p-6 md:p-8">
          <div className="grid gap-5 md:grid-cols-2">
            <div>
              <label className={label} htmlFor="origin">Starting from</label>
              <input id="origin" className={field} value={form.origin} onChange={set("origin")} aria-invalid={!!errors.origin} />
              {errors.origin && <p className="mt-1.5 text-xs text-red-300">{errors.origin}</p>}
            </div>
            <div>
              <label className={label} htmlFor="destination">Destination (optional)</label>
              <input id="destination" className={field} placeholder="Let the agents choose" value={form.destination} onChange={set("destination")} maxLength={100} />
            </div>
            <div>
              <label className={label} htmlFor="start">Start date</label>
              <input id="start" type="date" className={field} value={form.start_date} onChange={set("start_date")} aria-invalid={!!errors.start_date} />
              {errors.start_date && <p className="mt-1.5 text-xs text-red-300">{errors.start_date}</p>}
            </div>
            <div>
              <label className={label} htmlFor="end">End date</label>
              <input id="end" type="date" className={field} value={form.end_date} onChange={set("end_date")} aria-invalid={!!errors.end_date} />
              {errors.end_date && <p className="mt-1.5 text-xs text-red-300">{errors.end_date}</p>}
            </div>
            <div>
              <label className={label} htmlFor="budget">Total budget (INR)</label>
              <input id="budget" type="number" min="1" step="500" className={field} value={form.budget} onChange={set("budget")} aria-invalid={!!errors.budget} />
              {errors.budget && <p className="mt-1.5 text-xs text-red-300">{errors.budget}</p>}
            </div>
            <div>
              <label className={label} htmlFor="travellers">Travellers</label>
              <input id="travellers" type="number" min="1" max="20" className={field} value={form.travellers} onChange={set("travellers")} aria-invalid={!!errors.travellers} />
              {errors.travellers && <p className="mt-1.5 text-xs text-red-300">{errors.travellers}</p>}
            </div>
            <div>
              <label className={label} htmlFor="transport">Getting there</label>
              <select id="transport" className={field} value={form.transport_pref} onChange={set("transport_pref")}>
                <option value="any">Any</option>
                <option value="train or bus">Train or bus</option>
                <option value="flight">Flight</option>
                <option value="car">Car</option>
              </select>
            </div>
            <div>
              <label className={label} htmlFor="stay">Stay</label>
              <select id="stay" className={field} value={form.accommodation_pref} onChange={set("accommodation_pref")}>
                <option value="budget">Budget</option>
                <option value="mid-range">Mid-range</option>
                <option value="comfortable">Comfortable</option>
              </select>
            </div>
          </div>

          <fieldset>
            <legend className={label}>Interests</legend>
            <div className="flex flex-wrap gap-2">
              {INTEREST_OPTIONS.map((name) => {
                const on = form.interests.includes(name);
                return (
                  <button
                    key={name}
                    type="button"
                    aria-pressed={on}
                    onClick={() => toggleInterest(name)}
                    className={`rounded-full border px-3.5 py-1.5 text-xs capitalize transition ${on ? "border-saffron-400/60 bg-saffron-400/10 text-saffron-400" : "border-white/10 text-sand-400 hover:text-sand-50"}`}
                  >
                    {name}
                  </button>
                );
              })}
            </div>
          </fieldset>

          <div>
            <label className={label} htmlFor="special">Anything else? (optional)</label>
            <textarea id="special" rows={2} maxLength={300} className={field} placeholder="e.g. vegetarian food, travelling with an elderly parent" value={form.special_requirements} onChange={set("special_requirements")} />
          </div>

          {serverError && <p role="alert" className="rounded-xl border border-red-400/30 bg-red-400/5 px-4 py-3 text-sm text-red-200">{serverError}</p>}

          <div className="flex flex-col gap-3 border-t border-white/10 pt-6 sm:flex-row sm:items-center sm:justify-between">
            <p className="text-xs text-sand-400">Estimates only. Nothing is booked. Planning takes 1 to 3 minutes.</p>
            <button type="submit" disabled={submitting} className="inline-flex items-center justify-center gap-2 rounded-full bg-saffron-400 px-6 py-3 text-sm font-bold text-ink-950 transition hover:bg-saffron-500 disabled:opacity-60">
              {submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
              {submitting ? "Starting the agents…" : "Start planning"}
              {!submitting && <ArrowRight className="h-4 w-4" />}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
