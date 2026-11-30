from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import hmac
import os
import secrets
import subprocess
from pathlib import Path
from typing import Any, AsyncIterator

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .ai_engine import (
    merge_two_notes,
    organize_note_content,
    synthesize_ask_clarity,
    synthesize_meeting_prep_brief,
    synthesize_weekly_digest,
)
from .config import ClarityConfig, config
from .database import ClarityDB
from .importers import (
    _create_note_from_source,
    _summarize_searchability,
    import_gemini_file,
    import_granola_csv,
    import_granola_markdown,
    import_supernote_file,
    import_voice_file,
    sync_folder,
)
from .markdown_store import MarkdownVaultStore, make_item_id
from .models import (
    AskRequest,
    AskResponse,
    Citation,
    DumpRequest,
    MergeRequest,
    NoteUpdateRequest,
    PickFolderRequest,
    PrepBriefRequest,
    QuickTaskRequest,
    RawMarkdownUpdate,
    ResolveQuestionRequest,
    SettingsUpdate,
    SupernoteTextUpdate,
    SyncFolderRequest,
    UpdateTaskRequest,
)


DEFAULT_ALLOWED_ORIGINS = [
    "http://127.0.0.1:8765",
    "http://localhost:8765",
    "http://127.0.0.1:5173",
    "http://localhost:5173",
]


def _allowed_origins() -> list[str]:
    extra = os.environ.get("CLARITY_ALLOWED_ORIGINS", "").strip()
    if not extra:
        return list(DEFAULT_ALLOWED_ORIGINS)
    return list(dict.fromkeys(DEFAULT_ALLOWED_ORIGINS + [o.strip() for o in extra.split(",") if o.strip()]))


def create_app(cfg: ClarityConfig | None = None) -> FastAPI:
    app_cfg = cfg or config
    app_cfg.ensure_dirs()
    store = MarkdownVaultStore(app_cfg)
    db = ClarityDB(app_cfg, store)
    db.sync_from_vault()

    session_token = secrets.token_urlsafe(32)
    allowed_origins = _allowed_origins()
    bg_interval = int(os.environ.get("CLARITY_BG_SYNC_SECONDS", "300"))

    async def _periodic_folder_sync_loop() -> None:
        while True:
            await asyncio.sleep(bg_interval)
            try:
                settings = app_cfg.load_settings()
                for kind in ("gemini", "supernote", "voice"):
                    folder = (
                        settings.get(f"{kind}_drive_folder")
                        or settings.get(f"detected_{kind}_folder")
                        or ""
                    ).strip()
                    if folder and Path(folder).expanduser().is_dir():
                        await sync_folder(
                            db=db,
                            store=store,
                            settings=settings,
                            folder_path=folder,
                            kind=kind,
                        )
            except asyncio.CancelledError:
                break
            except Exception:
                pass

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        sync_task: asyncio.Task[None] | None = None
        if bg_interval > 0 and os.environ.get("CLARITY_SKIP_DEFAULT_APP") != "1":
            sync_task = asyncio.create_task(_periodic_folder_sync_loop())
        try:
            yield
        finally:
            if sync_task is not None:
                sync_task.cancel()

    app = FastAPI(title="Clarity", version="0.1.0", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Clarity-Token"],
    )

    @app.middleware("http")
    async def require_session_token_for_writes(request: Request, call_next: Any) -> Any:
        if request.url.path.startswith("/api/") and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            provided = request.headers.get("X-Clarity-Token", "")
            if not provided or not hmac.compare_digest(provided, session_token):
                return JSONResponse(
                    status_code=403,
                    content={"detail": "Missing or invalid X-Clarity-Token for write request."},
                )
        return await call_next(request)

    # Expose state for tests
    app.state.cfg = app_cfg
    app.state.store = store
    app.state.db = db
    app.state.session_token = session_token

    @app.get("/api/session")
    async def get_session() -> dict[str, str]:
        return {"token": session_token}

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

    @app.put("/api/notes/{note_id}/supernote")
    async def update_note_supernote(note_id: str, payload: SupernoteTextUpdate) -> dict[str, Any]:
        note = db.get_note(note_id)
        if not note:
            raise HTTPException(status_code=404, detail="Note not found.")
        note["supernote_content"] = payload.supernote_content.strip()
        if "supernote" not in note["sources"]:
            note["sources"].append("supernote")
        saved = store.save_note(note, Path(note["file_path"]))
        db.upsert_note(saved)
        return db.get_note(saved["id"]) or saved

    @app.patch("/api/notes/{note_id}")
    async def update_note_fields(note_id: str, payload: NoteUpdateRequest) -> dict[str, Any]:
        note = db.get_note(note_id)
        if not note:
            raise HTTPException(status_code=404, detail="Note not found.")
        updates = payload.model_dump(exclude_none=True)
        if "title" in updates and updates["title"].strip():
            note["title"] = updates["title"].strip()
        if "category" in updates:
            note["category"] = updates["category"]
        if "tags" in updates:
            note["tags"] = [t.strip().lstrip("#").lower() for t in updates["tags"] if t.strip()]
        if "clarity_summary" in updates:
            note["clarity_summary"] = updates["clarity_summary"].strip()
        if "gemini_content" in updates:
            note["gemini_content"] = updates["gemini_content"].strip()
            if note["gemini_content"] and "gemini" not in note["sources"]:
                note["sources"].append("gemini")
        if "granola_content" in updates:
            note["granola_content"] = updates["granola_content"].strip()
            if note["granola_content"] and "granola" not in note["sources"]:
                note["sources"].append("granola")
        if "supernote_content" in updates:
            note["supernote_content"] = updates["supernote_content"].strip()
            if note["supernote_content"] and "supernote" not in note["sources"]:
                note["sources"].append("supernote")
        if "voice_content" in updates:
            note["voice_content"] = updates["voice_content"].strip()
            if note["voice_content"] and "voice" not in note["sources"]:
                note["sources"].append("voice")
        saved = store.save_note(note, Path(note["file_path"]))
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

    @app.post("/api/notes/{note_id}/reorganize")
    async def reorganize_note(note_id: str) -> dict[str, Any]:
        note = db.get_note(note_id)
        if not note:
            raise HTTPException(status_code=404, detail="Note not found.")

        existing_summary = (note.get("clarity_summary") or "").strip()
        combined = "\n\n".join(
            part.strip()
            for part in (
                existing_summary,
                note.get("gemini_content") or "",
                note.get("granola_content") or "",
                note.get("supernote_content") or "",
                note.get("voice_content") or "",
                note.get("notes") or "",
            )
            if part and part.strip()
        )
        if not combined:
            combined = (note.get("title") or "").strip()

        settings = app_cfg.load_settings()
        primary_source = (note.get("sources") or ["manual"])[0]
        organized = await organize_note_content(
            combined,
            settings=settings,
            source=primary_source,
            title_hint=note.get("title") or None,
            category_hint=None,
        )

        # Preserve user-edited Clarity Summary lines; only append genuinely new extracted lines
        new_summary = (organized.get("clarity_summary") or "").strip()
        if existing_summary and new_summary:
            existing_norm = {
                line.strip().lstrip("-*• ").lower()
                for line in existing_summary.splitlines()
                if line.strip()
            }
            additions = [
                line
                for line in new_summary.splitlines()
                if line.strip() and line.strip().lstrip("-*• ").lower() not in existing_norm
            ]
            note["clarity_summary"] = (
                f"{existing_summary}\n" + "\n".join(additions) if additions else existing_summary
            ).strip()
        elif new_summary:
            note["clarity_summary"] = new_summary

        note["category"] = organized["category"]
        note["tags"] = sorted(set((note.get("tags") or []) + (organized.get("tags") or [])))[:8]
        note["attendees"] = sorted(set((note.get("attendees") or []) + (organized.get("attendees") or [])))[:12]

        # Reconcile tasks: always preserve completed tasks; replace stale open tasks; skip user-deleted tasks
        dismissed_ids = db.get_dismissed_ids(note_id)
        prev_tasks = {t["text"].strip().lower(): t for t in (note.get("tasks") or [])}
        reconciled_tasks: dict[str, dict[str, Any]] = {
            k: t for k, t in prev_tasks.items() if t.get("completed") and t["id"] not in dismissed_ids
        }
        for t in organized.get("tasks") or []:
            k = t["text"].strip().lower()
            cand_id = make_item_id(note_id, "task", t["text"])
            if k in reconciled_tasks or cand_id in dismissed_ids:
                continue
            prev = prev_tasks.get(k)
            reconciled_tasks[k] = {
                "id": cand_id,
                "note_id": note_id,
                "text": t["text"].strip(),
                "completed": bool(t.get("completed", False)),
                "due_date": t.get("due_date") or (prev.get("due_date") if prev else None),
            }
        note["tasks"] = list(reconciled_tasks.values())

        # Reconcile waiting_on: always preserve resolved items; replace stale open ones
        prev_wait = {
            f"{w.get('owner', 'Someone').strip().lower()}:{w['text'].strip().lower()}": w
            for w in (note.get("waiting_on") or [])
        }
        reconciled_wait: dict[str, dict[str, Any]] = {
            k: w for k, w in prev_wait.items() if w.get("resolved")
        }
        for w in organized.get("waiting_on") or []:
            k = f"{w.get('owner', 'Someone').strip().lower()}:{w['text'].strip().lower()}"
            if k in reconciled_wait:
                continue
            reconciled_wait[k] = {
                "id": make_item_id(note_id, "wait", k),
                "note_id": note_id,
                "owner": w.get("owner") or "Someone",
                "text": w["text"].strip(),
                "resolved": False,
            }
        note["waiting_on"] = list(reconciled_wait.values())

        # Reconcile open_questions: always preserve resolved items; replace stale open ones
        prev_qs = {q["question"].strip().lower(): q for q in (note.get("open_questions") or [])}
        reconciled_qs: dict[str, dict[str, Any]] = {
            k: q for k, q in prev_qs.items() if q.get("resolved")
        }
        for q in organized.get("open_questions") or []:
            k = q["question"].strip().lower()
            if k in reconciled_qs:
                continue
            reconciled_qs[k] = {
                "id": make_item_id(note_id, "q", q["question"]),
                "note_id": note_id,
                "question": q["question"].strip(),
                "resolved": False,
                "resolution": "",
            }
        note["open_questions"] = list(reconciled_qs.values())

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

    @app.delete("/api/tasks/{task_id}")
    async def delete_task(task_id: str) -> dict[str, Any]:
        ok = db.delete_task(task_id)
        if not ok:
            raise HTTPException(status_code=404, detail="Task not found.")
        return {"deleted": True, "id": task_id}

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
        items: list[dict[str, Any]] = []
        for f in files:
            data = await f.read()
            res = await import_supernote_file(
                db=db, store=store, settings=settings, filename=f.filename or "supernote.txt", data=data
            )
            total_imp += res["imported"]
            total_skip += res["skipped_duplicates"]
            errors.extend(res["errors"])
            note_ids.extend(res["note_ids"])
            items.extend(res.get("items") or [])
        return {
            "source": "supernote",
            "imported": total_imp,
            "skipped_duplicates": total_skip,
            "errors": errors,
            "note_ids": note_ids,
            "items": items,
            "searchability_summary": _summarize_searchability(items),
        }

    @app.post("/api/import/gemini")
    async def api_import_gemini(files: list[UploadFile] = File(...)) -> dict[str, Any]:
        settings = app_cfg.load_settings()
        total_imp = 0
        total_skip = 0
        errors: list[str] = []
        note_ids: list[str] = []
        items: list[dict[str, Any]] = []
        for f in files:
            data = await f.read()
            res = await import_gemini_file(
                db=db, store=store, settings=settings, filename=f.filename or "gemini.md", data=data
            )
            total_imp += res["imported"]
            total_skip += res["skipped_duplicates"]
            errors.extend(res["errors"])
            note_ids.extend(res["note_ids"])
            items.extend(res.get("items") or [])
        return {
            "source": "gemini",
            "imported": total_imp,
            "skipped_duplicates": total_skip,
            "errors": errors,
            "note_ids": note_ids,
            "items": items,
            "searchability_summary": _summarize_searchability(items),
        }

    @app.post("/api/import/voice")
    async def api_import_voice(files: list[UploadFile] = File(...)) -> dict[str, Any]:
        settings = app_cfg.load_settings()
        total_imp = 0
        total_skip = 0
        errors: list[str] = []
        note_ids: list[str] = []
        items: list[dict[str, Any]] = []
        for f in files:
            data = await f.read()
            res = await import_voice_file(
                db=db, store=store, settings=settings, filename=f.filename or "voice.m4a", data=data
            )
            total_imp += res["imported"]
            total_skip += res["skipped_duplicates"]
            errors.extend(res["errors"])
            note_ids.extend(res["note_ids"])
            items.extend(res.get("items") or [])
        return {
            "source": "voice",
            "imported": total_imp,
            "skipped_duplicates": total_skip,
            "errors": errors,
            "note_ids": note_ids,
            "items": items,
            "searchability_summary": _summarize_searchability(items),
        }

    @app.post("/api/folders/pick")
    async def api_pick_folder(req: PickFolderRequest) -> dict[str, Any]:
        prompts = {
            "gemini": "Select your Meet Recordings / Gemini summaries folder:",
            "supernote": "Select your Supernote exports folder:",
            "voice": "Select your ClarityVoice / Voice Notes folder:",
        }
        prompt = prompts[req.kind]
        script = f'POSIX path of (choose folder with prompt "{prompt}")'
        try:
            proc = await asyncio.to_thread(
                subprocess.run,
                ["osascript", "-e", script],
                capture_output=True,
                text=True,
                timeout=120,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Could not open macOS folder picker: {exc}")

        if proc.returncode != 0:
            # User cancelled Finder dialog (-128)
            return {"cancelled": True, "folder": "", "settings": app_cfg.public_settings()}

        chosen = proc.stdout.strip().rstrip("/")
        setting_key = f"{req.kind}_drive_folder"
        saved = app_cfg.save_settings({setting_key: chosen})
        return {"cancelled": False, "folder": chosen, "settings": app_cfg.public_settings(saved)}

    @app.post("/api/sync/gemini")
    async def api_sync_gemini(req: SyncFolderRequest | None = None) -> dict[str, Any]:
        if req and req.folder_path is not None and req.folder_path.strip():
            app_cfg.save_settings({"gemini_drive_folder": req.folder_path.strip()})
        settings = app_cfg.load_settings()
        folder = settings.get("gemini_drive_folder") or settings.get("detected_gemini_folder") or ""
        return await sync_folder(db=db, store=store, settings=settings, folder_path=folder, kind="gemini")

    @app.post("/api/sync/supernote")
    async def api_sync_supernote(req: SyncFolderRequest | None = None) -> dict[str, Any]:
        if req and req.folder_path is not None and req.folder_path.strip():
            app_cfg.save_settings({"supernote_drive_folder": req.folder_path.strip()})
        settings = app_cfg.load_settings()
        folder = settings.get("supernote_drive_folder") or settings.get("detected_supernote_folder") or ""
        return await sync_folder(db=db, store=store, settings=settings, folder_path=folder, kind="supernote")

    @app.post("/api/sync/voice")
    async def api_sync_voice(req: SyncFolderRequest | None = None) -> dict[str, Any]:
        if req and req.folder_path is not None and req.folder_path.strip():
            app_cfg.save_settings({"voice_drive_folder": req.folder_path.strip()})
        settings = app_cfg.load_settings()
        folder = settings.get("voice_drive_folder") or settings.get("detected_voice_folder") or ""
        return await sync_folder(db=db, store=store, settings=settings, folder_path=folder, kind="voice")

    @app.get("/api/settings")
    async def get_settings() -> dict[str, Any]:
        return app_cfg.public_settings()

    @app.put("/api/settings")
    async def update_settings(payload: SettingsUpdate) -> dict[str, Any]:
        saved = app_cfg.save_settings(payload.model_dump(exclude_none=True))
        return app_cfg.public_settings(saved)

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
