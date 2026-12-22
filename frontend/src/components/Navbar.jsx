import { Link, useNavigate } from "react-router-dom";
import { Compass } from "lucide-react";
import { clearToken, isSignedIn } from "../lib/auth";

export default function Navbar() {
  const navigate = useNavigate();
  const signedIn = isSignedIn();
  return (
    <header className="relative z-10 mx-auto flex max-w-7xl items-center justify-between px-6 py-6">
      <Link to="/" className="flex items-center gap-2.5">
        <Compass className="h-6 w-6 text-saffron-400" strokeWidth={1.5} />
        <span className="font-display text-xl font-bold tracking-tight">Wayfinder</span>
      </Link>
      <nav className="hidden items-center gap-8 text-sm text-sand-400 md:flex">
        <a href="/#agents" className="transition hover:text-sand-50">Agents</a>
        <Link to="/plan" className="transition hover:text-sand-50">Plan a trip</Link>
        <Link to="/trips" className="transition hover:text-sand-50">My trips</Link>
        <Link to="/map" className="transition hover:text-sand-50">Trip map</Link>
        {signedIn ? (
          <button onClick={() => { clearToken(); navigate("/"); }} className="rounded-full border border-white/15 px-4 py-1.5 text-sand-200 transition hover:border-white/40">
            Sign out
          </button>
        ) : (
          <Link to="/login" className="rounded-full border border-white/15 px-4 py-1.5 text-sand-200 transition hover:border-white/40">Sign in</Link>
        )}
      </nav>
    </header>
  );
}
