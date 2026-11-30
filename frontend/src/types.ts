export type ViewName = "home" | "today" | "catalog";

export type Category =
  | "All"
  | "Meeting"
  | "Idea"
  | "Architecture"
  | "Research"
  | "Supernote";

export interface TaskItem {
  id: string;
  note_id: string | null;
  note_title?: string | null;
  text: string;
  completed: boolean;
  due_date?: string | null;
  created_at?: string;
}

export interface WaitingOnItem {
  id: string;
  note_id: string | null;
  note_title?: string | null;
  owner: string;
  text: string;
  resolved: boolean;
  created_at?: string;
}

export interface OpenQuestionItem {
  id: string;
  note_id: string | null;
  note_title?: string | null;
  question: string;
  resolved: boolean;
  resolution: string;
  created_at?: string;
}

export interface NoteSummary {
  id: string;
  title: string;
  date: string;
  category: string;
  status: string;
  sources: string[];
  tags: string[];
  attendees: string[];
  summary: string;
  file_path: string;
  updated_at: string;
  suggested_merge_id?: string | null;
  suggested_merge_title?: string | null;
}

export interface NoteDetail extends NoteSummary {
  clarity_summary: string;
  gemini_content: string;
  granola_content: string;
  supernote_content: string;
  voice_content: string;
  attachments: string[];
  tasks: TaskItem[];
  waiting_on: WaitingOnItem[];
  open_questions: OpenQuestionItem[];
  raw_markdown: string;
}

export interface Citation {
  note_id: string;
  title: string;
  date: string;
  category: string;
  snippet: string;
}

export interface AskResponse {
  query: string;
  answer: string;
  provider: string;
  citations: Citation[];
}

export interface OutstandingData {
  inbox: NoteSummary[];
  tasks: TaskItem[];
  waiting_on: WaitingOnItem[];
  open_questions: OpenQuestionItem[];
}

export interface DigestData {
  days: number;
  provider: string;
  synthesis_markdown: string;
  stats: {
    notes_count: number;
    by_category: Record<string, number>;
    open_tasks: number;
    completed_tasks: number;
    waiting_on: number;
    open_questions: number;
  };
  recent_notes: NoteSummary[];
  suggested_topics: string[];
}

export interface PrepBriefData {
  topic: string;
  provider: string;
  brief_markdown: string;
  sources: { note_id: string; title: string; date: string; category: string }[];
  open_tasks: TaskItem[];
  waiting_on: WaitingOnItem[];
  open_questions: OpenQuestionItem[];
}

export interface ImportedItemStatus {
  note_id: string;
  title: string;
  filename: string;
  searchable_level: "full_text" | "partial_text" | "metadata_only";
  detail: string;
}

export interface ImportResult {
  source: string;
  imported: number;
  skipped_duplicates: number;
  errors: string[];
  note_ids: string[];
  items?: ImportedItemStatus[];
  searchability_summary?: string;
}

export interface SettingsData {
  vault_path: string;
  ai_provider: "offline" | "gemini" | "ollama";
  gemini_api_key_configured: boolean;
  gemini_api_key_preview: string;
  gemini_model: string;
  ollama_url: string;
  ollama_model: string;
  gemini_drive_folder: string;
  supernote_drive_folder: string;
  voice_drive_folder: string;
  detected_gemini_folder: string;
  detected_supernote_folder: string;
  detected_voice_folder: string;
}
