import { useEffect, useRef, useState } from "react";
import { Send, Undo2, Loader2 } from "lucide-react";
import { getChat, sendChat } from "../lib/api";

const SUGGESTIONS = ["Why this stay?", "Compare destinations", "Make it cheaper", "Will it rain?"];

export default function ChatPanel({ planId, onChanged }) {
  const [messages, setMessages] = useState([]);
  const [canUndo, setCanUndo] = useState(false);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    getChat(planId)
      .then((h) => {
        setMessages(h.messages);
        setCanUndo(h.can_undo);
      })
      .catch(() => {});
  }, [planId]);

  useEffect(() => {
    endRef.current?.scrollIntoView?.({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  const send = async (message) => {
    const clean = message.trim();
    if (!clean || busy) return;
    setBusy(true);
    setText("");
    setMessages((m) => [...m, { role: "user", text: clean }]);
    try {
      const reply = await sendChat(planId, clean);
      setMessages((m) => [...m, { role: "assistant", text: reply.reply, action: reply.action }]);
      setCanUndo(reply.can_undo);
      if (reply.changed) onChanged?.();
    } catch (err) {
      setMessages((m) => [...m, { role: "assistant", text: err.message, action: "error" }]);
    } finally {
      setBusy(false);
    }
  };

  const undo = () => send("undo");

  return (
    <section className="flex h-full min-h-[460px] flex-col rounded-2xl border border-white/10 bg-ink-900/80" aria-label="Trip assistant">
      <header className="flex items-center justify-between border-b border-white/10 px-4 py-3">
        <div>
          <h2 className="font-display text-lg font-bold">Trip assistant</h2>
          <p className="text-[11px] text-sand-400">Ask questions or change the plan in plain words.</p>
        </div>
        {canUndo && (
          <button onClick={undo} disabled={busy} className="inline-flex items-center gap-1.5 rounded-full border border-white/10 px-3 py-1.5 text-xs text-sand-200 hover:border-white/30 disabled:opacity-40">
            <Undo2 className="h-3.5 w-3.5" /> Undo
          </button>
        )}
      </header>

      <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4" aria-live="polite">
        {messages.length === 0 && <p className="text-xs text-sand-400">Try one of the suggestions below, or type your own question.</p>}
        {messages.map((m, i) => (
          <div key={i} className={`max-w-[92%] whitespace-pre-line rounded-2xl px-3.5 py-2.5 text-sm leading-relaxed ${
            m.role === "user" ? "ml-auto bg-saffron-400 text-ink-950" : m.action === "error" ? "bg-red-400/10 text-red-200" : "bg-white/5 text-sand-50"
          }`}>
            {m.text}
          </div>
        ))}
        {busy && (
          <div className="flex items-center gap-2 text-xs text-sand-400">
            <Loader2 className="h-3.5 w-3.5 animate-spin" /> Thinking…
          </div>
        )}
        <div ref={endRef} />
      </div>

      <div className="space-y-3 border-t border-white/10 p-4">
        <div className="flex flex-wrap gap-2">
          {SUGGESTIONS.map((s) => (
            <button key={s} onClick={() => send(s)} disabled={busy} className="rounded-full border border-white/10 px-3 py-1 text-xs text-sand-200 transition hover:border-white/30 disabled:opacity-40">
              {s}
            </button>
          ))}
        </div>
        <form
          className="flex gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            send(text);
          }}
        >
          <input
            value={text}
            onChange={(e) => setText(e.target.value)}
            maxLength={500}
            placeholder="e.g. make day 2 more relaxed"
            aria-label="Message to the trip assistant"
            className="min-w-0 flex-1 rounded-full border border-white/10 bg-ink-950 px-4 py-2 text-sm placeholder:text-sand-400/60 focus:border-saffron-400/60 focus:outline-none"
          />
          <button type="submit" disabled={busy || !text.trim()} aria-label="Send" className="grid h-10 w-10 place-items-center rounded-full bg-saffron-400 text-ink-950 disabled:opacity-40">
            <Send className="h-4 w-4" />
          </button>
        </form>
      </div>
    </section>
  );
}
