import { useEffect, useState } from "react";
import { FolderOpen, FolderSync, Mic, RefreshCw, ShieldAlert, Upload, X } from "lucide-react";
import { api } from "../api";
import type { ImportResult, SettingsData } from "../types";
import type { ReaderTab } from "./NoteReader";

type ModalTab = "granola" | "supernote" | "gemini" | "voice" | "settings";

interface Props {
  open: boolean;
  onClose: () => void;
  onImported: () => void;
  onOpenNote: (id: string, tab?: ReaderTab) => void;
}

export function ImportSettingsModal({ open, onClose, onImported, onOpenNote }: Props) {
  const [tab, setTab] = useState<ModalTab>("granola");
  const [granolaMd, setGranolaMd] = useState("");
  const [granolaTitle, setGranolaTitle] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [lastImport, setLastImport] = useState<ImportResult | null>(null);
  const [settings, setSettings] = useState<SettingsData | null>(null);
  const [newGeminiKey, setNewGeminiKey] = useState("");

  useEffect(() => {
    if (!open) return;
    setMessage(null);
    setLastImport(null);
    setNewGeminiKey("");
    api.getSettings().then(setSettings).catch(() => {});
  }, [open]);

  if (!open) return null;

  function summarizeImport(res: ImportResult) {
    const parts = [`Imported ${res.imported}`];
    if (res.skipped_duplicates > 0) {
      parts.push(`skipped ${res.skipped_duplicates} duplicate${res.skipped_duplicates > 1 ? "s" : ""}`);
    }
    if (res.errors.length > 0) {
      parts.push(`errors: ${res.errors.join("; ")}`);
    }
    setMessage(parts.join(" · "));
    setLastImport(res);
    if (res.imported > 0) onImported();
  }

  async function handleGranolaPaste() {
    if (!granolaMd.trim()) return;
    setBusy(true);
    setMessage(null);
    try {
      const res = await api.importGranolaMarkdown(granolaMd, granolaTitle || undefined);
      summarizeImport(res);
      if (res.imported > 0) {
        setGranolaMd("");
        setGranolaTitle("");
      }
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleGranolaCsv(file: File | null) {
    if (!file) return;
    setBusy(true);
    setMessage(null);
    try {
      const res = await api.importGranolaCsv(file);
      summarizeImport(res);
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleSupernoteUpload(files: FileList | null) {
    if (!files || files.length === 0) return;
    setBusy(true);
    setMessage(null);
    try {
      const res = await api.importSupernote(files);
      summarizeImport(res);
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleGeminiUpload(files: FileList | null) {
    if (!files || files.length === 0) return;
    setBusy(true);
    setMessage(null);
    try {
      const res = await api.importGemini(files);
      summarizeImport(res);
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleVoiceUpload(files: FileList | null) {
    if (!files || files.length === 0) return;
    setBusy(true);
    setMessage(null);
    try {
      const res = await api.importVoice(files);
      summarizeImport(res);
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  function currentFolderFor(kind: "gemini" | "supernote" | "voice"): string {
    if (!settings) return "";
    if (kind === "gemini") return settings.gemini_drive_folder || settings.detected_gemini_folder || "";
    if (kind === "supernote") return settings.supernote_drive_folder || settings.detected_supernote_folder || "";
    return settings.voice_drive_folder || settings.detected_voice_folder || "";
  }

  function setFolderFor(kind: "gemini" | "supernote" | "voice", val: string) {
    if (!settings) return;
    if (kind === "gemini") setSettings({ ...settings, gemini_drive_folder: val });
    else if (kind === "supernote") setSettings({ ...settings, supernote_drive_folder: val });
    else setSettings({ ...settings, voice_drive_folder: val });
  }

  async function handleChooseFolder(kind: "gemini" | "supernote" | "voice"): Promise<string | null> {
    setBusy(true);
    setMessage(null);
    try {
      const res = await api.pickFolder(kind);
      if (res.cancelled || !res.folder) return null;
      setSettings(res.settings);
      setMessage(`Selected folder: ${res.folder}`);
      return res.folder;
    } catch (e) {
      setMessage(String(e));
      return null;
    } finally {
      setBusy(false);
    }
  }

  async function handleSync(kind: "gemini" | "supernote" | "voice") {
    let folder = currentFolderFor(kind).trim();
    if (!folder) {
      // Prompt user to choose a folder natively in Finder first instead of failing!
      const picked = await handleChooseFolder(kind);
      if (!picked) return;
      folder = picked;
    }
    setBusy(true);
    setMessage(null);
    try {
      const res =
        kind === "gemini"
          ? await api.syncGemini(folder)
          : kind === "supernote"
            ? await api.syncSupernote(folder)
            : await api.syncVoice(folder);
      summarizeImport(res);
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleSaveSettings(clearKey = false) {
    if (!settings) return;
    setBusy(true);
    setMessage(null);
    setLastImport(null);
    try {
      const saved = await api.saveSettings({
        ai_provider: settings.ai_provider,
        gemini_api_key: !clearKey && newGeminiKey.trim() ? newGeminiKey.trim() : undefined,
        clear_gemini_api_key: clearKey,
        gemini_model: settings.gemini_model,
        ollama_url: settings.ollama_url,
        ollama_model: settings.ollama_model,
        gemini_drive_folder: settings.gemini_drive_folder,
        supernote_drive_folder: settings.supernote_drive_folder,
        voice_drive_folder: settings.voice_drive_folder,
      });
      setSettings(saved);
      setNewGeminiKey("");
      setMessage(clearKey ? "Gemini API key cleared." : "Settings saved.");
    } catch (e) {
      setMessage(String(e));
    } finally {
      setBusy(false);
    }
  }

  async function handleReindex() {
    setBusy(true);
    setMessage(null);
    try {
      const res = await api.reindexVault();
      setMessage(`Vault re-indexed (${res.indexed_notes} notes).`);
      onImported();
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-panel" style={{ maxWidth: 640 }} onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <div style={{ fontWeight: 600, fontSize: 15.5 }}>Imports & Settings</div>
          <button className="btn btn-sm btn-ghost" onClick={onClose}>
            <X size={16} />
          </button>
        </div>

        <div className="modal-tabs">
          <button className={`tab-btn ${tab === "granola" ? "active" : ""}`} onClick={() => setTab("granola")}>
            Granola
          </button>
          <button className={`tab-btn ${tab === "supernote" ? "active" : ""}`} onClick={() => setTab("supernote")}>
            Supernote
          </button>
          <button className={`tab-btn ${tab === "gemini" ? "active" : ""}`} onClick={() => setTab("gemini")}>
            Gemini Summaries
          </button>
          <button className={`tab-btn ${tab === "voice" ? "active" : ""}`} onClick={() => setTab("voice")}>
            Voice Notes
          </button>
          <button className={`tab-btn ${tab === "settings" ? "active" : ""}`} onClick={() => setTab("settings")}>
            AI & Vault Settings
          </button>
        </div>

        <div className="modal-body">
          {tab === "granola" && (
            <div>
              <div className="form-field">
                <label>Paste Granola Markdown (Free Plan)</label>
                <input
                  placeholder="Optional meeting title"
                  value={granolaTitle}
                  onChange={(e) => setGranolaTitle(e.target.value)}
                  style={{ marginBottom: 8 }}
                />
                <textarea
                  rows={5}
                  placeholder="Paste Granola meeting notes in Markdown..."
                  value={granolaMd}
                  onChange={(e) => setGranolaMd(e.target.value)}
                />
              </div>
              <button className="btn btn-sm btn-primary" disabled={busy || !granolaMd.trim()} onClick={handleGranolaPaste}>
                Import Granola Markdown
              </button>

              <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "20px 0" }} />

              <div className="form-field">
                <label>Deduplicated Granola CSV Import</label>
                <input
                  type="file"
                  accept=".csv,text/csv"
                  disabled={busy}
                  onChange={(e) => handleGranolaCsv(e.target.files?.[0] || null)}
                />
                <div className="row-meta" style={{ marginTop: 6 }}>
                  Re-importing the same CSV automatically skips previously imported meetings.
                </div>
              </div>
            </div>
          )}

          {tab === "supernote" && (
            <div>
              <div className="form-field">
                <label>Upload Supernote Files (.note, .pdf, .png, .txt)</label>
                <input
                  type="file"
                  multiple
                  accept=".note,.pdf,.png,.jpg,.jpeg,.txt"
                  disabled={busy}
                  onChange={(e) => handleSupernoteUpload(e.target.files)}
                />
                <div className="row-meta" style={{ marginTop: 6 }}>
                  <code>.txt</code> is immediately searchable. <code>.pdf</code> text extraction requires an embedded text layer. <code>.png</code>/<code>.jpg</code> and raw <code>.note</code> files are archived as attachments — add recognized text in the Note Reader to search handwriting.
                </div>
              </div>

              <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "20px 0" }} />

              <div className="form-field">
                <label>Supernote Folder Sync (Google Drive, iCloud, OneDrive, or Local)</label>
                <div style={{ display: "flex", gap: 8, marginBottom: 8 }}>
                  <input
                    placeholder="Choose or paste your Supernote folder path..."
                    value={currentFolderFor("supernote")}
                    onChange={(e) => setFolderFor("supernote", e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn btn-sm"
                    style={{ whiteSpace: "nowrap" }}
                    disabled={busy}
                    onClick={() => handleChooseFolder("supernote")}
                  >
                    <FolderOpen size={14} />
                    Choose Folder…
                  </button>
                </div>
                <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => handleSync("supernote")}>
                  <FolderSync size={14} />
                  {currentFolderFor("supernote") ? "Sync Supernote Folder Now" : "Choose Folder & Sync"}
                </button>
              </div>
            </div>
          )}

          {tab === "gemini" && (
            <div>
              <div className="form-field">
                <label>Upload Gemini Meeting Summaries (.docx, .md, .pdf)</label>
                <input
                  type="file"
                  multiple
                  accept=".docx,.md,.txt,.pdf"
                  disabled={busy}
                  onChange={(e) => handleGeminiUpload(e.target.files)}
                />
              </div>

              <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "20px 0" }} />

              <div className="form-field">
                <label>Meet Recordings Folder Sync (Google Drive, OneDrive, iCloud, or Local)</label>
                <div style={{ display: "flex", gap: 8, marginBottom: 8 }}>
                  <input
                    placeholder="Choose or paste your Meet Recordings folder path..."
                    value={currentFolderFor("gemini")}
                    onChange={(e) => setFolderFor("gemini", e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn btn-sm"
                    style={{ whiteSpace: "nowrap" }}
                    disabled={busy}
                    onClick={() => handleChooseFolder("gemini")}
                  >
                    <FolderOpen size={14} />
                    Choose Folder…
                  </button>
                </div>
                <div className="row-meta" style={{ marginBottom: 10 }}>
                  {settings?.detected_gemini_folder
                    ? `Auto-detected: ${settings.detected_gemini_folder}`
                    : "Tip: Install Google Drive for Desktop to mirror My Drive/Meet Recordings locally, or pick any local/cloud folder."}
                </div>
                <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => handleSync("gemini")}>
                  <Upload size={14} />
                  {currentFolderFor("gemini") ? "Sync Meet Recordings Now" : "Choose Folder & Sync"}
                </button>
              </div>
            </div>
          )}

          {tab === "voice" && (
            <div>
              <div className="form-field">
                <label>Upload Phone Voice Notes (.m4a, .mp3, .wav, .webm, .txt, .md)</label>
                <input
                  type="file"
                  multiple
                  accept=".m4a,.mp3,.wav,.webm,.ogg,.aac,.txt,.md,audio/*"
                  disabled={busy}
                  onChange={(e) => handleVoiceUpload(e.target.files)}
                />
                <div className="row-meta" style={{ marginTop: 6 }}>
                  Audio is archived in <code>Attachments/</code> and auto-transcribed via Gemini Audio (when enabled) or optional local <code>faster-whisper</code>. Dictated <code>.txt</code>/<code>.md</code> files from iOS/Android Shortcuts are indexed immediately.
                </div>
              </div>

              <hr style={{ border: "none", borderTop: "1px solid var(--border)", margin: "20px 0" }} />

              <div className="form-field">
                <label>Voice Notes Folder Sync (<code>ClarityVoice</code> in Google Drive, iCloud, OneDrive, or Local)</label>
                <div style={{ display: "flex", gap: 8, marginBottom: 8 }}>
                  <input
                    placeholder="Choose or paste your ClarityVoice folder path..."
                    value={currentFolderFor("voice")}
                    onChange={(e) => setFolderFor("voice", e.target.value)}
                  />
                  <button
                    type="button"
                    className="btn btn-sm"
                    style={{ whiteSpace: "nowrap" }}
                    disabled={busy}
                    onClick={() => handleChooseFolder("voice")}
                  >
                    <FolderOpen size={14} />
                    Choose Folder…
                  </button>
                </div>
                <button type="button" className="btn btn-sm btn-primary" disabled={busy} onClick={() => handleSync("voice")}>
                  <Mic size={14} />
                  {currentFolderFor("voice") ? "Sync Voice Notes Folder Now" : "Choose Folder & Sync"}
                </button>
              </div>
            </div>
          )}

          {tab === "settings" && settings && (
            <div>
              <div className="form-field">
                <label>Vault Path (Obsidian-compatible Markdown)</label>
                <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                  <input value={settings.vault_path} readOnly style={{ background: "var(--bg-subtle)" }} />
                  <button className="btn btn-sm" disabled={busy} onClick={handleReindex}>
                    <RefreshCw size={13} />
                    Re-index
                  </button>
                </div>
              </div>

              <div className="form-field">
                <label>AI Engine (Works Offline by Default)</label>
                <select
                  value={settings.ai_provider}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      ai_provider: e.target.value as SettingsData["ai_provider"],
                    })
                  }
                >
                  <option value="offline">Offline (Local FTS5 + Heuristic Extraction)</option>
                  <option value="gemini">Gemini API (Optional)</option>
                  <option value="ollama">Local Ollama (Optional)</option>
                </select>
              </div>

              {settings.ai_provider === "gemini" && (
                <>
                  <div className="notice-box" style={{ marginBottom: 14, marginTop: 0 }}>
                    <div style={{ display: "flex", alignItems: "center", gap: 6, fontWeight: 600, marginBottom: 4 }}>
                      <ShieldAlert size={14} />
                      What gets sent to Google when Gemini API is enabled
                    </div>
                    <div style={{ fontSize: 12.5, color: "var(--ink-muted)" }}>
                      • <strong>Dump &amp; Organize / Imports</strong>: the text of the note being organized (up to 8,000 chars).<br />
                      • <strong>Ask Clarity</strong>: your question and snippets from the top matching notes.<br />
                      • <strong>Weekly Digest &amp; Prep Brief</strong>: recent or topic-matching note titles, summaries, and related open items.<br />
                      Raw binary attachments (images, PDFs, <code>.note</code> files) and unrelated vault notes are never sent.
                    </div>
                  </div>
                  <div className="form-field">
                    <label>
                      Gemini API Key{" "}
                      {settings.gemini_api_key_configured ? (
                        <span className="pill" style={{ marginLeft: 6 }}>
                          Configured ({settings.gemini_api_key_preview})
                        </span>
                      ) : (
                        <span className="pill" style={{ marginLeft: 6 }}>Not configured</span>
                      )}
                    </label>
                    <div style={{ display: "flex", gap: 8 }}>
                      <input
                        type="password"
                        placeholder={
                          settings.gemini_api_key_configured
                            ? "Enter a new key to replace existing key..."
                            : "AIza..."
                        }
                        value={newGeminiKey}
                        onChange={(e) => setNewGeminiKey(e.target.value)}
                      />
                      {settings.gemini_api_key_configured && (
                        <button
                          className="btn btn-sm"
                          disabled={busy}
                          onClick={() => handleSaveSettings(true)}
                        >
                          Clear
                        </button>
                      )}
                    </div>
                  </div>
                  <div className="form-field">
                    <label>Gemini Model</label>
                    <input
                      value={settings.gemini_model}
                      onChange={(e) => setSettings({ ...settings, gemini_model: e.target.value })}
                    />
                  </div>
                </>
              )}

              {settings.ai_provider === "ollama" && (
                <>
                  <div className="form-field">
                    <label>Ollama Base URL</label>
                    <input
                      value={settings.ollama_url}
                      onChange={(e) => setSettings({ ...settings, ollama_url: e.target.value })}
                    />
                  </div>
                  <div className="form-field">
                    <label>Ollama Model</label>
                    <input
                      value={settings.ollama_model}
                      onChange={(e) => setSettings({ ...settings, ollama_model: e.target.value })}
                    />
                  </div>
                </>
              )}

              <div className="form-field">
                <label>Google Drive Meet Recordings Folder</label>
                <input
                  placeholder="~/Library/CloudStorage/GoogleDrive-.../My Drive/Meet Recordings"
                  value={settings.gemini_drive_folder}
                  onChange={(e) => setSettings({ ...settings, gemini_drive_folder: e.target.value })}
                />
              </div>

              <div className="form-field">
                <label>Google Drive Supernote Folder</label>
                <input
                  placeholder="~/Library/CloudStorage/GoogleDrive-.../My Drive/Supernote"
                  value={settings.supernote_drive_folder}
                  onChange={(e) => setSettings({ ...settings, supernote_drive_folder: e.target.value })}
                />
              </div>

              <div className="form-field">
                <label>Google Drive Voice Notes Folder</label>
                <input
                  placeholder="~/Library/CloudStorage/GoogleDrive-.../My Drive/ClarityVoice"
                  value={settings.voice_drive_folder}
                  onChange={(e) => setSettings({ ...settings, voice_drive_folder: e.target.value })}
                />
              </div>

              <button className="btn btn-sm btn-primary" disabled={busy} onClick={() => handleSaveSettings(false)}>
                Save Settings
              </button>
            </div>
          )}

          {message && (
            <div className="notice-box">
              <div>{message}</div>
              {lastImport?.searchability_summary && (
                <div className="row-meta" style={{ marginTop: 6 }}>
                  Searchability: {lastImport.searchability_summary}
                </div>
              )}
              {lastImport?.items && lastImport.items.length > 0 && (
                <div style={{ display: "flex", flexDirection: "column", gap: 6, marginTop: 10 }}>
                  {lastImport.items.map((item) => (
                    <div
                      key={item.note_id}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: 8,
                        paddingTop: 6,
                        borderTop: "1px solid var(--border)",
                      }}
                    >
                      <div>
                        <div style={{ fontSize: 13, fontWeight: 500 }}>{item.title}</div>
                        <div className="row-meta">{item.detail}</div>
                      </div>
                      {item.searchable_level !== "full_text" ? (
                        <button
                          className="btn btn-sm btn-primary"
                          onClick={() => {
                            onClose();
                            const targetTab: ReaderTab =
                              lastImport.source.includes("voice") ? "voice" : "supernote";
                            onOpenNote(item.note_id, targetTab);
                          }}
                        >
                          {lastImport.source.includes("voice") ? "Add transcript" : "Add recognized text"}
                        </button>
                      ) : (
                        <button
                          className="btn btn-sm"
                          onClick={() => {
                            onClose();
                            onOpenNote(item.note_id, "clarity");
                          }}
                        >
                          Open
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
