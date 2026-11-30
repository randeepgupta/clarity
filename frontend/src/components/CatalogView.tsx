import { useEffect, useState } from "react";
import { api } from "../api";
import type { Category, NoteSummary } from "../types";
import { formatDateMDY } from "../utils/dateFormat";
import { categoryPillClass, sourcePillClass } from "../utils/pillStyle";
import { stripMarkdown } from "./MarkdownView";

const CATEGORIES: Category[] = [
  "All",
  "Meeting",
  "Idea",
  "Architecture",
  "Research",
  "Supernote",
];

interface Props {
  refreshKey: number;
  onOpenNote: (id: string) => void;
}

export function CatalogView({ refreshKey, onOpenNote }: Props) {
  const [category, setCategory] = useState<Category>("All");
  const [query, setQuery] = useState("");
  const [notes, setNotes] = useState<NoteSummary[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    setLoading(true);
    const timer = setTimeout(() => {
      api
        .listNotes({ category, q: query.trim() || undefined })
        .then((res) => setNotes(res.notes))
        .finally(() => setLoading(false));
    }, 120);
    return () => clearTimeout(timer);
  }, [category, query, refreshKey]);

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Catalog</h1>
          <p className="page-sub">Plain Obsidian-compatible Markdown files in ~/ClarityVault</p>
        </div>
      </div>

      <div className="filter-bar">
        <div className="filter-pills">
          {CATEGORIES.map((c) => (
            <button
              key={c}
              className={`filter-pill ${category === c ? "active" : ""}`}
              onClick={() => setCategory(c)}
            >
              {c}
            </button>
          ))}
        </div>

        <input
          className="search-input"
          placeholder="Filter catalog (FTS5)..."
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
      </div>

      <div className="list-card">
        {loading ? (
          <div className="empty-state">Loading notes...</div>
        ) : notes.length === 0 ? (
          <div className="empty-state">No notes match this filter yet.</div>
        ) : (
          notes.map((n) => (
            <div
              key={n.id}
              className="list-row-col"
              style={{ cursor: "pointer" }}
              onClick={() => onOpenNote(n.id)}
            >
              <div style={{ display: "flex", justifyContent: "space-between", gap: 12, alignItems: "baseline" }}>
                <span className="row-title">{n.title}</span>
                <span className="row-meta">{formatDateMDY(n.date)}</span>
              </div>
              {n.summary && (
                <div className="row-meta" style={{ color: "var(--ink-muted)" }}>
                  {stripMarkdown(n.summary).slice(0, 190)}
                </div>
              )}
              <div className="row-meta">
                <span className={categoryPillClass(n.category)}>{n.category}</span>
                {n.status === "inbox" && <span className="pill pill-dark">Inbox</span>}
                {n.sources.map((s) => (
                  <span key={s} className={sourcePillClass(s)}>
                    {s}
                  </span>
                ))}
                {n.tags.slice(0, 4).map((t) => (
                  <span key={t}>#{t}</span>
                ))}
              </div>
            </div>
          ))
        )}
      </div>
    </div>
  );
}
