import { useEffect, useState } from "react";
import { getJob } from "./api";

// Polls a background job until it finishes. Returns the latest job snapshot and any polling error.
export function useJob(jobId, intervalMs = 1500) {
  const [job, setJob] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    if (!jobId) return undefined;
    let cancelled = false;
    let timer = null;

    const tick = async () => {
      try {
        const next = await getJob(jobId);
        if (cancelled) return;
        setJob(next);
        setError(null);
        if (next.status === "running") timer = setTimeout(tick, intervalMs);
      } catch (err) {
        if (cancelled) return;
        setError(err.message);
        timer = setTimeout(tick, intervalMs * 2); // keep trying: the server may just be busy
      }
    };
    tick();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [jobId, intervalMs]);

  return { job, error };
}
