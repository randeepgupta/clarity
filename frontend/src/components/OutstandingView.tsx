import { useEffect, useState } from "react";
import { CalendarClock, Check, GitMerge, Plus, X } from "lucide-react";
import { api } from "../api";
import type { NoteSummary, OutstandingData, TaskItem } from "../types";
import { formatDateMDY } from "../utils/dateFormat";
import { categoryPillClass, sourcePillClass } from "../utils/pillStyle";
import { DateInputMDY } from "./DateInputMDY";
import { stripMarkdown } from "./MarkdownView";

function localTodayIso(): string {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
}

function addDaysIso(baseIso: string, delta: number): string {
  const [y, m, d] = baseIso.split("-").map(Number);
  const dt = new Date(y, m - 1, d + delta);
  return `${dt.getFullYear()}-${String(dt.getMonth() + 1).padStart(2, "0")}-${String(dt.getDate()).padStart(2, "0")}`;
}

function dayDiff(fromIso: string, toIso: string): number {
  const [y1, m1, d1] = fromIso.split("-").map(Number);
  const [y2, m2, d2] = toIso.split("-").map(Number);
  const t1 = new Date(y1, m1 - 1, d1).getTime();
  const t2 = new Date(y2, m2 - 1, d2).getTime();
  return Math.round((t2 - t1) / (1000 * 60 * 60 * 24));
}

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
  const [newTaskDue, setNewTaskDue] = useState("");
  const [dueFilter, setDueFilter] = useState<"now" | "overdue" | "soon">("now");
  const [resolvingId, setResolvingId] = useState<string | null>(null);
  const [resolutionText, setResolutionText] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);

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
    await api.addTask(newTask.trim(), newTaskDue || undefined);
    setNewTask("");
    setNewTaskDue("");
    onVaultChanged();
    await load();
  }

  async function handleSnoozeTask(task: TaskItem) {
    const today = localTodayIso();
    const base = task.due_date && task.due_date >= today ? task.due_date : today;
    await api.updateTaskDueDate(task.id, addDaysIso(base, 1));
    onVaultChanged();
    await load();
  }

  async function handleSetTaskDue(taskId: string, dueDate: string) {
    setActionError(null);
    try {
      await api.updateTaskDueDate(taskId, dueDate || null);
      onVaultChanged();
      await load();
    } catch (err) {
      setActionError(`Could not update due date: ${err instanceof Error ? err.message : String(err)}`);
    }
  }

  async function handleDeleteTask(taskId: string) {
    setActionError(null);
    // Optimistically remove from UI immediately
    setData((prev) =>
      prev ? { ...prev, tasks: prev.tasks.filter((t) => t.id !== taskId) } : prev
    );
    try {
      await api.deleteTask(taskId);
      onVaultChanged();
      await load();
    } catch (err) {
      setActionError(
        `Could not delete task (${err instanceof Error ? err.message : String(err)}). If you started Clarity earlier, restart ./start.sh once so the latest API routes are loaded.`
      );
      await load();
    }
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

  const today = localTodayIso();
  const soonCutoff = addDaysIso(today, 3);
  const openTasks = data.tasks.filter((t) => !t.completed);
  const overdueTasks = openTasks.filter((t) => t.due_date && t.due_date < today);
  const dueTodayTasks = openTasks.filter((t) => t.due_date === today);
  const dueNowTasks = [...overdueTasks, ...dueTodayTasks].sort((a, b) =>
    (a.due_date || "").localeCompare(b.due_date || "")
  );
  const soonTasks = openTasks
    .filter((t) => t.due_date && t.due_date > today && t.due_date <= soonCutoff)
    .sort((a, b) => (a.due_date || "").localeCompare(b.due_date || ""));

  const visibleDueTiles =
    dueFilter === "overdue"
      ? overdueTasks
      : dueFilter === "soon"
        ? soonTasks
        : dueNowTasks;

  const openQuestions = data.open_questions.filter((q) => !q.resolved);
  const openTasksCount = openTasks.length;
  const openWaitingCount = data.waiting_on.filter((w) => !w.resolved).length;

  return (
    <div className="page-container">
      <div className="page-header">
        <div>
          <h1 className="page-title">Outstanding</h1>
          <p className="page-sub">
            {dueNowTasks.length} due now · {data.inbox.length} incoming · {openTasksCount} tasks ·{" "}
            {openWaitingCount} waiting · {openQuestions.length} open questions
          </p>
        </div>
      </div>

      {actionError && (
        <div className="notice-box" style={{ marginBottom: 18 }}>
          {actionError}
        </div>
      )}

      {/* 0. Due Now Dashboard Tiles */}
      <section className="section-block">
        <div className="section-label">
          <span style={{ display: "inline-flex", alignItems: "center", gap: 6 }}>
            <CalendarClock size={14} />
            Due Now Dashboard ({dueNowTasks.length})
          </span>
          <span>{formatDateMDY(today)}</span>
        </div>

        <div className="due-summary-grid">
          <button
            className={`due-summary-tile ${dueFilter === "overdue" ? "active" : ""}`}
            onClick={() => setDueFilter(dueFilter === "overdue" ? "now" : "overdue")}
          >
            <div className="due-summary-top">
              <span className="stat-lbl">Overdue</span>
              <span className="due-dot due-dot-overdue" />
            </div>
            <div className="stat-val">{overdueTasks.length}</div>
          </button>

          <button
            className={`due-summary-tile ${dueFilter === "now" ? "active" : ""}`}
            onClick={() => setDueFilter("now")}
          >
            <div className="due-summary-top">
              <span className="stat-lbl">Due Today & Overdue</span>
              <span className="due-dot due-dot-today" />
            </div>
            <div className="stat-val">{dueNowTasks.length}</div>
          </button>

          <button
            className={`due-summary-tile ${dueFilter === "soon" ? "active" : ""}`}
            onClick={() => setDueFilter("soon")}
          >
            <div className="due-summary-top">
              <span className="stat-lbl">Next 3 Days</span>
              <span className="due-dot due-dot-soon" />
            </div>
            <div className="stat-val">{soonTasks.length}</div>
          </button>
        </div>

        {visibleDueTiles.length === 0 ? (
          <div className="list-card">
            <div className="empty-state">
              {dueFilter === "soon"
                ? "Nothing due in the next 3 days."
                : "All clear — nothing overdue or due today. Add a due date to any task below."}
            </div>
          </div>
        ) : (
          <div className="due-tiles-grid">
            {visibleDueTiles.map((t) => {
              const isOverdue = Boolean(t.due_date && t.due_date < today);
              const isToday = t.due_date === today;
              const diff = t.due_date ? dayDiff(today, t.due_date) : 0;
              const badgeLabel = isOverdue
                ? `Overdue · ${Math.abs(diff)}d`
                : isToday
                  ? "Due Today"
                  : `In ${diff}d · ${formatDateMDY(t.due_date)}`;
              const tileClass = isOverdue
                ? "due-tile-overdue"
                : isToday
                  ? "due-tile-today"
                  : "due-tile-soon";
              const badgeClass = isOverdue
                ? "due-badge-overdue"
                : isToday
                  ? "due-badge-today"
                  : "due-badge-soon";

              return (
                <div key={t.id} className={`due-tile ${tileClass}`}>
                  <div>
                    <div className="due-tile-header">
                      <span className={`due-badge ${badgeClass}`}>{badgeLabel}</span>
                      <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                        <span className="row-meta">{formatDateMDY(t.due_date)}</span>
                        <button
                          type="button"
                          className="btn btn-sm btn-ghost"
                          onClick={(e) => {
                            e.stopPropagation();
                            handleDeleteTask(t.id);
                          }}
                          title="Delete task"
                          aria-label="Delete task"
                          style={{ padding: "2px 5px" }}
                        >
                          <X size={13} />
                        </button>
                      </div>
                    </div>
                    <div className="row-main" style={{ marginTop: 10 }}>
                      <input
                        type="checkbox"
                        checked={t.completed}
                        onChange={() => handleToggleTask(t.id)}
                        aria-label={`Mark "${t.text}" completed`}
                        style={{ marginTop: 3 }}
                      />
                      <span style={{ fontSize: 14.5, fontWeight: 500 }}>{t.text}</span>
                    </div>
                  </div>

                  <div className="due-tile-footer">
                    {t.note_id && t.note_title ? (
                      <span
                        className="row-meta"
                        style={{ cursor: "pointer", overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}
                        onClick={() => onOpenNote(t.note_id!)}
                      >
                        {t.note_title}
                      </span>
                    ) : (
                      <span className="row-meta">Quick Task</span>
                    )}
                    <div style={{ display: "flex", alignItems: "center", gap: 4 }}>
                      <button
                        type="button"
                        className="btn btn-sm btn-ghost"
                        onClick={() => handleSetTaskDue(t.id, "")}
                        title="Clear due date"
                      >
                        Clear date
                      </button>
                      <button
                        type="button"
                        className="btn btn-sm btn-ghost"
                        onClick={() => handleSnoozeTask(t)}
                        title="Snooze due date by 1 day"
                      >
                        +1d
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </section>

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
                        <span>{formatDateMDY(item.date)}</span>
                        <span className={categoryPillClass(item.category)}>{item.category}</span>
                        {item.sources.map((s) => (
                          <span key={s} className={sourcePillClass(s)}>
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
                                {c.title} ({formatDateMDY(c.date)})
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
            <DateInputMDY
              value={newTaskDue}
              onChange={(iso) => setNewTaskDue(iso)}
              title="Optional due date (MM/DD/YYYY)"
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
                <div className="row-main">
                  <input
                    type="checkbox"
                    checked={t.completed}
                    onChange={() => handleToggleTask(t.id)}
                    aria-label={`Mark "${t.text}" completed`}
                    style={{ marginTop: 3 }}
                  />
                  <div>
                    <div className={t.completed ? "strike" : ""} style={{ fontSize: 14.5 }}>
                      {t.text}
                    </div>
                    {t.note_id && t.note_title && (
                      <span
                        className="row-meta"
                        style={{ cursor: "pointer" }}
                        onClick={() => onOpenNote(t.note_id!)}
                      >
                        from {t.note_title}
                      </span>
                    )}
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 6 }}>
                  <DateInputMDY
                    value={t.due_date || ""}
                    onChange={(iso) => handleSetTaskDue(t.id, iso)}
                    title="Set due date (MM/DD/YYYY)"
                  />
                  <button
                    type="button"
                    className="btn btn-sm btn-ghost"
                    onClick={(e) => {
                      e.stopPropagation();
                      handleDeleteTask(t.id);
                    }}
                    title="Delete task"
                    aria-label="Delete task"
                    style={{ padding: "4px 6px" }}
                  >
                    <X size={13} />
                  </button>
                </div>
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
                <div className="row-main">
                  <input
                    type="checkbox"
                    checked={w.resolved}
                    onChange={() => handleToggleWaiting(w.id)}
                    aria-label={`Mark "${w.text}" resolved`}
                    style={{ marginTop: 3 }}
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
                        onClick={() => onOpenNote(w.note_id!)}
                      >
                        from {w.note_title}
                      </span>
                    )}
                  </div>
                </div>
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
