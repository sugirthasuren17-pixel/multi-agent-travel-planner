import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Copy, FileText, Loader2, Pencil, Trash2 } from "lucide-react";
import { deleteTrip, downloadPdf, duplicateTrip, listTrips, renameTrip } from "../lib/api";
import { money, STATUS_LABEL } from "../lib/format";

const btn = "inline-flex items-center gap-1.5 rounded-full border border-white/10 px-3 py-1.5 text-xs text-sand-200 transition hover:border-white/30 disabled:opacity-40";

function formatUpdated(iso) {
  return new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
}

export default function MyTrips() {
  const [trips, setTrips] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [editing, setEditing] = useState(null); // { id, title }
  const [downloadingId, setDownloadingId] = useState(null);

  const load = useCallback(async () => {
    try {
      const result = await listTrips();
      setTrips(result.trips);
      setError(null);
    } catch (err) {
      setError(err.message);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const saveTitle = async () => {
    const title = editing.title.trim();
    if (!title) return;
    try {
      await renameTrip(editing.id, title);
      setEditing(null);
      setNotice("Trip renamed.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  const copy = async (trip) => {
    try {
      await duplicateTrip(trip.plan_id);
      setNotice(`Copied "${trip.title}".`);
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  const remove = async (trip) => {
    if (!window.confirm(`Delete "${trip.title}"? Its chat history is deleted too. This cannot be undone.`)) return;
    try {
      await deleteTrip(trip.plan_id);
      setNotice(`Deleted "${trip.title}".`);
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDownloadPdf = async (trip) => {
    setDownloadingId(trip.plan_id);
    setError(null);
    try {
      await downloadPdf(trip.plan_id, trip.title);
      setNotice(`Downloaded PDF for "${trip.title}".`);
    } catch (err) {
      setError(err.message);
    } finally {
      setDownloadingId(null);
    }
  };

  return (
    <div className="min-h-screen bg-ink-950 px-6 py-10 text-sand-50">
      <div className="mx-auto max-w-4xl">
        <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-sand-400 hover:text-sand-50"><ArrowLeft className="h-3.5 w-3.5" /> Home</Link>
        <div className="mt-4 flex flex-wrap items-end justify-between gap-4">
          <h1 className="font-display text-5xl font-bold">My trips</h1>
          <Link to="/plan" className="rounded-full bg-saffron-400 px-5 py-2.5 text-sm font-bold text-ink-950 hover:bg-saffron-500">Plan a new trip</Link>
        </div>
        <p className="mt-3 text-sm text-sand-200/80">Saved trips stay here after restarts. Estimates only, nothing is booked.</p>

        {notice && <p role="status" className="mt-6 rounded-xl border border-emerald-400/30 bg-emerald-400/5 px-4 py-2.5 text-sm text-emerald-200">{notice}</p>}
        {error && <p role="alert" className="mt-6 rounded-xl border border-red-400/30 bg-red-400/5 px-4 py-2.5 text-sm text-red-200">{error}</p>}

        {trips === null && !error && (
          <div className="mt-12 flex justify-center text-sand-400"><Loader2 className="h-5 w-5 animate-spin" /></div>
        )}

        {trips && trips.length === 0 && (
          <div className="mt-12 rounded-2xl border border-dashed border-white/15 p-10 text-center">
            <p className="font-display text-2xl">No saved trips yet</p>
            <p className="mt-2 text-sm text-sand-400">Plan one and it will appear here.</p>
            <Link to="/plan" className="mt-5 inline-block text-sm text-saffron-400 underline">Start planning</Link>
          </div>
        )}

        <ul className="mt-8 space-y-4">
          {(trips ?? []).map((trip) => {
            const isEditing = editing?.id === trip.plan_id;
            const isDownloading = downloadingId === trip.plan_id;
            return (
              <li key={trip.plan_id} className="rounded-2xl border border-white/10 bg-ink-900/70 p-5" data-testid="trip-card">
                <div className="flex flex-wrap items-start justify-between gap-4">
                  <div className="min-w-0 flex-1">
                    {isEditing ? (
                      <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); saveTitle(); }}>
                        <input
                          aria-label="New title"
                          autoFocus
                          maxLength={120}
                          value={editing.title}
                          onChange={(e) => setEditing({ ...editing, title: e.target.value })}
                          className="min-w-0 flex-1 rounded-xl border border-white/10 bg-ink-950 px-3 py-1.5 text-sm focus:border-saffron-400/60 focus:outline-none"
                        />
                        <button type="submit" className={btn}>Save title</button>
                        <button type="button" className={btn} onClick={() => setEditing(null)}>Cancel</button>
                      </form>
                    ) : (
                      <h2 className="truncate font-display text-2xl font-bold">{trip.title}</h2>
                    )}
                    <p className="mt-1.5 font-mono text-[11px] uppercase tracking-wider text-sand-400">
                      {trip.start_date} to {trip.end_date} · budget {money(trip.budget, trip.currency)} · {STATUS_LABEL[trip.final_status] ?? trip.final_status}
                    </p>
                    <p className="mt-1 text-xs text-sand-400">Last changed {formatUpdated(trip.updated_at)}</p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <Link to={`/trips/${trip.plan_id}`} className="rounded-full bg-saffron-400 px-4 py-1.5 text-xs font-bold text-ink-950">Open</Link>
                    <button type="button" className={btn} aria-label={`Rename ${trip.title}`} onClick={() => setEditing({ id: trip.plan_id, title: trip.title })}>
                      <Pencil className="h-3.5 w-3.5" /> Rename
                    </button>
                    <button type="button" className={btn} aria-label={`Copy ${trip.title}`} onClick={() => copy(trip)}>
                      <Copy className="h-3.5 w-3.5" /> Copy
                    </button>
                    <button
                      type="button"
                      disabled={isDownloading}
                      onClick={() => handleDownloadPdf(trip)}
                      className={btn}
                      aria-label={`Download PDF of ${trip.title}`}
                    >
                      {isDownloading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileText className="h-3.5 w-3.5" />} PDF
                    </button>
                    <button type="button" className={`${btn} hover:border-red-400/50 hover:text-red-200`} aria-label={`Delete ${trip.title}`} onClick={() => remove(trip)}>
                      <Trash2 className="h-3.5 w-3.5" /> Delete
                    </button>
                  </div>
                </div>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}