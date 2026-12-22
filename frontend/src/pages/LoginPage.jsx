import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { ArrowLeft, Loader2 } from "lucide-react";
import { login, register } from "../lib/api";
import { validateCredentials } from "../lib/auth";

const field = "w-full rounded-xl border border-white/10 bg-ink-950 px-4 py-2.5 text-sm placeholder:text-sand-400/60 focus:border-saffron-400/60 focus:outline-none";

export default function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const [mode, setMode] = useState("signin");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    const problem = validateCredentials(email, password, mode === "signin" ? "signin" : "register");
    setError(problem);
    if (problem) return;
    setBusy(true);
    try {
      if (mode === "signin") await login(email, password);
      else await register(email, password);
      navigate(location.state?.from ?? "/trips", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-ink-950 px-6 py-10 text-sand-50">
      <div className="w-full max-w-md">
        <Link to="/" className="inline-flex items-center gap-1.5 text-xs text-sand-400 hover:text-sand-50"><ArrowLeft className="h-3.5 w-3.5" /> Home</Link>
        <h1 className="mt-4 font-display text-4xl font-bold">{mode === "signin" ? "Sign in" : "Create an account"}</h1>
        <p className="mt-2 text-sm text-sand-200/80">Your trips are private to your account.</p>

        <div className="mt-6 flex gap-2" role="tablist" aria-label="Account">
          {[["signin", "Sign in"], ["register", "Create account"]].map(([key, label]) => (
            <button key={key} role="tab" aria-selected={mode === key} onClick={() => { setMode(key); setError(null); }}
              className={`rounded-full px-4 py-2 text-xs ${mode === key ? "bg-saffron-400 font-bold text-ink-950" : "border border-white/10 text-sand-200"}`}>
              {label}
            </button>
          ))}
        </div>

        <form onSubmit={submit} noValidate className="mt-6 space-y-5 rounded-3xl border border-white/10 bg-ink-900/70 p-6">
          <div>
            <label htmlFor="email" className="mb-1.5 block font-mono text-[11px] uppercase tracking-[0.16em] text-sand-400">Email</label>
            <input id="email" type="email" autoComplete="email" className={field} value={email} onChange={(e) => setEmail(e.target.value)} />
          </div>
          <div>
            <label htmlFor="password" className="mb-1.5 block font-mono text-[11px] uppercase tracking-[0.16em] text-sand-400">Password</label>
            <input id="password" type="password" autoComplete={mode === "signin" ? "current-password" : "new-password"} className={field} value={password} onChange={(e) => setPassword(e.target.value)} />
            {mode === "register" && <p className="mt-1.5 text-xs text-sand-400">At least 8 characters.</p>}
          </div>
          {error && <p role="alert" className="rounded-xl border border-red-400/30 bg-red-400/5 px-4 py-3 text-sm text-red-200">{error}</p>}
          <button type="submit" disabled={busy} className="inline-flex w-full items-center justify-center gap-2 rounded-full bg-saffron-400 px-6 py-3 text-sm font-bold text-ink-950 disabled:opacity-60">
            {busy && <Loader2 className="h-4 w-4 animate-spin" />}
            {mode === "signin" ? "Sign in" : "Create account"}
          </button>
        </form>
      </div>
    </div>
  );
}
