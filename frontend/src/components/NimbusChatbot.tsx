import { useEffect, useRef, useState, type FormEvent } from "react";
import { Send, X } from "lucide-react";
import { api } from "../services/api";
import { NimbusMark } from "./Brand";

interface Message {
  id: string;
  role: "user" | "assistant";
  text: string;
  suggestions?: string[];
}

const INITIAL_SUGGESTIONS = [
  "Show my spend summary",
  "Any savings recommendations?",
  "What is my forecast?",
  "List my cloud accounts",
];

export function NimbusChatbot() {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [messages, setMessages] = useState<Message[]>([
    {
      id: "welcome",
      role: "assistant",
      text: "Ask me about your connected cloud accounts, billing, resources, forecasts, recommendations, or saved reports. All answers come directly from your workspace database.",
      suggestions: INITIAL_SUGGESTIONS,
    },
  ]);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (open) endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, open]);

  const sendMessage = async (raw: string) => {
    const text = raw.trim();
    if (!text || busy) return;
    setInput("");
    const userMsg: Message = {
      id: `u-${Date.now()}`,
      role: "user",
      text,
    };
    setMessages((prev) => [...prev, userMsg]);
    setBusy(true);
    try {
      const res = await api.chatAssistant(text);
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          text: res.reply,
          suggestions: res.suggestions,
        },
      ]);
    } catch (e) {
      setMessages((prev) => [
        ...prev,
        {
          id: `e-${Date.now()}`,
          role: "assistant",
          text: (e as Error).message || "Unable to query workspace data right now.",
        },
      ]);
    } finally {
      setBusy(false);
    }
  };

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendMessage(input);
  };

  return (
    <div className="fixed bottom-6 right-6 z-50 flex flex-col items-end gap-3">
      {open && (
        <section
          aria-label="Nimbus data assistant"
          className="flex h-[480px] max-h-[75vh] w-[min(380px,calc(100vw-2rem))] flex-col overflow-hidden rounded-3xl border border-[#E5E5E2] bg-white shadow-[0_20px_50px_rgba(20,19,18,0.16)]"
        >
          {/* Header */}
          <div className="flex items-center justify-between border-b border-[#E5E5E2] bg-[#FBF9F6] px-4 py-3">
            <div className="flex items-center gap-2.5">
              <NimbusMark size={28} />
              <div>
                <div className="text-sm font-semibold leading-none text-[#141312]">
                  Nimbus Assistant
                </div>
                <div className="mt-1 text-[11px] text-[#6E6A65]">
                  Workspace database only
                </div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label="Close assistant"
              className="flex h-8 w-8 items-center justify-center rounded-full text-[#5E5A55] transition-colors hover:bg-[#EAE4DC] hover:text-[#141312]"
            >
              <X className="h-4 w-4" strokeWidth={1.85} />
            </button>
          </div>

          {/* Messages */}
          <div className="flex-1 space-y-3 overflow-y-auto px-4 py-4 text-[13px] leading-relaxed">
            {messages.map((m) => (
              <div
                key={m.id}
                className={`flex flex-col ${
                  m.role === "user" ? "items-end" : "items-start"
                }`}
              >
                <div
                  className={`max-w-[88%] whitespace-pre-line rounded-2xl px-3.5 py-2.5 ${
                    m.role === "user"
                      ? "bg-[#141312] text-[#FBF9F6]"
                      : "border border-[#E8E2DA] bg-[#F6F6F4] text-[#141312]"
                  }`}
                >
                  {m.text}
                </div>
                {m.role === "assistant" &&
                  m.suggestions &&
                  m.id === messages[messages.length - 1]?.id && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {m.suggestions.map((s) => (
                        <button
                          key={s}
                          type="button"
                          disabled={busy}
                          onClick={() => void sendMessage(s)}
                          className="rounded-full border border-[#D8D1C8] bg-white px-2.5 py-1 text-[11px] font-medium text-[#141312] transition-colors hover:border-[#141312] hover:bg-[#FBF9F6]"
                        >
                          {s}
                        </button>
                      ))}
                    </div>
                  )}
              </div>
            ))}
            {busy && (
              <div className="text-xs text-[#6E6A65]">Querying workspace data…</div>
            )}
            <div ref={endRef} />
          </div>

          {/* Input */}
          <form
            onSubmit={handleSubmit}
            className="flex items-center gap-2 border-t border-[#E5E5E2] bg-white px-3 py-2.5"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask about spend, agents, forecast…"
              maxLength={500}
              disabled={busy}
              className="flex-1 rounded-full border border-[#D4D4D0] bg-[#F6F6F4] px-3.5 py-2 text-xs text-[#141312] placeholder:text-[#8C8680] focus:border-[#141312] focus:bg-white focus:outline-none"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              aria-label="Send question"
              className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#141312] text-[#FBF9F6] transition-colors hover:bg-[#2A2826] disabled:opacity-40"
            >
              <Send className="h-3.5 w-3.5" strokeWidth={1.85} />
            </button>
          </form>
        </section>
      )}

      {/* Glossy Border Floating Launcher + Label Tag */}
      <div className="flex items-center gap-2.5">
        {!open && (
          <button
            type="button"
            onClick={() => setOpen(true)}
            aria-label="Open Nimbus Chatbot"
            className="rounded-full p-[1.5px] shadow-[0_10px_24px_rgba(20,19,18,0.18)] transition-transform hover:scale-[1.03] focus-visible:outline-none"
            style={{
              background:
                "linear-gradient(135deg, rgba(255,255,255,0.95) 0%, #B89A7E 42%, #141312 75%, rgba(255,255,255,0.85) 100%)",
            }}
          >
            <span className="flex items-center rounded-full bg-[#141312] px-4 py-2 text-[12px] font-semibold tracking-[0.04em] text-[#FBF9F6] ring-1 ring-inset ring-white/15">
              Nimbus Chatbot
            </span>
          </button>
        )}

        <button
          type="button"
          onClick={() => setOpen((prev) => !prev)}
          aria-label={open ? "Close Nimbus assistant" : "Open Nimbus assistant"}
          title="Nimbus Chatbot"
          className="group relative flex h-14 w-14 shrink-0 items-center justify-center rounded-full p-[2.5px] shadow-[0_12px_28px_rgba(20,19,18,0.28)] transition-transform hover:scale-105 focus-visible:outline-none"
          style={{
            background:
              "linear-gradient(135deg, rgba(255,255,255,0.95) 0%, #B89A7E 38%, #141312 68%, rgba(255,255,255,0.85) 100%)",
          }}
        >
          <span className="flex h-full w-full items-center justify-center rounded-full bg-[#141312] ring-1 ring-inset ring-white/20">
            {open ? (
              <X className="h-5 w-5 text-white" strokeWidth={1.9} />
            ) : (
              <NimbusMark size={38} />
            )}
          </span>
        </button>
      </div>
    </div>
  );
}
