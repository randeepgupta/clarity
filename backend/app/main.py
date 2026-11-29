from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .ai_engine import (
    merge_two_notes,
    synthesize_ask_clarity,
    synthesize_meeting_prep_brief,
    synthesize_weekly_digest,
)
from .config import ClarityConfig, config
from .database import ClarityDB
from .importers import (
    _create_note_from_source,
    import_gemini_file,
    import_granola_csv,
    import_granola_markdown,
    import_supernote_file,
    sync_folder,
)
from .markdown_store import MarkdownVaultStore
from .models import (
    AskRequest,
    AskResponse,
    Citation,
    DumpRequest,
    MergeRequest,
    PrepBriefRequest,
    QuickTaskRequest,
    RawMarkdownUpdate,
    ResolveQuestionRequest,
    SettingsUpdate,
    UpdateTaskRequest,
)


def create_app(cfg: ClarityConfig | None = None) -> FastAPI:
    app_cfg = cfg or config
    app_cfg.ensure_dirs()
    store = MarkdownVaultStore(app_cfg)
    db = ClarityDB(app_cfg, store)
    db.sync_from_vault()

    app = FastAPI(title="Clarity", version="0.1.0")
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Expose state for tests
    app.state.cfg = app_cfg
    app.state.store = store
    app.state.db = db

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        settings = app_cfg.load_settings()
        return {
            "status": "ok",
            "vault_path": str(app_cfg.vault_path),
            "ai_provider": settings.get("ai_provider", "offline"),
        }

    @app.post("/api/vault/reindex")
    async def reindex_vault() -> dict[str, Any]:
        count = db.sync_from_vault()
        return {"indexed_notes": count}

    @app.post("/api/ask", response_model=AskResponse)
    async def ask_clarity(req: AskRequest) -> AskResponse:
        q = req.query.strip()
        if not q:
            raise HTTPException(status_code=400, detail="Query cannot be empty.")
        settings = app_cfg.load_settings()
        hits = db.search_fts(q, limit=req.limit)
        answer, provider = await synthesize_ask_clarity(q, hits, settings)
        citations = [
            Citation(
                note_id=h["note_id"],
                title=h["title"],
                date=h["date"],
                category=h["category"],
                snippet=h["snippet"],
            )
            for h in hits[:6]
        ]
        return AskResponse(query=q, answer=answer, provider=provider, citations=citations)

    @app.post("/api/dump")
    async def dump_and_organize(req: DumpRequest) -> dict[str, Any]:
        if not req.content.strip():
            raise HTTPException(status_code=400, detail="Content cannot be empty.")
        settings = app_cfg.load_settings()
        saved = await _create_note_from_source(
            db=db,
            store=store,
            settings=settings,
            source=req.source or "manual",
            raw_content=req.content.strip(),
            title_hint=req.title,
            date_str=req.date,
            category_hint=req.category,
            status=req.status,
        )
        return db.get_note(saved["id"]) or saved

    @app.get("/api/outstanding")
    async def get_outstanding() -> dict[str, Any]:
        return db.get_outstanding()

    @app.get("/api/notes")
    async def list_notes(
        category: str | None = Query(default=None),
        status: str | None = Query(default=None),
        q: str | None = Query(default=None),
    ) -> dict[str, Any]:
        notes = db.list_notes(category=category, status=status, q=q)
        return {"notes": notes}

    @app.get("/api/notes/{note_id}")
    async def get_note(note_id: str) -> dict[str, Any]:
        note = db.get_note(note_id)
        if not note:
            raise HTTPException(status_code=404, detail="Note not found.")
        return note

    @app.put("/api/notes/{note_id}/raw")
    async def update_note_raw(note_id: str, payload: RawMarkdownUpdate) -> dict[str, Any]:
        note = db.get_note(note_id)
        if not note:
            raise HTTPException(status_code=404, detail="Note not found.")
        saved = store.write_raw_markdown(Path(note["file_path"]), payload.raw_markdown)
        db.upsert_note(saved)
        return db.get_note(saved["id"]) or saved

    @app.post("/api/notes/{note_id}/organize")
    async def mark_organized(note_id: str) -> dict[str, Any]:
        note = db.get_note(note_id)
        if not note:
            raise HTTPException(status_code=404, detail="Note not found.")
        note["status"] = "organized"
        saved = store.save_note(note, Path(note["file_path"]))
        db.upsert_note(saved)
        return db.get_note(saved["id"]) or saved

    @app.post("/api/notes/merge")
    async def merge_notes(req: MergeRequest) -> dict[str, Any]:
        if req.source_note_id == req.target_note_id:
            raise HTTPException(status_code=400, detail="Cannot merge a note into itself.")
        src = db.get_note(req.source_note_id)
        tgt = db.get_note(req.target_note_id)
        if not src or not tgt:
            raise HTTPException(status_code=404, detail="Source or target note not found.")
        merged = merge_two_notes(src, tgt)
        saved = store.save_note(merged, Path(tgt["file_path"]))
        db.upsert_note(saved)
        db.delete_note(src["id"])
        return db.get_note(saved["id"]) or saved

    @app.delete("/api/notes/{note_id}")
    async def delete_note(note_id: str) -> dict[str, Any]:
        ok = db.delete_note(note_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Note not found.")
        return {"deleted": True, "id": note_id}

    @app.post("/api/tasks")
    async def create_task(req: QuickTaskRequest) -> dict[str, Any]:
        if not req.text.strip():
            raise HTTPException(status_code=400, detail="Task text cannot be empty.")
        return db.add_quick_task(req.text.strip(), due_date=req.due_date, note_id=req.note_id)

    @app.post("/api/tasks/{task_id}/toggle")
    async def toggle_task(task_id: str) -> dict[str, Any]:
        res = db.toggle_task(task_id)
        if not res:
            raise HTTPException(status_code=404, detail="Task not found.")
        return res

    @app.patch("/api/tasks/{task_id}")
    async def update_task(task_id: str, req: UpdateTaskRequest) -> dict[str, Any]:
        res = db.update_task_due_date(task_id, req.due_date)
        if not res:
            raise HTTPException(status_code=404, detail="Task not found.")
        return res

    @app.post("/api/waiting/{waiting_id}/toggle")
    async def toggle_waiting(waiting_id: str) -> dict[str, Any]:
        res = db.toggle_waiting(waiting_id)
        if not res:
            raise HTTPException(status_code=404, detail="Waiting item not found.")
        return res

    @app.post("/api/questions/{question_id}/resolve")
    async def resolve_question(question_id: str, req: ResolveQuestionRequest) -> dict[str, Any]:
        res = db.resolve_question(question_id, resolution=req.resolution)
        if not res:
            raise HTTPException(status_code=404, detail="Question not found.")
        return res

    @app.get("/api/digest")
    async def get_digest(days: int = Query(default=7, ge=1, le=90)) -> dict[str, Any]:
        settings = app_cfg.load_settings()
        recent = db.get_recent_notes(days=days)
        outstanding = db.get_outstanding()
        digest = await synthesize_weekly_digest(recent, outstanding, days=days, settings=settings)
        digest["suggested_topics"] = db.get_topics(limit=10)
        return digest

    @app.post("/api/digest/prep-brief")
    async def generate_prep_brief(req: PrepBriefRequest) -> dict[str, Any]:
        topic = req.topic.strip()
        if not topic:
            raise HTTPException(status_code=400, detail="Topic cannot be empty.")
        settings = app_cfg.load_settings()
        hits = db.search_fts(topic, limit=8)
        outstanding = db.get_outstanding()
        return await synthesize_meeting_prep_brief(topic, hits, outstanding, settings=settings)

    @app.post("/api/import/granola/markdown")
    async def api_import_granola_md(
        markdown: str = Form(...),
        title: str | None = Form(default=None),
        date: str | None = Form(default=None),
    ) -> dict[str, Any]:
        settings = app_cfg.load_settings()
        return await import_granola_markdown(
            db=db, store=store, settings=settings, markdown_text=markdown, title=title, date_str=date
        )

    @app.post("/api/import/granola/csv")
    async def api_import_granola_csv(file: UploadFile = File(...)) -> dict[str, Any]:
        settings = app_cfg.load_settings()
        data = await file.read()
        return await import_granola_csv(db=db, store=store, settings=settings, csv_bytes=data)

    @app.post("/api/import/supernote")
    async def api_import_supernote(files: list[UploadFile] = File(...)) -> dict[str, Any]:
        settings = app_cfg.load_settings()
        total_imp = 0
        total_skip = 0
        errors: list[str] = []
        note_ids: list[str] = []
        for f in files:
            data = await f.read()
            res = await import_supernote_file(
                db=db, store=store, settings=settings, filename=f.filename or "supernote.txt", data=data
            )
            total_imp += res["imported"]
            total_skip += res["skipped_duplicates"]
            errors.extend(res["errors"])
            note_ids.extend(res["note_ids"])
        return {
            "source": "supernote",
            "imported": total_imp,
            "skipped_duplicates": total_skip,
            "errors": errors,
            "note_ids": note_ids,
        }

    @app.post("/api/import/gemini")
    async def api_import_gemini(files: list[UploadFile] = File(...)) -> dict[str, Any]:
        settings = app_cfg.load_settings()
        total_imp = 0
        total_skip = 0
        errors: list[str] = []
        note_ids: list[str] = []
        for f in files:
            data = await f.read()
            res = await import_gemini_file(
                db=db, store=store, settings=settings, filename=f.filename or "gemini.md", data=data
            )
            total_imp += res["imported"]
            total_skip += res["skipped_duplicates"]
            errors.extend(res["errors"])
            note_ids.extend(res["note_ids"])
        return {
            "source": "gemini",
            "imported": total_imp,
            "skipped_duplicates": total_skip,
            "errors": errors,
            "note_ids": note_ids,
        }

    @app.post("/api/sync/gemini")
    async def api_sync_gemini() -> dict[str, Any]:
        settings = app_cfg.load_settings()
        folder = settings.get("gemini_drive_folder") or settings.get("detected_gemini_folder") or ""
        return await sync_folder(db=db, store=store, settings=settings, folder_path=folder, kind="gemini")

    @app.post("/api/sync/supernote")
    async def api_sync_supernote() -> dict[str, Any]:
        settings = app_cfg.load_settings()
        folder = settings.get("supernote_drive_folder") or settings.get("detected_supernote_folder") or ""
        return await sync_folder(db=db, store=store, settings=settings, folder_path=folder, kind="supernote")

    @app.get("/api/settings")
    async def get_settings() -> dict[str, Any]:
        return app_cfg.load_settings()

    @app.put("/api/settings")
    async def update_settings(payload: SettingsUpdate) -> dict[str, Any]:
        return app_cfg.save_settings(payload.model_dump(exclude_none=True))

    @app.get("/api/attachments/{filename}")
    async def get_attachment(filename: str) -> FileResponse:
        safe = Path(filename).name
        target = app_cfg.attachments_dir / safe
        if not target.exists() or not target.is_file():
            raise HTTPException(status_code=404, detail="Attachment not found.")
        return FileResponse(str(target))

    # Serve built frontend if present
    dist_dir = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    if dist_dir.exists() and (dist_dir / "index.html").exists():
        app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="frontend")

    return app


import os

if os.environ.get("CLARITY_SKIP_DEFAULT_APP") != "1":
    app = create_app()
else:
    app = None  # type: ignore[assignment]
