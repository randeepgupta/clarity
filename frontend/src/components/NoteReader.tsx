import { useEffect, useState } from "react";
import { Check, Copy, Pencil, Save, Trash2, X } from "lucide-react";
import { api } from "../api";
import type { NoteDetail } from "../types";
import { MarkdownView } from "./MarkdownView";

export type ReaderTab = "clarity" | "gemini" | "granola" | "supernote" | "raw";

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
  const [supernoteDraft, setSupernoteDraft] = useState("");
  const [editingSupernote, setEditingSupernote] = useState(false);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    if (!noteId) {
      setNote(null);
      setEditingSupernote(false);
      return;
    }
    setLoading(true);
    setTab(initialTab);
    setEditingSupernote(initialTab === "supernote");
    api
      .getNote(noteId)
      .then((n) => {
        setNote(n);
        setRawDraft(n.raw_markdown);
        setSupernoteDraft(n.supernote_content || "");
      })
      .finally(() => setLoading(false));
  }, [noteId, initialTab]);

  if (!noteId) return null;

  async function handleToggleTask(taskId: string) {
    if (!note) return;
    await api.toggleTask(taskId);
    const updated = await api.getNote(note.id);
    setNote(updated);
    setRawDraft(updated.raw_markdown);
    onChanged();
  }

  async function handleSaveRaw() {
    if (!note) return;
    setSaving(true);
    try {
      const updated = await api.saveRawMarkdown(note.id, rawDraft);
      setNote(updated);
      setRawDraft(updated.raw_markdown);
      setSupernoteDraft(updated.supernote_content || "");
      onChanged();
    } finally {
      setSaving(false);
    }
  }

  async function handleSaveSupernote() {
    if (!note) return;
    setSaving(true);
    try {
      const updated = await api.saveSupernoteText(note.id, supernoteDraft);
      setNote(updated);
      setRawDraft(updated.raw_markdown);
      setSupernoteDraft(updated.supernote_content || "");
      setEditingSupernote(false);
      onChanged();
    } finally {
      setSaving(false);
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
                <span>{note.date}</span>
                <span className="pill">{note.category}</span>
                {note.sources.map((s) => (
                  <span key={s} className="pill">
                    {s}
                  </span>
                ))}
              </div>
            )}
          </div>
          <div style={{ display: "flex", gap: 6 }}>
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
              {note.tags.length > 0 && (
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
              )}

              <div>
                <div className="section-label">Summary</div>
                {note.clarity_summary ? (
                  <MarkdownView content={note.clarity_summary} />
                ) : (
                  <div className="row-meta">No summary yet.</div>
                )}
              </div>

              {note.tasks.length > 0 && (
                <div>
                  <div className="section-label">My Tasks</div>
                  <div className="list-card">
                    {note.tasks.map((t) => (
                      <div key={t.id} className="list-row">
                        <label className="row-main" style={{ cursor: "pointer" }}>
                          <input
                            type="checkbox"
                            checked={t.completed}
                            onChange={() => handleToggleTask(t.id)}
                          />
                          <span className={t.completed ? "strike" : ""}>{t.text}</span>
                        </label>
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
            note.gemini_content ? (
              <MarkdownView content={note.gemini_content} />
            ) : (
              <div className="empty-state">
                No Gemini summary attached to this note yet. Import one via the paperclip icon and merge it in Outstanding.
              </div>
            )
          ) : tab === "granola" ? (
            note.granola_content ? (
              <MarkdownView content={note.granola_content} />
            ) : (
              <div className="empty-state">
                No Granola notes attached to this note yet.
              </div>
            )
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
                      onClick={handleSaveSupernote}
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
