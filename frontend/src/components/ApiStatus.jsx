import { useEffect, useState } from "react";
import { getHealth } from "../lib/api";

const DOT = {
  checking: "bg-sand-400",
  online: "bg-emerald-400 animate-pulse",
  offline: "bg-red-400",
};

export default function ApiStatus() {
  const [state, setState] = useState({ status: "checking" });

  useEffect(() => {
    getHealth()
      .then((data) => setState({ status: "online", data }))
      .catch(() => setState({ status: "offline" }));
  }, []);

  let text = "Checking backend…";
  if (state.status === "online") {
    text = state.data.gemini_key_loaded
      ? "Backend online · Gemini key loaded"
      : "Backend online · Gemini key missing";
  } else if (state.status === "offline") {
    text = "Backend offline";
  }

  return (
    <div className="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3.5 py-1.5 font-mono text-xs text-sand-200 backdrop-blur">
      <span className={`h-2 w-2 rounded-full ${DOT[state.status]}`} />
      {text}
    </div>
  );
}