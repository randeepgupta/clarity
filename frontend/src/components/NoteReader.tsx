import { useEffect, useState } from "react";
import { Check, Copy, Pencil, Save, Sparkles, Trash2, X } from "lucide-react";
import { api } from "../api";
import type { NoteDetail } from "../types";
import { formatDateMDY } from "../utils/dateFormat";
import { categoryPillClass, sourcePillClass } from "../utils/pillStyle";
import { MarkdownView } from "./MarkdownView";

export type ReaderTab = "clarity" | "gemini" | "granola" | "supernote" | "voice" | "raw";

interface Props {
  noteId: string | null;
  initialTab?: ReaderTab;
  onClose: () => void;
  onChanged: () => void;
}

export function NoteReader({ noteId, initialTab = "clarity", onClose, onChanged }: Props) {
  const [note, setNote] = useState<NoteDetail | null>(null);
  const [tab, setTab] = useState<ReaderTab>(initialTab);
  const [rawDraft, setRawDraft] = useState("");
  const [titleDraft, setTitleDraft] = useState("");
  const [categoryDraft, setCategoryDraft] = useState("Idea");
  const [tagsDraft, setTagsDraft] = useState("");
  const [summaryDraft, setSummaryDraft] = useState("");
  const [geminiDraft, setGeminiDraft] = useState("");
  const [granolaDraft, setGranolaDraft] = useState("");
  const [supernoteDraft, setSupernoteDraft] = useState("");
  const [voiceDraft, setVoiceDraft] = useState("");
  const [editingClarity, setEditingClarity] = useState(false);
  const [editingGemini, setEditingGemini] = useState(false);
  const [editingGranola, setEditingGranola] = useState(false);
  const [editingSupernote, setEditingSupernote] = useState(false);
  const [editingVoice, setEditingVoice] = useState(false);
  const [saving, setSaving] = useState(false);
  const [reorganizing, setReorganizing] = useState(false);
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(false);

  function syncDrafts(n: NoteDetail) {
    setNote(n);
    setRawDraft(n.raw_markdown);
    setTitleDraft(n.title);
    setCategoryDraft(n.category);
    setTagsDraft(n.tags.join(", "));
    setSummaryDraft(n.clarity_summary || "");
    setGeminiDraft(n.gemini_content || "");
    setGranolaDraft(n.granola_content || "");
    setSupernoteDraft(n.supernote_content || "");
    setVoiceDraft(n.voice_content || "");
  }

  useEffect(() => {
    if (!noteId) {
      setNote(null);
      setEditingClarity(false);
      setEditingGemini(false);
      setEditingGranola(false);
      setEditingSupernote(false);
      setEditingVoice(false);
      return;
    }
    setLoading(true);
    setTab(initialTab);
    setEditingClarity(false);
    setEditingGemini(false);
    setEditingGranola(false);
    setEditingSupernote(initialTab === "supernote");
    setEditingVoice(initialTab === "voice");
    api
      .getNote(noteId)
      .then((n) => syncDrafts(n))
      .finally(() => setLoading(false));
  }, [noteId, initialTab]);

  if (!noteId) return null;

  async function handleToggleTask(taskId: string) {
    if (!note) return;
    await api.toggleTask(taskId);
    const updated = await api.getNote(note.id);
    syncDrafts(updated);
    onChanged();
  }

  async function handleDeleteTask(taskId: string) {
    if (!note) return;
    await api.deleteTask(taskId);
    const updated = await api.getNote(note.id);
    syncDrafts(updated);
    onChanged();
  }

  async function handleSaveRaw() {
    if (!note) return;
    setSaving(true);
    try {
      const updated = await api.saveRawMarkdown(note.id, rawDraft);
      syncDrafts(updated);
      onChanged();
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveClarity() {
    if (!note) return;
    setSaving(true);
    try {
      const updated = await api.updateNote(note.id, {
        title: titleDraft.trim() || note.title,
        category: categoryDraft,
        tags: tagsDraft
          .split(",")
          .map((t) => t.trim().replace(/^#/, ""))
          .filter(Boolean),
        clarity_summary: summaryDraft,
      });
      syncDrafts(updated);
      setEditingClarity(false);
      onChanged();
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveSection(
    field: "gemini_content" | "granola_content" | "supernote_content" | "voice_content"
  ) {
    if (!note) return;
    setSaving(true);
    try {
      const value =
        field === "gemini_content"
          ? geminiDraft
          : field === "granola_content"
            ? granolaDraft
            : field === "supernote_content"
              ? supernoteDraft
              : voiceDraft;
      const updated = await api.updateNote(note.id, { [field]: value });
      syncDrafts(updated);
      if (field === "gemini_content") setEditingGemini(false);
      if (field === "granola_content") setEditingGranola(false);
      if (field === "supernote_content") setEditingSupernote(false);
      if (field === "voice_content") setEditingVoice(false);
      onChanged();
    } finally {
      setSaving(false);
    }
  }

  async function handleReorganize() {
    if (!note || reorganizing) return;
    setReorganizing(true);
    try {
      const updated = await api.reorganizeNote(note.id);
      syncDrafts(updated);
      setTab("clarity");
      onChanged();
    } finally {
      setReorganizing(false);
    }
  }

  async function handleDelete() {
    if (!note) return;
    if (!window.confirm(`Delete "${note.title}" from ~/ClarityVault?`)) return;
    await api.deleteNote(note.id);
    onChanged();
    onClose();
  }

  function handleCopy() {
    if (!note) return;
    navigator.clipboard.writeText(rawDraft || note.raw_markdown);
    setCopied(true);
    setTimeout(() => setCopied(false), 1600);
  }

  const imageAttachments = (note?.attachments || []).filter((a) =>
    /\.(png|jpe?g|webp|gif)$/i.test(a)
  );
  const audioAttachments = (note?.attachments || []).filter((a) =>
    /\.(m4a|mp3|wav|webm|ogg|aac)$/i.test(a)
  );

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div>
            <div style={{ fontWeight: 600, fontSize: 16 }}>
              {loading ? "Loading..." : note?.title}
            </div>
            {note && (
              <div className="row-meta" style={{ marginTop: 4 }}>
                <span>{formatDateMDY(note.date)}</span>
                <span className={categoryPillClass(note.category)}>{note.category}</span>
                {note.sources.map((s) => (
                  <span key={s} className={sourcePillClass(s)}>
                    {s}
                  </span>
                ))}
              </div>
            )}
          </div>
          <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
            {note && (
              <button
                className="btn btn-sm"
                disabled={reorganizing}
                onClick={handleReorganize}
                title="Re-run Clarity engine on updated sources to refresh summary, tasks, waiting-on, and questions"
              >
                <Sparkles size={13} />
                {reorganizing ? "Re-organizing..." : "Re-organize"}
              </button>
            )}
            {note && (
              <button className="btn btn-sm btn-ghost" onClick={handleDelete} title="Delete note">
                <Trash2 size={15} />
              </button>
            )}
            <button className="btn btn-sm btn-ghost" onClick={onClose} title="Close">
              <X size={16} />
            </button>
          </div>
        </div>

        <div className="modal-tabs">
          <button
            className={`tab-btn ${tab === "clarity" ? "active" : ""}`}
            onClick={() => setTab("clarity")}
          >
            Clarity View
          </button>
          <button
            className={`tab-btn ${tab === "gemini" ? "active" : ""}`}
            onClick={() => setTab("gemini")}
          >
            Gemini {note?.gemini_content ? "•" : ""}
          </button>
          <button
            className={`tab-btn ${tab === "granola" ? "active" : ""}`}
            onClick={() => setTab("granola")}
          >
            Granola {note?.granola_content ? "•" : ""}
          </button>
          <button
            className={`tab-btn ${tab === "supernote" ? "active" : ""}`}
            onClick={() => setTab("supernote")}
          >
            Supernote {note?.supernote_content ? "•" : ""}
          </button>
          <button
            className={`tab-btn ${tab === "voice" ? "active" : ""}`}
            onClick={() => setTab("voice")}
          >
            Voice {note?.voice_content || audioAttachments.length > 0 ? "•" : ""}
          </button>
          <button
            className={`tab-btn ${tab === "raw" ? "active" : ""}`}
            onClick={() => setTab("raw")}
          >
            Raw .md
          </button>
        </div>

        <div className="modal-body">
          {!note ? (
            <div className="empty-state">Loading note...</div>
          ) : tab === "clarity" ? (
            <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
                <div className="row-meta">
                  {note.tags.map((t) => (
                    <span key={t} className="pill">
                      #{t}
                    </span>
                  ))}
                  {note.attendees.length > 0 && (
                    <span>· People: {note.attendees.join(", ")}</span>
                  )}
                </div>
                {!editingClarity && (
                  <button className="btn btn-sm" onClick={() => setEditingClarity(true)}>
                    <Pencil size={13} />
                    Edit Note
                  </button>
                )}
              </div>

              {editingClarity ? (
                <div style={{ border: "1px solid var(--border)", borderRadius: 12, padding: 14, background: "var(--bg-subtle)" }}>
                  <div className="form-field">
                    <label>Title</label>
                    <input value={titleDraft} onChange={(e) => setTitleDraft(e.target.value)} />
                  </div>
                  <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }}>
                    <div className="form-field">
                      <label>Category</label>
                      <select value={categoryDraft} onChange={(e) => setCategoryDraft(e.target.value)}>
                        {["Meeting", "Idea", "Architecture", "Research", "Supernote"].map((c) => (
                          <option key={c} value={c}>{c}</option>
                        ))}
                      </select>
                    </div>
                    <div className="form-field">
                      <label>Tags (comma-separated)</label>
                      <input value={tagsDraft} onChange={(e) => setTagsDraft(e.target.value)} />
                    </div>
                  </div>
                  <div className="form-field">
                    <label>Clarity Summary (Markdown)</label>
                    <textarea
                      className="raw-editor"
                      style={{ minHeight: 160, background: "var(--bg)" }}
                      value={summaryDraft}
                      onChange={(e) => setSummaryDraft(e.target.value)}
                    />
                  </div>
                  <div style={{ display: "flex", gap: 8 }}>
                    <button className="btn btn-sm btn-primary" disabled={saving} onClick={handleSaveClarity}>
                      <Save size={13} />
                      {saving ? "Saving..." : "Save Changes"}
                    </button>
                    <button
                      className="btn btn-sm btn-ghost"
                      onClick={() => {
                        syncDrafts(note);
                        setEditingClarity(false);
                      }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <div>
                  <div className="section-label">Summary</div>
                  {note.clarity_summary ? (
                    <MarkdownView content={note.clarity_summary} />
                  ) : (
                    <div className="row-meta">No summary yet.</div>
                  )}
                </div>
              )}

              {note.tasks.length > 0 && (
                <div>
                  <div className="section-label">My Tasks</div>
                  <div className="list-card">
                    {note.tasks.map((t) => (
                      <div key={t.id} className="list-row">
                        <div className="row-main">
                          <input
                            type="checkbox"
                            checked={t.completed}
                            onChange={() => handleToggleTask(t.id)}
                            aria-label={`Mark "${t.text}" completed`}
                            style={{ marginTop: 3 }}
                          />
                          <span className={t.completed ? "strike" : ""}>{t.text}</span>
                        </div>
                        <button
                          type="button"
                          className="btn btn-sm btn-ghost"
                          onClick={() => handleDeleteTask(t.id)}
                          title="Delete task"
                          aria-label="Delete task"
                          style={{ padding: "4px 6px" }}
                        >
                          <X size={13} />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {note.waiting_on.length > 0 && (
                <div>
                  <div className="section-label">Waiting on Others</div>
                  <div className="list-card">
                    {note.waiting_on.map((w) => (
                      <div key={w.id} className="list-row">
                        <div>
                          <span className="pill" style={{ marginRight: 8 }}>
                            {w.owner}
                          </span>
                          <span className={w.resolved ? "strike" : ""}>{w.text}</span>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {note.open_questions.length > 0 && (
                <div>
                  <div className="section-label">Open Questions</div>
                  <div className="list-card">
                    {note.open_questions.map((q) => (
                      <div key={q.id} className="list-row-col">
                        <div className={q.resolved ? "strike" : ""}>{q.question}</div>
                        {q.resolution && (
                          <div className="row-meta">Resolved: {q.resolution}</div>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          ) : tab === "gemini" ? (
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                <span className="row-meta">Gemini Summary</span>
                {!editingGemini && (
                  <button className="btn btn-sm" onClick={() => setEditingGemini(true)}>
                    <Pencil size={13} />
                    {note.gemini_content ? "Edit Gemini" : "Add Gemini"}
                  </button>
                )}
              </div>
              {editingGemini ? (
                <div>
                  <textarea
                    className="raw-editor"
                    style={{ minHeight: 240 }}
                    value={geminiDraft}
                    onChange={(e) => setGeminiDraft(e.target.value)}
                  />
                  <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                    <button
                      className="btn btn-sm btn-primary"
                      disabled={saving}
                      onClick={() => handleSaveSection("gemini_content")}
                    >
                      <Save size={13} />
                      {saving ? "Saving..." : "Save Changes"}
                    </button>
                    <button
                      className="btn btn-sm btn-ghost"
                      onClick={() => {
                        setGeminiDraft(note.gemini_content || "");
                        setEditingGemini(false);
                      }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : note.gemini_content ? (
                <MarkdownView content={note.gemini_content} />
              ) : (
                <div className="empty-state">
                  No Gemini summary attached yet. Import one via the paperclip icon or click "Add Gemini" above.
                </div>
              )}
            </div>
          ) : tab === "granola" ? (
            <div>
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 10 }}>
                <span className="row-meta">Granola Notes</span>
                {!editingGranola && (
                  <button className="btn btn-sm" onClick={() => setEditingGranola(true)}>
                    <Pencil size={13} />
                    {note.granola_content ? "Edit Granola" : "Add Granola"}
                  </button>
                )}
              </div>
              {editingGranola ? (
                <div>
                  <textarea
                    className="raw-editor"
                    style={{ minHeight: 240 }}
                    value={granolaDraft}
                    onChange={(e) => setGranolaDraft(e.target.value)}
                  />
                  <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                    <button
                      className="btn btn-sm btn-primary"
                      disabled={saving}
                      onClick={() => handleSaveSection("granola_content")}
                    >
                      <Save size={13} />
                      {saving ? "Saving..." : "Save Changes"}
                    </button>
                    <button
                      className="btn btn-sm btn-ghost"
                      onClick={() => {
                        setGranolaDraft(note.granola_content || "");
                        setEditingGranola(false);
                      }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : note.granola_content ? (
                <MarkdownView content={note.granola_content} />
              ) : (
                <div className="empty-state">
                  No Granola notes attached yet. Paste via the paperclip icon or click "Add Granola" above.
                </div>
              )}
            </div>
          ) : tab === "supernote" ? (
            <div>
              {imageAttachments.map((att) => (
                <img
                  key={att}
                  className="attachment-img"
                  src={`/api/attachments/${encodeURIComponent(att)}`}
                  alt={att}
                />
              ))}

              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: 10,
                }}
              >
                <span className="row-meta">
                  Recognized text saved here is indexed immediately in SQLite FTS5.
                </span>
                {!editingSupernote && (
                  <button
                    className="btn btn-sm"
                    onClick={() => setEditingSupernote(true)}
                  >
                    <Pencil size={13} />
                    {note.supernote_content ? "Edit Recognized Text" : "Add Recognized Text"}
                  </button>
                )}
              </div>

              {editingSupernote ? (
                <div>
                  <textarea
                    className="raw-editor"
                    style={{ minHeight: 200 }}
                    placeholder="Paste or type recognized handwriting / OCR text here to make this Supernote searchable..."
                    value={supernoteDraft}
                    onChange={(e) => setSupernoteDraft(e.target.value)}
                  />
                  <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                    <button
                      className="btn btn-sm btn-primary"
                      disabled={saving}
                      onClick={() => handleSaveSection("supernote_content")}
                    >
                      <Save size={13} />
                      {saving ? "Saving & Indexing..." : "Save & Index Text"}
                    </button>
                    <button
                      className="btn btn-sm btn-ghost"
                      onClick={() => {
                        setSupernoteDraft(note.supernote_content || "");
                        setEditingSupernote(false);
                      }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : note.supernote_content ? (
                <MarkdownView content={note.supernote_content} />
              ) : (
                <div className="empty-state">
                  No Supernote text attached yet. Click "Add Recognized Text" above to transcribe or paste OCR text.
                </div>
              )}
            </div>
          ) : tab === "voice" ? (
            <div>
              {audioAttachments.map((att) => (
                <div
                  key={att}
                  style={{
                    border: "1px solid var(--border)",
                    borderRadius: 10,
                    padding: "10px 14px",
                    marginBottom: 14,
                    background: "var(--bg-subtle)",
                  }}
                >
                  <div className="row-meta" style={{ marginBottom: 6 }}>
                    Recording: <code>{att}</code>
                  </div>
                  <audio
                    controls
                    preload="metadata"
                    src={`/api/attachments/${encodeURIComponent(att)}`}
                    style={{ width: "100%" }}
                  />
                </div>
              ))}

              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: 10,
                }}
              >
                <span className="row-meta">
                  Voice transcript saved here is indexed immediately in SQLite FTS5.
                </span>
                {!editingVoice && (
                  <button className="btn btn-sm" onClick={() => setEditingVoice(true)}>
                    <Pencil size={13} />
                    {note.voice_content ? "Edit Transcript" : "Add Transcript"}
                  </button>
                )}
              </div>

              {editingVoice ? (
                <div>
                  <textarea
                    className="raw-editor"
                    style={{ minHeight: 200 }}
                    placeholder="Paste or edit the voice note transcript here, then save (and click Re-organize to extract tasks)..."
                    value={voiceDraft}
                    onChange={(e) => setVoiceDraft(e.target.value)}
                  />
                  <div style={{ display: "flex", gap: 8, marginTop: 10 }}>
                    <button
                      className="btn btn-sm btn-primary"
                      disabled={saving}
                      onClick={() => handleSaveSection("voice_content")}
                    >
                      <Save size={13} />
                      {saving ? "Saving & Indexing..." : "Save & Index Transcript"}
                    </button>
                    <button
                      className="btn btn-sm btn-ghost"
                      onClick={() => {
                        setVoiceDraft(note.voice_content || "");
                        setEditingVoice(false);
                      }}
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : note.voice_content ? (
                <MarkdownView content={note.voice_content} />
              ) : (
                <div className="empty-state">
                  No voice transcript attached yet. Sync from Google Drive (<code>My Drive/ClarityVoice</code>) or click "Add Transcript" above.
                </div>
              )}
            </div>
          ) : (
            <div>
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: 10,
                }}
              >
                <span className="row-meta">{note.file_path}</span>
                <div style={{ display: "flex", gap: 8 }}>
                  <button className="btn btn-sm" onClick={handleCopy}>
                    {copied ? <Check size={14} /> : <Copy size={14} />}
                    {copied ? "Copied" : "Copy"}
                  </button>
                  <button
                    className="btn btn-sm btn-primary"
                    onClick={handleSaveRaw}
                    disabled={saving}
                  >
                    <Save size={14} />
                    {saving ? "Saving..." : "Save .md"}
                  </button>
                </div>
              </div>
              <textarea
                className="raw-editor"
                value={rawDraft}
                onChange={(e) => setRawDraft(e.target.value)}
              />
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
