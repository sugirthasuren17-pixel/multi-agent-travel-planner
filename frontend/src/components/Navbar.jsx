import { Compass } from "lucide-react";

export default function Navbar() {
  return (
    <header className="relative z-10 mx-auto flex max-w-7xl items-center justify-between px-6 py-6">
      <div className="flex items-center gap-2.5">
        <Compass className="h-6 w-6 text-saffron-400" strokeWidth={1.5} />
        <span className="font-display text-xl font-bold tracking-tight">Wayfinder</span>
      </div>
      <nav className="hidden gap-8 text-sm text-sand-400 md:flex">
        <a href="#agents" className="transition hover:text-sand-50">Agents</a>
        <a href="#agents" className="transition hover:text-sand-50">How it works</a>
        <a href="#agents" className="transition hover:text-sand-50">Trips</a>
      </nav>
    </header>
  );
}