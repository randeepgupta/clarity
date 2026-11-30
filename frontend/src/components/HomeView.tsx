import { useRef, useState } from "react";
import { Paperclip, Search, Sparkles } from "lucide-react";
import { api } from "../api";
import type { AskResponse, NoteDetail } from "../types";
import { formatDateMDY } from "../utils/dateFormat";
import { MarkdownView } from "./MarkdownView";

interface Props {
  onOpenImports: () => void;
  onOpenNote: (id: string) => void;
  onGoToday: () => void;
  onVaultChanged: () => void;
}

export function HomeView({
  onOpenImports,
  onOpenNote,
  onGoToday,
  onVaultChanged,
}: Props) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState<"ask" | "dump" | null>(null);
  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [dumpedNote, setDumpedNote] = useState<NoteDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  function autoResize(el: HTMLTextAreaElement) {
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 220)}px`;
  }

  async function handleAsk() {
    if (!text.trim() || busy) return;
    setBusy("ask");
    setError(null);
    setDumpedNote(null);
    try {
      const res = await api.ask(text.trim());
      setAnswer(res);
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  async function handleDump() {
    if (!text.trim() || busy) return;
    setBusy("dump");
    setError(null);
    setAnswer(null);
    try {
      const note = await api.dump(text.trim(), "inbox");
      setDumpedNote(note);
      setText("");
      if (textareaRef.current) textareaRef.current.style.height = "auto";
      onVaultChanged();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLTextAreaElement>) {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      if (e.shiftKey) {
        handleDump();
      } else {
        handleAsk();
      }
    }
  }

  const hasResult = Boolean(answer || dumpedNote);

  return (
    <main className={`home-shell ${hasResult ? "has-result" : ""}`}>
      <h1 className="home-wordmark">Clarity</h1>
      <p className="home-tagline">Local-first Markdown · Offline by default</p>

      <div className="omnibox-wrap">
        <div className="omnibox">
          <textarea
            ref={textareaRef}
            rows={1}
            placeholder="Ask your vault anything, or paste notes to dump & organize..."
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              autoResize(e.target);
            }}
            onKeyDown={handleKeyDown}
          />
          <button
            className="paperclip-btn"
            onClick={onOpenImports}
            title="Imports & Settings (Granola, Supernote, Gemini, AI)"
            aria-label="Imports and Settings"
          >
            <Paperclip size={18} />
          </button>
        </div>

        <div className="omnibox-actions">
          <button
            className="btn btn-primary"
            disabled={!text.trim() || busy !== null}
            onClick={handleAsk}
          >
            <Search size={15} />
            {busy === "ask" ? "Searching..." : "Ask Clarity"}
          </button>
          <button
            className="btn"
            disabled={!text.trim() || busy !== null}
            onClick={handleDump}
          >
            <Sparkles size={15} />
            {busy === "dump" ? "Organizing..." : "Dump & Organize"}
          </button>
        </div>

        {error && <div className="notice-box">{error}</div>}

        {dumpedNote && (
          <div className="home-status">
            <span>
              Saved <strong>{dumpedNote.title}</strong> ({dumpedNote.category}) to{" "}
              <code>~/ClarityVault</code>
            </span>
            <button className="btn btn-sm" onClick={() => onOpenNote(dumpedNote.id)}>
              Open Note
            </button>
            <button className="btn btn-sm btn-ghost" onClick={onGoToday}>
              Review in Today
            </button>
          </div>
        )}
      </div>

      {answer && (
        <section className="answer-card">
          <div className="answer-header">
            <span>
              {answer.provider === "offline"
                ? "Offline Search · Matching Snippets"
                : answer.provider === "gemini"
                  ? "Gemini Synthesis"
                  : "Ollama Synthesis"}
            </span>
            <span>{answer.provider}</span>
          </div>
          <div className="answer-body">
            <MarkdownView content={answer.answer} />
          </div>
          {answer.citations.length > 0 && (
            <div className="citations-row">
              {answer.citations.map((c, idx) => (
                <button
                  key={c.note_id}
                  className="citation-chip"
                  onClick={() => onOpenNote(c.note_id)}
                >
                  <span>[{idx + 1}]</span>
                  <span>{c.title}</span>
                  <span style={{ color: "var(--ink-faint)" }}>{formatDateMDY(c.date)}</span>
                </button>
              ))}
            </div>
          )}
        </section>
      )}
    </main>
  );
}
