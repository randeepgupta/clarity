from __future__ import annotations

from typing import Literal
from pydantic import BaseModel, Field


Category = Literal["Meeting", "Idea", "Architecture", "Research", "Supernote"]
NoteStatus = Literal["inbox", "organized"]
AIProvider = Literal["offline", "gemini", "ollama"]


class TaskItem(BaseModel):
    id: str
    note_id: str | None = None
    note_title: str | None = None
    text: str
    completed: bool = False
    due_date: str | None = None
    created_at: str = ""


class WaitingOnItem(BaseModel):
    id: str
    note_id: str | None = None
    note_title: str | None = None
    owner: str = "Someone"
    text: str
    resolved: bool = False
    created_at: str = ""


class OpenQuestionItem(BaseModel):
    id: str
    note_id: str | None = None
    note_title: str | None = None
    question: str
    resolved: bool = False
    resolution: str = ""
    created_at: str = ""


class NoteSummary(BaseModel):
    id: str
    title: str
    date: str
    category: str = "Idea"
    status: str = "organized"
    sources: list[str] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    attendees: list[str] = Field(default_factory=list)
    summary: str = ""
    file_path: str = ""
    updated_at: str = ""
    suggested_merge_id: str | None = None
    suggested_merge_title: str | None = None


class NoteDetail(NoteSummary):
    clarity_summary: str = ""
    gemini_content: str = ""
    granola_content: str = ""
    supernote_content: str = ""
    voice_content: str = ""
    attachments: list[str] = Field(default_factory=list)
    tasks: list[TaskItem] = Field(default_factory=list)
    waiting_on: list[WaitingOnItem] = Field(default_factory=list)
    open_questions: list[OpenQuestionItem] = Field(default_factory=list)
    raw_markdown: str = ""


class DumpRequest(BaseModel):
    content: str
    title: str | None = None
    category: str | None = None
    source: str = "manual"
    status: NoteStatus = "inbox"
    date: str | None = None


class AskRequest(BaseModel):
    query: str
    limit: int = 8


class Citation(BaseModel):
    note_id: str
    title: str
    date: str
    category: str
    snippet: str


class AskResponse(BaseModel):
    query: str
    answer: str
    provider: str
    citations: list[Citation] = Field(default_factory=list)


class MergeRequest(BaseModel):
    source_note_id: str
    target_note_id: str


class QuickTaskRequest(BaseModel):
    text: str
    due_date: str | None = None
    note_id: str | None = None


class UpdateTaskRequest(BaseModel):
    due_date: str | None = None


class QuickWaitingRequest(BaseModel):
    owner: str
    text: str
    note_id: str | None = None


class ResolveQuestionRequest(BaseModel):
    resolution: str = ""


class RawMarkdownUpdate(BaseModel):
    raw_markdown: str


class SupernoteTextUpdate(BaseModel):
    supernote_content: str


class NoteUpdateRequest(BaseModel):
    title: str | None = None
    category: Category | None = None
    tags: list[str] | None = None
    clarity_summary: str | None = None
    gemini_content: str | None = None
    granola_content: str | None = None
    supernote_content: str | None = None
    voice_content: str | None = None


class SettingsUpdate(BaseModel):
    ai_provider: AIProvider | None = None
    gemini_api_key: str | None = None
    clear_gemini_api_key: bool = False
    gemini_model: str | None = None
    ollama_url: str | None = None
    ollama_model: str | None = None
    gemini_drive_folder: str | None = None
    supernote_drive_folder: str | None = None
    voice_drive_folder: str | None = None


class PrepBriefRequest(BaseModel):
    topic: str


class SyncFolderRequest(BaseModel):
    folder_path: str | None = None


class PickFolderRequest(BaseModel):
    kind: Literal["gemini", "supernote", "voice"]


class ImportedItemStatus(BaseModel):
    note_id: str
    title: str
    filename: str = ""
    searchable_level: Literal["full_text", "partial_text", "metadata_only"] = "full_text"
    detail: str = ""


class ImportResult(BaseModel):
    source: str
    imported: int = 0
    skipped_duplicates: int = 0
    errors: list[str] = Field(default_factory=list)
    note_ids: list[str] = Field(default_factory=list)
    items: list[ImportedItemStatus] = Field(default_factory=list)
    searchability_summary: str = ""
