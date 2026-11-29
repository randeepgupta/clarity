import { useEffect, useState } from "react";
import { Check, Copy, Sparkles } from "lucide-react";
import { api } from "../api";
import type { DigestData, PrepBriefData } from "../types";
import { formatDateMDY } from "../utils/dateFormat";
import { MarkdownView } from "./MarkdownView";

interface Props {
  refreshKey: number;
  onOpenNote: (id: string) => void;
}

export function DigestView({ refreshKey, onOpenNote }: Props) {
  const [days, setDays] = useState(7);
  const [digest, setDigest] = useState<DigestData | null>(null);
  const [topic, setTopic] = useState("");
  const [brief, setBrief] = useState<PrepBriefData | null>(null);
  const [loadingBrief, setLoadingBrief] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    api.getDigest(days).then(setDigest);
  }, [days, refreshKey]);

  async function handleGenerateBrief(targetTopic?: string) {
    const t = (targetTopic ?? topic).trim();
    if (!t) return;
    setTopic(t);
    setLoadingBrief(true);
    try {
      const res = await api.generatePrepBrief(t);
      setBrief(res);
    } finally {
      setLoadingBrief(false);
    }
  }

  function handleCopyBrief() {
    if (!brief) return;
    navigator.clipboard.writeText(brief.brief_markdown);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  }

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Digest</h1>
          <p className="page-sub">Weekly synthesis & 1-click meeting prep briefs</p>
        </div>
        <div className="filter-pills">
          {[7, 14, 30].map((d) => (
            <button
              key={d}
              className={`filter-pill ${days === d ? "active" : ""}`}
              onClick={() => setDays(d)}
            >
              {d}d
            </button>
          ))}
        </div>
      </div>

      {/* 1-Click Meeting Prep Brief */}
      <section className="section-block">
        <div className="section-label">
          <span>1-Click Meeting Prep Brief</span>
        </div>
        <div className="list-card" style={{ padding: 16 }}>
          <form
            style={{ display: "flex", gap: 10, flexWrap: "wrap" }}
            onSubmit={(e) => {
              e.preventDefault();
              handleGenerateBrief();
            }}
          >
            <input
              className="search-input"
              style={{ flex: 1, minWidth: 220 }}
              placeholder="Enter a topic, project, or recurring meeting..."
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
            />
            <button
              type="submit"
              className="btn btn-primary"
              disabled={!topic.trim() || loadingBrief}
            >
              <Sparkles size={14} />
              {loadingBrief ? "Generating..." : "Generate Brief"}
            </button>
          </form>

          {digest && digest.suggested_topics.length > 0 && (
            <div style={{ display: "flex", flexWrap: "wrap", gap: 6, marginTop: 12 }}>
              {digest.suggested_topics.map((t) => (
                <button
                  key={t}
                  className="citation-chip"
                  onClick={() => handleGenerateBrief(t)}
                >
                  {t}
                </button>
              ))}
            </div>
          )}

          {brief && (
            <div style={{ marginTop: 18, paddingTop: 16, borderTop: "1px solid var(--border)" }}>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: 10,
                }}
              >
                <span className="row-meta">
                  Prep Brief · {brief.provider}
                </span>
                <button className="btn btn-sm" onClick={handleCopyBrief}>
                  {copied ? <Check size={13} /> : <Copy size={13} />}
                  {copied ? "Copied" : "Copy Markdown"}
                </button>
              </div>
              <MarkdownView content={brief.brief_markdown} />
              {brief.sources.length > 0 && (
                <div className="citations-row">
                  {brief.sources.map((s) => (
                    <button
                      key={s.note_id}
                      className="citation-chip"
                      onClick={() => onOpenNote(s.note_id)}
                    >
                      {s.title} · {formatDateMDY(s.date)}
                    </button>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </section>

      {/* Weekly Synthesis */}
      {digest && (
        <section className="section-block">
          <div className="section-label">
            <span>Weekly Synthesis ({digest.days} days)</span>
            <span>{digest.provider}</span>
          </div>

          <div className="stats-grid">
            <div className="stat-box">
              <div className="stat-val">{digest.stats.notes_count}</div>
              <div className="stat-lbl">Notes Captured</div>
            </div>
            <div className="stat-box">
              <div className="stat-val">{digest.stats.open_tasks}</div>
              <div className="stat-lbl">Open Tasks</div>
            </div>
            <div className="stat-box">
              <div className="stat-val">{digest.stats.waiting_on}</div>
              <div className="stat-lbl">Waiting on Others</div>
            </div>
            <div className="stat-box">
              <div className="stat-val">{digest.stats.open_questions}</div>
              <div className="stat-lbl">Open Questions</div>
            </div>
          </div>

          <div className="prose-box">
            <MarkdownView content={digest.synthesis_markdown} />
          </div>
        </section>
      )}
    </div>
  );
}
