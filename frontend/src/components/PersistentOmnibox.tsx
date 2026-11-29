import { useState } from "react";
import { Paperclip, Search, Sparkles, X } from "lucide-react";
import { api } from "../api";
import type { AskResponse, NoteDetail } from "../types";
import { formatDateMDY } from "../utils/dateFormat";
import { MarkdownView } from "./MarkdownView";

interface Props {
  onOpenImports: () => void;
  onOpenNote: (id: string) => void;
  onVaultChanged: () => void;
}

export function PersistentOmnibox({
  onOpenImports,
  onOpenNote,
  onVaultChanged,
}: Props) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState<"ask" | "dump" | null>(null);
  const [answer, setAnswer] = useState<AskResponse | null>(null);
  const [dumpedNote, setDumpedNote] = useState<NoteDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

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
      onVaultChanged();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(null);
    }
  }

  function handleKeyDown(e: React.KeyboardEvent<HTMLInputElement>) {
    if (e.key === "Enter") {
      e.preventDefault();
      if (e.metaKey || e.ctrlKey || e.shiftKey) {
        handleDump();
      } else {
        handleAsk();
      }
    } else if (e.key === "Escape") {
      setAnswer(null);
      setDumpedNote(null);
      setError(null);
    }
  }

  function dismiss() {
    setAnswer(null);
    setDumpedNote(null);
    setError(null);
  }

  return (
    <div className="persistent-omnibox-wrap">
      <div className="persistent-omnibox">
        <Search size={15} color="var(--ink-faint)" style={{ flexShrink: 0 }} />
        <input
          placeholder="Ask Clarity or dump a note... (Enter to ask · ⇧Enter to dump)"
          value={text}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={handleKeyDown}
        />
        <button
          className="paperclip-btn"
          style={{ width: 28, height: 28 }}
          onClick={onOpenImports}
          title="Imports & Settings"
          aria-label="Imports and Settings"
        >
          <Paperclip size={15} />
        </button>
        <button
          className="btn btn-sm btn-primary"
          style={{ borderRadius: 999, padding: "4px 10px" }}
          disabled={!text.trim() || busy !== null}
          onClick={handleAsk}
          title="Ask Clarity"
        >
          {busy === "ask" ? "..." : "Ask"}
        </button>
        <button
          className="btn btn-sm"
          style={{ borderRadius: 999, padding: "4px 10px" }}
          disabled={!text.trim() || busy !== null}
          onClick={handleDump}
          title="Dump & Organize"
        >
          <Sparkles size={12} />
          {busy === "dump" ? "..." : "Dump"}
        </button>
      </div>

      {(answer || dumpedNote || error) && (
        <div className="persistent-result-bar">
          <div className="persistent-result-inner">
            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>
              <span className="row-meta" style={{ textTransform: "uppercase", fontSize: 11, letterSpacing: "0.04em" }}>
                {error
                  ? "Error"
                  : dumpedNote
                    ? "Saved to Vault"
                    : answer?.provider === "offline"
                      ? "Offline Search · Matching Snippets"
                      : `${answer?.provider} Synthesis`}
              </span>
              <button className="btn btn-sm btn-ghost" onClick={dismiss} title="Dismiss">
                <X size={14} />
              </button>
            </div>

            {error && <div style={{ fontSize: 13.5 }}>{error}</div>}

            {dumpedNote && (
              <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", fontSize: 13.5 }}>
                <span>
                  Saved <strong>{dumpedNote.title}</strong> ({dumpedNote.category}) to{" "}
                  <code>~/ClarityVault</code>
                </span>
                <button
                  className="btn btn-sm"
                  onClick={() => {
                    onOpenNote(dumpedNote.id);
                    dismiss();
                  }}
                >
                  Open Note
                </button>
              </div>
            )}

            {answer && (
              <div>
                <MarkdownView content={answer.answer} />
                {answer.citations.length > 0 && (
                  <div className="citations-row" style={{ marginTop: 10, paddingTop: 10 }}>
                    {answer.citations.map((c, idx) => (
                      <button
                        key={c.note_id}
                        className="citation-chip"
                        onClick={() => {
                          onOpenNote(c.note_id);
                          dismiss();
                        }}
                      >
                        <span>[{idx + 1}]</span>
                        <span>{c.title}</span>
                        <span style={{ color: "var(--ink-faint)" }}>{formatDateMDY(c.date)}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
