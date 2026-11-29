import { useEffect, useState } from "react";
import { Check, GitMerge, Plus } from "lucide-react";
import { api } from "../api";
import type { NoteSummary, OutstandingData } from "../types";
import { stripMarkdown } from "./MarkdownView";

interface Props {
  refreshKey: number;
  onOpenNote: (id: string) => void;
  onVaultChanged: () => void;
}

export function OutstandingView({ refreshKey, onOpenNote, onVaultChanged }: Props) {
  const [data, setData] = useState<OutstandingData | null>(null);
  const [allNotes, setAllNotes] = useState<NoteSummary[]>([]);
  const [mergeTargets, setMergeTargets] = useState<Record<string, string>>({});
  const [newTask, setNewTask] = useState("");
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [resolutionText, setResolutionText] = useState("");

  async function load() {
    const [out, catalog] = await Promise.all([api.getOutstanding(), api.listNotes()]);
    setData(out);
    setAllNotes(catalog.notes);
    const defaults: Record<string, string> = {};
    for (const item of out.inbox) {
      if (item.suggested_merge_id) defaults[item.id] = item.suggested_merge_id;
    }
    setMergeTargets((prev) => ({ ...defaults, ...prev }));
  }

  useEffect(() => {
    load();
  }, [refreshKey]);

  async function handleMerge(sourceId: string) {
    const targetId = mergeTargets[sourceId];
    if (!targetId) return;
    await api.mergeNotes(sourceId, targetId);
    onVaultChanged();
    await load();
  }

  async function handleOrganize(noteId: string) {
    await api.organizeNote(noteId);
    onVaultChanged();
    await load();
  }

  async function handleQuickAddTask(e: React.FormEvent) {
    e.preventDefault();
    if (!newTask.trim()) return;
    await api.addTask(newTask.trim());
    setNewTask("");
    onVaultChanged();
    await load();
  }

  async function handleToggleTask(id: string) {
    await api.toggleTask(id);
    onVaultChanged();
    await load();
  }

  async function handleToggleWaiting(id: string) {
    await api.toggleWaiting(id);
    onVaultChanged();
    await load();
  }

  async function handleResolveQuestion(id: string) {
    await api.resolveQuestion(id, resolutionText);
    setResolvingId(null);
    setResolutionText("");
    onVaultChanged();
    await load();
  }

  if (!data) {
    return (
      <div className="page-container">
        <div className="empty-state">Loading Outstanding...</div>
      </div>
    );
  }

  const openQuestions = data.open_questions.filter((q) => !q.resolved);
  const openTasksCount = data.tasks.filter((t) => !t.completed).length;
  const openWaitingCount = data.waiting_on.filter((w) => !w.resolved).length;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Outstanding</h1>
          <p className="page-sub">
            {data.inbox.length} incoming · {openTasksCount} tasks · {openWaitingCount} waiting ·{" "}
            {openQuestions.length} open questions
          </p>
        </div>
      </div>

      {/* 1. Incoming Notes to Organize (with 1-click Merge) */}
      <section className="section-block">
        <div className="section-label">
          <span>Incoming to Organize ({data.inbox.length})</span>
        </div>
        <div className="list-card">
          {data.inbox.length === 0 ? (
            <div className="empty-state">Inbox zero — all incoming notes are organized.</div>
          ) : (
            data.inbox.map((item) => {
              const mergeCandidates = allNotes.filter((n) => n.id !== item.id);
              const selectedTarget = mergeTargets[item.id] || "";
              return (
                <div key={item.id} className="list-row-col">
                  <div style={{ display: "flex", justifyContent: "space-between", gap: 12, flexWrap: "wrap" }}>
                    <div>
                      <span className="row-title" onClick={() => onOpenNote(item.id)}>
                        {item.title}
                      </span>
                      <div className="row-meta" style={{ marginTop: 3 }}>
                        <span>{item.date}</span>
                        <span className="pill">{item.category}</span>
                        {item.sources.map((s) => (
                          <span key={s} className="pill">
                            {s}
                          </span>
                        ))}
                      </div>
                    </div>

                    <div className="merge-controls">
                      {mergeCandidates.length > 0 && (
                        <>
                          <select
                            className="select-sm"
                            value={selectedTarget}
                            onChange={(e) =>
                              setMergeTargets({ ...mergeTargets, [item.id]: e.target.value })
                            }
                          >
                            <option value="">Merge into...</option>
                            {mergeCandidates.map((c) => (
                              <option key={c.id} value={c.id}>
                                {c.id === item.suggested_merge_id ? "★ " : ""}
                                {c.title} ({c.date})
                              </option>
                            ))}
                          </select>
                          <button
                            className="btn btn-sm btn-primary"
                            disabled={!selectedTarget}
                            onClick={() => handleMerge(item.id)}
                          >
                            <GitMerge size={13} />
                            1-Click Merge
                          </button>
                        </>
                      )}
                      <button className="btn btn-sm" onClick={() => handleOrganize(item.id)}>
                        <Check size={13} />
                        Organize
                      </button>
                    </div>
                  </div>
                  {item.summary && (
                    <div className="row-meta" style={{ color: "var(--ink-muted)" }}>
                      {stripMarkdown(item.summary).slice(0, 180)}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </section>

      {/* 2. My Tasks + Inline Quick-Add */}
      <section className="section-block">
        <div className="section-label">
          <span>My Tasks ({openTasksCount} open)</span>
        </div>
        <div className="list-card">
          <form className="inline-add" onSubmit={handleQuickAddTask}>
            <Plus size={16} color="var(--ink-muted)" />
            <input
              placeholder="Quick-add a task and press Enter..."
              value={newTask}
              onChange={(e) => setNewTask(e.target.value)}
            />
            {newTask.trim() && (
              <button type="submit" className="btn btn-sm btn-primary">
                Add
              </button>
            )}
          </form>
          {data.tasks.length === 0 ? (
            <div className="empty-state">No tasks yet. Add one above or dump meeting notes.</div>
          ) : (
            data.tasks.map((t) => (
              <div key={t.id} className="list-row">
                <label className="row-main" style={{ cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={t.completed}
                    onChange={() => handleToggleTask(t.id)}
                    style={{ marginTop: 4 }}
                  />
                  <div>
                    <div className={t.completed ? "strike" : ""} style={{ fontSize: 14.5 }}>
                      {t.text}
                    </div>
                    {t.note_id && t.note_title && (
                      <span
                        className="row-meta"
                        style={{ cursor: "pointer" }}
                        onClick={(e) => {
                          e.preventDefault();
                          onOpenNote(t.note_id!);
                        }}
                      >
                        from {t.note_title}
                      </span>
                    )}
                  </div>
                </label>
                {t.due_date && <span className="pill">{t.due_date}</span>}
              </div>
            ))
          )}
        </div>
      </section>

      {/* 3. Waiting on Others */}
      <section className="section-block">
        <div className="section-label">
          <span>Waiting on Others ({openWaitingCount})</span>
        </div>
        <div className="list-card">
          {data.waiting_on.length === 0 ? (
            <div className="empty-state">Nothing pending from others.</div>
          ) : (
            data.waiting_on.map((w) => (
              <div key={w.id} className="list-row">
                <label className="row-main" style={{ cursor: "pointer" }}>
                  <input
                    type="checkbox"
                    checked={w.resolved}
                    onChange={() => handleToggleWaiting(w.id)}
                    style={{ marginTop: 4 }}
                  />
                  <div>
                    <div style={{ fontSize: 14.5 }}>
                      <span className="pill" style={{ marginRight: 8 }}>
                        {w.owner}
                      </span>
                      <span className={w.resolved ? "strike" : ""}>{w.text}</span>
                    </div>
                    {w.note_id && w.note_title && (
                      <span
                        className="row-meta"
                        style={{ cursor: "pointer" }}
                        onClick={(e) => {
                          e.preventDefault();
                          onOpenNote(w.note_id!);
                        }}
                      >
                        from {w.note_title}
                      </span>
                    )}
                  </div>
                </label>
              </div>
            ))
          )}
        </div>
      </section>

      {/* 4. Open Questions with Resolve */}
      <section className="section-block">
        <div className="section-label">
          <span>Open Questions ({openQuestions.length})</span>
        </div>
        <div className="list-card">
          {openQuestions.length === 0 ? (
            <div className="empty-state">No open questions right now.</div>
          ) : (
            openQuestions.map((q) => (
              <div key={q.id} className="list-row-col">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 12 }}>
                  <div>
                    <div style={{ fontSize: 14.5 }}>{q.question}</div>
                    {q.note_id && q.note_title && (
                      <span
                        className="row-meta"
                        style={{ cursor: "pointer" }}
                        onClick={() => onOpenNote(q.note_id!)}
                      >
                        from {q.note_title}
                      </span>
                    )}
                  </div>
                  {resolvingId !== q.id && (
                    <button
                      className="btn btn-sm"
                      onClick={() => {
                        setResolvingId(q.id);
                        setResolutionText("");
                      }}
                    >
                      Resolve
                    </button>
                  )}
                </div>

                {resolvingId === q.id && (
                  <div style={{ display: "flex", gap: 8, marginTop: 4 }}>
                    <input
                      className="search-input"
                      style={{ flex: 1, borderRadius: 8 }}
                      placeholder="Optional resolution / decision..."
                      value={resolutionText}
                      onChange={(e) => setResolutionText(e.target.value)}
                      autoFocus
                    />
                    <button className="btn btn-sm btn-primary" onClick={() => handleResolveQuestion(q.id)}>
                      Confirm
                    </button>
                    <button className="btn btn-sm btn-ghost" onClick={() => setResolvingId(null)}>
                      Cancel
                    </button>
                  </div>
                )}
              </div>
            ))
          )}
        </div>
      </section>
    </div>
  );
}
