import type {
  AskResponse,
  DigestData,
  ImportResult,
  NoteDetail,
  NoteSummary,
  OutstandingData,
  PrepBriefData,
  SettingsData,
  TaskItem,
} from "./types";

let cachedSessionToken: string | null = null;

async function getSessionToken(forceRefresh = false): Promise<string> {
  if (cachedSessionToken && !forceRefresh) return cachedSessionToken;
  const res = await fetch("/api/session");
  if (!res.ok) throw new Error("Failed to establish local Clarity session.");
  const data = (await res.json()) as { token: string };
  cachedSessionToken = data.token;
  return cachedSessionToken;
}

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method || "GET").toUpperCase();
  const isWrite = method === "POST" || method === "PUT" || method === "PATCH" || method === "DELETE";

  const execute = async (forceRefresh = false) => {
    const headers = new Headers(init?.headers || undefined);
    if (isWrite) {
      const token = await getSessionToken(forceRefresh);
      headers.set("X-Clarity-Token", token);
    }
    return fetch(path, { ...init, headers });
  };

  let res = await execute(false);
  if (res.status === 403 && isWrite) {
    // Handle server restart issuing a fresh local session token
    res = await execute(true);
  }
  if (!res.ok) {
    let msg = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) msg = String(body.detail);
    } catch {
      // ignore
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  ask(query: string): Promise<AskResponse> {
    return req("/api/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query }),
    });
  },

  dump(content: string, status: "inbox" | "organized" = "inbox"): Promise<NoteDetail> {
    return req("/api/dump", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ content, status, source: "manual" }),
    });
  },

  getOutstanding(): Promise<OutstandingData> {
    return req("/api/outstanding");
  },

  listNotes(params?: { category?: string; status?: string; q?: string }): Promise<{ notes: NoteSummary[] }> {
    const qs = new URLSearchParams();
    if (params?.category && params.category !== "All") qs.set("category", params.category);
    if (params?.status) qs.set("status", params.status);
    if (params?.q) qs.set("q", params.q);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return req(`/api/notes${suffix}`);
  },

  getNote(id: string): Promise<NoteDetail> {
    return req(`/api/notes/${encodeURIComponent(id)}`);
  },

  saveRawMarkdown(id: string, raw_markdown: string): Promise<NoteDetail> {
    return req(`/api/notes/${encodeURIComponent(id)}/raw`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ raw_markdown }),
    });
  },

  saveSupernoteText(id: string, supernote_content: string): Promise<NoteDetail> {
    return req(`/api/notes/${encodeURIComponent(id)}/supernote`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ supernote_content }),
    });
  },

  updateNote(
    id: string,
    updates: {
      title?: string;
      category?: string;
      tags?: string[];
      clarity_summary?: string;
      gemini_content?: string;
      granola_content?: string;
      supernote_content?: string;
      voice_content?: string;
    }
  ): Promise<NoteDetail> {
    return req(`/api/notes/${encodeURIComponent(id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(updates),
    });
  },

  organizeNote(id: string): Promise<NoteDetail> {
    return req(`/api/notes/${encodeURIComponent(id)}/organize`, { method: "POST" });
  },

  reorganizeNote(id: string): Promise<NoteDetail> {
    return req(`/api/notes/${encodeURIComponent(id)}/reorganize`, { method: "POST" });
  },

  mergeNotes(source_note_id: string, target_note_id: string): Promise<NoteDetail> {
    return req("/api/notes/merge", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ source_note_id, target_note_id }),
    });
  },

  deleteNote(id: string): Promise<{ deleted: boolean }> {
    return req(`/api/notes/${encodeURIComponent(id)}`, { method: "DELETE" });
  },

  addTask(text: string, due_date?: string): Promise<TaskItem> {
    return req("/api/tasks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, due_date: due_date || null }),
    });
  },

  toggleTask(id: string): Promise<{ id: string; completed: boolean }> {
    return req(`/api/tasks/${encodeURIComponent(id)}/toggle`, { method: "POST" });
  },

  updateTaskDueDate(id: string, due_date: string | null): Promise<{ id: string; due_date: string | null }> {
    return req(`/api/tasks/${encodeURIComponent(id)}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ due_date }),
    });
  },

  deleteTask(id: string): Promise<{ deleted: boolean }> {
    return req(`/api/tasks/${encodeURIComponent(id)}`, { method: "DELETE" });
  },

  toggleWaiting(id: string): Promise<{ id: string; resolved: boolean }> {
    return req(`/api/waiting/${encodeURIComponent(id)}/toggle`, { method: "POST" });
  },

  resolveQuestion(id: string, resolution: string): Promise<{ id: string; resolved: boolean }> {
    return req(`/api/questions/${encodeURIComponent(id)}/resolve`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ resolution }),
    });
  },

  getDigest(days = 7): Promise<DigestData> {
    return req(`/api/digest?days=${days}`);
  },

  generatePrepBrief(topic: string): Promise<PrepBriefData> {
    return req("/api/digest/prep-brief", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ topic }),
    });
  },

  importGranolaMarkdown(markdown: string, title?: string): Promise<ImportResult> {
    const fd = new FormData();
    fd.append("markdown", markdown);
    if (title) fd.append("title", title);
    return req("/api/import/granola/markdown", { method: "POST", body: fd });
  },

  importGranolaCsv(file: File): Promise<ImportResult> {
    const fd = new FormData();
    fd.append("file", file);
    return req("/api/import/granola/csv", { method: "POST", body: fd });
  },

  importSupernote(files: FileList | File[]): Promise<ImportResult> {
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    return req("/api/import/supernote", { method: "POST", body: fd });
  },

  importGemini(files: FileList | File[]): Promise<ImportResult> {
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    return req("/api/import/gemini", { method: "POST", body: fd });
  },

  importVoice(files: FileList | File[]): Promise<ImportResult> {
    const fd = new FormData();
    Array.from(files).forEach((f) => fd.append("files", f));
    return req("/api/import/voice", { method: "POST", body: fd });
  },

  pickFolder(
    kind: "gemini" | "supernote" | "voice"
  ): Promise<{ cancelled: boolean; folder: string; settings: SettingsData }> {
    return req("/api/folders/pick", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ kind }),
    });
  },

  syncGemini(folder_path?: string): Promise<ImportResult> {
    return req("/api/sync/gemini", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder_path: folder_path || null }),
    });
  },

  syncSupernote(folder_path?: string): Promise<ImportResult> {
    return req("/api/sync/supernote", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder_path: folder_path || null }),
    });
  },

  syncVoice(folder_path?: string): Promise<ImportResult> {
    return req("/api/sync/voice", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder_path: folder_path || null }),
    });
  },

  reindexVault(): Promise<{ indexed_notes: number }> {
    return req("/api/vault/reindex", { method: "POST" });
  },

  getSettings(): Promise<SettingsData> {
    return req("/api/settings");
  },

  saveSettings(
    updates: Partial<SettingsData> & {
      gemini_api_key?: string;
      clear_gemini_api_key?: boolean;
    }
  ): Promise<SettingsData> {
    return req("/api/settings", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(updates),
    });
  },
};
