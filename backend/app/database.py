from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from .config import ClarityConfig
from .markdown_store import (
    MarkdownVaultStore,
    make_item_id,
    parse_markdown_file,
    today_iso,
    utc_now_iso,
)


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS notes (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    date TEXT NOT NULL,
    category TEXT NOT NULL,
    status TEXT NOT NULL,
    sources_json TEXT NOT NULL DEFAULT '[]',
    tags_json TEXT NOT NULL DEFAULT '[]',
    attendees_json TEXT NOT NULL DEFAULT '[]',
    attachments_json TEXT NOT NULL DEFAULT '[]',
    source_hashes_json TEXT NOT NULL DEFAULT '[]',
    extra_frontmatter_json TEXT NOT NULL DEFAULT '{}',
    custom_sections_json TEXT NOT NULL DEFAULT '[]',
    clarity_summary TEXT NOT NULL DEFAULT '',
    gemini_content TEXT NOT NULL DEFAULT '',
    granola_content TEXT NOT NULL DEFAULT '',
    supernote_content TEXT NOT NULL DEFAULT '',
    voice_content TEXT NOT NULL DEFAULT '',
    notes_content TEXT NOT NULL DEFAULT '',
    raw_markdown TEXT NOT NULL DEFAULT '',
    file_path TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE VIRTUAL TABLE IF NOT EXISTS notes_fts USING fts5(
    note_id UNINDEXED,
    title,
    category,
    tags,
    attendees,
    clarity_summary,
    gemini_content,
    granola_content,
    supernote_content,
    notes_content,
    tokenize='unicode61'
);

CREATE TABLE IF NOT EXISTS tasks (
    id TEXT PRIMARY KEY,
    note_id TEXT,
    text TEXT NOT NULL,
    completed INTEGER NOT NULL DEFAULT 0,
    due_date TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS waiting_on (
    id TEXT PRIMARY KEY,
    note_id TEXT,
    owner TEXT NOT NULL DEFAULT 'Someone',
    text TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS open_questions (
    id TEXT PRIMARY KEY,
    note_id TEXT,
    question TEXT NOT NULL,
    resolved INTEGER NOT NULL DEFAULT 0,
    resolution TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS imported_hashes (
    hash TEXT PRIMARY KEY,
    source TEXT NOT NULL,
    note_id TEXT,
    imported_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS dismissed_items (
    id TEXT PRIMARY KEY,
    note_id TEXT,
    created_at TEXT NOT NULL
);
"""


def _sanitize_fts_query(query: str) -> str:
    tokens = re.findall(r"[a-zA-Z0-9_]+", query.lower())
    if not tokens:
        return ""
    # Use OR between terms with prefix matching so partial words & multi-word queries match naturally
    return " OR ".join(f'"{t}"*' for t in tokens[:12])


def _title_similarity(a: str, b: str) -> float:
    sa = set(re.findall(r"[a-z0-9]{3,}", a.lower()))
    sb = set(re.findall(r"[a-z0-9]{3,}", b.lower()))
    if not sa or not sb:
        return 0.0
    inter = len(sa & sb)
    union = len(sa | sb)
    return inter / union if union else 0.0


class ClarityDB:
    def __init__(self, cfg: ClarityConfig, store: MarkdownVaultStore) -> None:
        self.cfg = cfg
        self.store = store
        self.init_db()

    def connect(self) -> sqlite3.Connection:
        self.cfg.ensure_dirs()
        conn = sqlite3.connect(str(self.cfg.db_path))
        conn.row_factory = sqlite3.Row
        return conn

    def init_db(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)
            # Safe schema migration for existing vaults
            cols = {r["name"] for r in conn.execute("PRAGMA table_info(notes)").fetchall()}
            if "extra_frontmatter_json" not in cols:
                conn.execute("ALTER TABLE notes ADD COLUMN extra_frontmatter_json TEXT NOT NULL DEFAULT '{}'")
            if "custom_sections_json" not in cols:
                conn.execute("ALTER TABLE notes ADD COLUMN custom_sections_json TEXT NOT NULL DEFAULT '[]'")
            if "voice_content" not in cols:
                conn.execute("ALTER TABLE notes ADD COLUMN voice_content TEXT NOT NULL DEFAULT ''")
            conn.commit()

    def sync_from_vault(self) -> int:
        """Scan ~/ClarityVault/ Markdown files and sync into SQLite + FTS5."""
        files = self.store.list_markdown_files()
        seen_ids: set[str] = set()
        with self.connect() as conn:
            for path in files:
                try:
                    parsed = parse_markdown_file(path)
                except Exception:
                    continue
                seen_ids.add(parsed["id"])
                self._upsert_note_in_conn(conn, parsed)

            # Remove DB notes whose files were deleted externally in Obsidian
            existing = conn.execute("SELECT id FROM notes").fetchall()
            for row in existing:
                if row["id"] not in seen_ids:
                    nid = row["id"]
                    conn.execute("DELETE FROM notes WHERE id = ?", (nid,))
                    conn.execute("DELETE FROM notes_fts WHERE note_id = ?", (nid,))
                    conn.execute("DELETE FROM tasks WHERE note_id = ?", (nid,))
                    conn.execute("DELETE FROM waiting_on WHERE note_id = ?", (nid,))
                    conn.execute("DELETE FROM open_questions WHERE note_id = ?", (nid,))
            conn.commit()
        return len(seen_ids)

    def _upsert_note_in_conn(self, conn: sqlite3.Connection, note: dict[str, Any]) -> None:
        nid = note["id"]
        custom_sections = note.get("custom_sections") or []
        custom_text = "\n\n".join(
            f"{s.get('heading', '')}\n{s.get('content', '')}".strip()
            for s in custom_sections
            if isinstance(s, dict)
        )
        conn.execute(
            """
            INSERT INTO notes (
                id, title, date, category, status,
                sources_json, tags_json, attendees_json, attachments_json, source_hashes_json,
                extra_frontmatter_json, custom_sections_json,
                clarity_summary, gemini_content, granola_content, supernote_content, voice_content, notes_content,
                raw_markdown, file_path, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                title=excluded.title,
                date=excluded.date,
                category=excluded.category,
                status=excluded.status,
                sources_json=excluded.sources_json,
                tags_json=excluded.tags_json,
                attendees_json=excluded.attendees_json,
                attachments_json=excluded.attachments_json,
                source_hashes_json=excluded.source_hashes_json,
                extra_frontmatter_json=excluded.extra_frontmatter_json,
                custom_sections_json=excluded.custom_sections_json,
                clarity_summary=excluded.clarity_summary,
                gemini_content=excluded.gemini_content,
                granola_content=excluded.granola_content,
                supernote_content=excluded.supernote_content,
                voice_content=excluded.voice_content,
                notes_content=excluded.notes_content,
                raw_markdown=excluded.raw_markdown,
                file_path=excluded.file_path,
                updated_at=excluded.updated_at
            """,
            (
                nid,
                note["title"],
                note["date"],
                note["category"],
                note["status"],
                json.dumps(note.get("sources") or []),
                json.dumps(note.get("tags") or []),
                json.dumps(note.get("attendees") or []),
                json.dumps(note.get("attachments") or []),
                json.dumps(note.get("source_hashes") or []),
                json.dumps(note.get("extra_frontmatter") or {}, default=str),
                json.dumps(custom_sections),
                note.get("clarity_summary") or "",
                note.get("gemini_content") or "",
                note.get("granola_content") or "",
                note.get("supernote_content") or "",
                note.get("voice_content") or "",
                note.get("notes") or "",
                note.get("raw_markdown") or "",
                note["file_path"],
                note.get("created_at") or utc_now_iso(),
                note.get("updated_at") or utc_now_iso(),
            ),
        )
        conn.execute("DELETE FROM notes_fts WHERE note_id = ?", (nid,))
        conn.execute(
            """
            INSERT INTO notes_fts (
                note_id, title, category, tags, attendees,
                clarity_summary, gemini_content, granola_content, supernote_content, notes_content
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                nid,
                note["title"],
                note["category"],
                " ".join(note.get("tags") or []),
                " ".join(note.get("attendees") or []),
                note.get("clarity_summary") or "",
                note.get("gemini_content") or "",
                note.get("granola_content") or "",
                note.get("supernote_content") or "",
                "\n\n".join(filter(None, [note.get("voice_content") or "", note.get("notes") or "", custom_text])),
            ),
        )

        # Sync note-linked tasks, waiting_on, open_questions
        conn.execute("DELETE FROM tasks WHERE note_id = ?", (nid,))
        for t in note.get("tasks") or []:
            conn.execute(
                """
                INSERT OR REPLACE INTO tasks (id, note_id, text, completed, due_date, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    t["id"],
                    nid,
                    t["text"],
                    1 if t.get("completed") else 0,
                    t.get("due_date"),
                    note.get("created_at") or utc_now_iso(),
                ),
            )

        conn.execute("DELETE FROM waiting_on WHERE note_id = ?", (nid,))
        for w in note.get("waiting_on") or []:
            conn.execute(
                """
                INSERT OR REPLACE INTO waiting_on (id, note_id, owner, text, resolved, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    w["id"],
                    nid,
                    w.get("owner") or "Someone",
                    w["text"],
                    1 if w.get("resolved") else 0,
                    note.get("created_at") or utc_now_iso(),
                ),
            )

        conn.execute("DELETE FROM open_questions WHERE note_id = ?", (nid,))
        for q in note.get("open_questions") or []:
            conn.execute(
                """
                INSERT OR REPLACE INTO open_questions (id, note_id, question, resolved, resolution, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    q["id"],
                    nid,
                    q["question"],
                    1 if q.get("resolved") else 0,
                    q.get("resolution") or "",
                    note.get("created_at") or utc_now_iso(),
                ),
            )

        for h in note.get("source_hashes") or []:
            conn.execute(
                """
                INSERT OR IGNORE INTO imported_hashes (hash, source, note_id, imported_at)
                VALUES (?, ?, ?, ?)
                """,
                (h, ",".join(note.get("sources") or ["manual"]), nid, utc_now_iso()),
            )

    def upsert_note(self, note: dict[str, Any]) -> None:
        with self.connect() as conn:
            self._upsert_note_in_conn(conn, note)
            conn.commit()

    def delete_note(self, note_id: str) -> bool:
        note = self.get_note(note_id)
        if not note:
            return False
        self.store.delete_note_file(Path(note["file_path"]))
        with self.connect() as conn:
            conn.execute("DELETE FROM notes WHERE id = ?", (note_id,))
            conn.execute("DELETE FROM notes_fts WHERE note_id = ?", (note_id,))
            conn.execute("DELETE FROM tasks WHERE note_id = ?", (note_id,))
            conn.execute("DELETE FROM waiting_on WHERE note_id = ?", (note_id,))
            conn.execute("DELETE FROM open_questions WHERE note_id = ?", (note_id,))
            conn.commit()
        return True

    def has_imported_hash(self, h: str) -> bool:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM imported_hashes WHERE hash = ?", (h,)
            ).fetchone()
            return row is not None

    def record_imported_hash(self, h: str, source: str, note_id: str) -> None:
        with self.connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO imported_hashes (hash, source, note_id, imported_at)
                VALUES (?, ?, ?, ?)
                """,
                (h, source, note_id, utc_now_iso()),
            )
            conn.commit()

    def _row_to_summary(self, row: sqlite3.Row) -> dict[str, Any]:
        summary = (row["clarity_summary"] or "").strip()
        if not summary:
            fallback = (
                row["gemini_content"]
                or row["granola_content"]
                or row["supernote_content"]
                or row["notes_content"]
                or ""
            ).strip()
            summary = fallback[:220]
        return {
            "id": row["id"],
            "title": row["title"],
            "date": row["date"],
            "category": row["category"],
            "status": row["status"],
            "sources": json.loads(row["sources_json"] or "[]"),
            "tags": json.loads(row["tags_json"] or "[]"),
            "attendees": json.loads(row["attendees_json"] or "[]"),
            "summary": summary[:280],
            "file_path": row["file_path"],
            "updated_at": row["updated_at"],
        }

    def list_notes(
        self,
        category: str | None = None,
        status: str | None = None,
        q: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        with self.connect() as conn:
            if q and q.strip():
                fts = _sanitize_fts_query(q)
                if fts:
                    sql = """
                        SELECT n.*, bm25(notes_fts) AS rank
                        FROM notes_fts
                        JOIN notes n ON n.id = notes_fts.note_id
                        WHERE notes_fts MATCH ?
                    """
                    params: list[Any] = [fts]
                    if category and category != "All":
                        sql += " AND n.category = ?"
                        params.append(category)
                    if status:
                        sql += " AND n.status = ?"
                        params.append(status)
                    sql += " ORDER BY rank ASC, n.date DESC LIMIT ?"
                    params.append(limit)
                    rows = conn.execute(sql, params).fetchall()
                    return [self._row_to_summary(r) for r in rows]

            sql = "SELECT * FROM notes WHERE 1=1"
            params = []
            if category and category != "All":
                sql += " AND category = ?"
                params.append(category)
            if status:
                sql += " AND status = ?"
                params.append(status)
            sql += " ORDER BY date DESC, updated_at DESC LIMIT ?"
            params.append(limit)
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_summary(r) for r in rows]

    def suggest_merge_target(self, inbox_note: dict[str, Any]) -> tuple[str | None, str | None]:
        """Suggest the best existing note to merge an inbox note into (same date / similar title)."""
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, title, date, category, sources_json FROM notes WHERE id != ? ORDER BY date DESC LIMIT 80",
                (inbox_note["id"],),
            ).fetchall()

        best_score = 0.0
        best_id: str | None = None
        best_title: str | None = None
        for r in rows:
            score = _title_similarity(inbox_note["title"], r["title"])
            if r["date"] == inbox_note["date"]:
                score += 0.35
            if r["category"] == inbox_note["category"]:
                score += 0.1
            if score > best_score and score >= 0.45:
                best_score = score
                best_id = r["id"]
                best_title = r["title"]
        return best_id, best_title

    def get_note(self, note_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
            if not row:
                return None
            tasks = conn.execute(
                "SELECT * FROM tasks WHERE note_id = ? ORDER BY completed ASC, created_at ASC",
                (note_id,),
            ).fetchall()
            waiting = conn.execute(
                "SELECT * FROM waiting_on WHERE note_id = ? ORDER BY resolved ASC, created_at ASC",
                (note_id,),
            ).fetchall()
            questions = conn.execute(
                "SELECT * FROM open_questions WHERE note_id = ? ORDER BY resolved ASC, created_at ASC",
                (note_id,),
            ).fetchall()

        return {
            "id": row["id"],
            "title": row["title"],
            "date": row["date"],
            "category": row["category"],
            "status": row["status"],
            "sources": json.loads(row["sources_json"] or "[]"),
            "tags": json.loads(row["tags_json"] or "[]"),
            "attendees": json.loads(row["attendees_json"] or "[]"),
            "attachments": json.loads(row["attachments_json"] or "[]"),
            "source_hashes": json.loads(row["source_hashes_json"] or "[]"),
            "extra_frontmatter": json.loads(row["extra_frontmatter_json"] or "{}"),
            "custom_sections": json.loads(row["custom_sections_json"] or "[]"),
            "summary": (row["clarity_summary"] or "")[:280],
            "clarity_summary": row["clarity_summary"] or "",
            "gemini_content": row["gemini_content"] or "",
            "granola_content": row["granola_content"] or "",
            "supernote_content": row["supernote_content"] or "",
            "voice_content": row["voice_content"] or "",
            "notes": row["notes_content"] or "",
            "raw_markdown": row["raw_markdown"] or "",
            "file_path": row["file_path"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "tasks": [
                {
                    "id": t["id"],
                    "note_id": t["note_id"],
                    "note_title": row["title"],
                    "text": t["text"],
                    "completed": bool(t["completed"]),
                    "due_date": t["due_date"],
                    "created_at": t["created_at"],
                }
                for t in tasks
            ],
            "waiting_on": [
                {
                    "id": w["id"],
                    "note_id": w["note_id"],
                    "note_title": row["title"],
                    "owner": w["owner"],
                    "text": w["text"],
                    "resolved": bool(w["resolved"]),
                    "created_at": w["created_at"],
                }
                for w in waiting
            ],
            "open_questions": [
                {
                    "id": q["id"],
                    "note_id": q["note_id"],
                    "note_title": row["title"],
                    "question": q["question"],
                    "resolved": bool(q["resolved"]),
                    "resolution": q["resolution"],
                    "created_at": q["created_at"],
                }
                for q in questions
            ],
        }

    def search_fts(self, query: str, limit: int = 8) -> list[dict[str, Any]]:
        fts = _sanitize_fts_query(query)
        with self.connect() as conn:
            if not fts:
                rows = conn.execute(
                    "SELECT * FROM notes ORDER BY date DESC, updated_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
                return [
                    {
                        "note_id": r["id"],
                        "title": r["title"],
                        "date": r["date"],
                        "category": r["category"],
                        "snippet": (r["clarity_summary"] or r["granola_content"] or r["gemini_content"] or r["supernote_content"] or "")[:260],
                        "clarity_summary": r["clarity_summary"],
                        "gemini_content": r["gemini_content"],
                        "granola_content": r["granola_content"],
                        "supernote_content": r["supernote_content"],
                        "notes_content": r["notes_content"],
                    }
                    for r in rows
                ]

            rows = conn.execute(
                """
                SELECT n.*,
                       snippet(notes_fts, -1, '', '', '...', 28) AS fts_snippet,
                       bm25(notes_fts) AS rank
                FROM notes_fts
                JOIN notes n ON n.id = notes_fts.note_id
                WHERE notes_fts MATCH ?
                ORDER BY rank ASC, n.date DESC
                LIMIT ?
                """,
                (fts, limit),
            ).fetchall()

        results = []
        for r in rows:
            snippet = (r["fts_snippet"] or r["clarity_summary"] or r["granola_content"] or r["gemini_content"] or "")[:260]
            results.append(
                {
                    "note_id": r["id"],
                    "title": r["title"],
                    "date": r["date"],
                    "category": r["category"],
                    "snippet": snippet.strip(),
                    "clarity_summary": r["clarity_summary"],
                    "gemini_content": r["gemini_content"],
                    "granola_content": r["granola_content"],
                    "supernote_content": r["supernote_content"],
                    "notes_content": r["notes_content"],
                }
            )
        return results

    def get_outstanding(self) -> dict[str, Any]:
        inbox = self.list_notes(status="inbox", limit=50)
        for item in inbox:
            sug_id, sug_title = self.suggest_merge_target(item)
            item["suggested_merge_id"] = sug_id
            item["suggested_merge_title"] = sug_title

        with self.connect() as conn:
            tasks = conn.execute(
                """
                SELECT t.*, n.title AS note_title
                FROM tasks t
                LEFT JOIN notes n ON n.id = t.note_id
                ORDER BY t.completed ASC, t.created_at DESC
                """
            ).fetchall()
            waiting = conn.execute(
                """
                SELECT w.*, n.title AS note_title
                FROM waiting_on w
                LEFT JOIN notes n ON n.id = w.note_id
                ORDER BY w.resolved ASC, w.created_at DESC
                """
            ).fetchall()
            questions = conn.execute(
                """
                SELECT q.*, n.title AS note_title
                FROM open_questions q
                LEFT JOIN notes n ON n.id = q.note_id
                ORDER BY q.resolved ASC, q.created_at DESC
                """
            ).fetchall()

        return {
            "inbox": inbox,
            "tasks": [
                {
                    "id": r["id"],
                    "note_id": r["note_id"],
                    "note_title": r["note_title"],
                    "text": r["text"],
                    "completed": bool(r["completed"]),
                    "due_date": r["due_date"],
                    "created_at": r["created_at"],
                }
                for r in tasks
            ],
            "waiting_on": [
                {
                    "id": r["id"],
                    "note_id": r["note_id"],
                    "note_title": r["note_title"],
                    "owner": r["owner"],
                    "text": r["text"],
                    "resolved": bool(r["resolved"]),
                    "created_at": r["created_at"],
                }
                for r in waiting
            ],
            "open_questions": [
                {
                    "id": r["id"],
                    "note_id": r["note_id"],
                    "note_title": r["note_title"],
                    "question": r["question"],
                    "resolved": bool(r["resolved"]),
                    "resolution": r["resolution"],
                    "created_at": r["created_at"],
                }
                for r in questions
            ],
        }

    def add_quick_task(self, text: str, due_date: str | None = None, note_id: str | None = None) -> dict[str, Any]:
        if note_id:
            note = self.get_note(note_id)
            if note:
                new_task = {
                    "id": make_item_id(note_id, "task", text),
                    "note_id": note_id,
                    "text": text.strip(),
                    "completed": False,
                    "due_date": due_date,
                }
                note["tasks"].append(new_task)
                saved = self.store.save_note(note, Path(note["file_path"]))
                self.upsert_note(saved)
                return {**new_task, "note_title": saved["title"], "created_at": utc_now_iso()}

        # Standalone quick task persisted in SQLite AND in ~/ClarityVault/Notes/quick-tasks.md
        quick_path = self.cfg.notes_dir / "quick-tasks.md"
        if quick_path.exists():
            qnote = parse_markdown_file(quick_path)
        else:
            qnote = {
                "id": "quick-tasks",
                "title": "Quick Tasks",
                "date": today_iso(),
                "category": "Idea",
                "status": "organized",
                "sources": ["manual"],
                "tags": ["tasks"],
                "attendees": [],
                "attachments": [],
                "source_hashes": [],
                "clarity_summary": "Quick tasks captured from Outstanding.",
                "tasks": [],
                "waiting_on": [],
                "open_questions": [],
            }
        new_task = {
            "id": make_item_id(qnote["id"], "task", text),
            "note_id": qnote["id"],
            "text": text.strip(),
            "completed": False,
            "due_date": due_date,
        }
        qnote["tasks"].append(new_task)
        saved = self.store.save_note(qnote, quick_path if quick_path.exists() else None)
        # Ensure file is named quick-tasks.md
        if Path(saved["file_path"]).name != "quick-tasks.md":
            Path(saved["file_path"]).rename(quick_path)
            saved["file_path"] = str(quick_path)
        self.upsert_note(saved)
        return {**new_task, "note_title": saved["title"], "created_at": utc_now_iso()}

    def toggle_task(self, task_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return None
        new_completed = not bool(row["completed"])
        note_id = row["note_id"]
        if note_id:
            note = self.get_note(note_id)
            if note:
                for t in note["tasks"]:
                    if t["id"] == task_id:
                        t["completed"] = new_completed
                saved = self.store.save_note(note, Path(note["file_path"]))
                self.upsert_note(saved)
                return {
                    "id": task_id,
                    "note_id": note_id,
                    "text": row["text"],
                    "completed": new_completed,
                    "due_date": row["due_date"],
                }
        with self.connect() as conn:
            conn.execute("UPDATE tasks SET completed = ? WHERE id = ?", (1 if new_completed else 0, task_id))
            conn.commit()
        return {"id": task_id, "completed": new_completed, "text": row["text"]}

    def update_task_due_date(self, task_id: str, due_date: str | None) -> dict[str, Any] | None:
        clean_due = due_date.strip() if (due_date and due_date.strip()) else None
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return None
        note_id = row["note_id"]
        if note_id:
            note = self.get_note(note_id)
            if note:
                for t in note["tasks"]:
                    if t["id"] == task_id or t["text"].strip().lower() == row["text"].strip().lower():
                        t["due_date"] = clean_due
                saved = self.store.save_note(note, Path(note["file_path"]))
                self.upsert_note(saved)
                return {
                    "id": task_id,
                    "note_id": note_id,
                    "text": row["text"],
                    "completed": bool(row["completed"]),
                    "due_date": clean_due,
                }
        with self.connect() as conn:
            conn.execute("UPDATE tasks SET due_date = ? WHERE id = ?", (clean_due, task_id))
            conn.commit()
        return {"id": task_id, "due_date": clean_due, "text": row["text"]}

    def delete_task(self, task_id: str) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
        if not row:
            return False
        note_id = row["note_id"]
        target_text_norm = row["text"].strip().lower()
        with self.connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO dismissed_items (id, note_id, created_at) VALUES (?, ?, ?)",
                (task_id, note_id, utc_now_iso()),
            )
            conn.commit()
        if note_id:
            note = self.get_note(note_id)
            if note:
                note["tasks"] = [
                    t
                    for t in note["tasks"]
                    if t["id"] != task_id and t["text"].strip().lower() != target_text_norm
                ]
                saved = self.store.save_note(note, Path(note["file_path"]))
                self.upsert_note(saved)
        with self.connect() as conn:
            conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
            conn.commit()
        return True

    def get_dismissed_ids(self, note_id: str) -> set[str]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id FROM dismissed_items WHERE note_id = ?", (note_id,)
            ).fetchall()
        return {r["id"] for r in rows}

    def toggle_waiting(self, waiting_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM waiting_on WHERE id = ?", (waiting_id,)).fetchone()
        if not row:
            return None
        new_resolved = not bool(row["resolved"])
        note_id = row["note_id"]
        if note_id:
            note = self.get_note(note_id)
            if note:
                for w in note["waiting_on"]:
                    if w["id"] == waiting_id:
                        w["resolved"] = new_resolved
                saved = self.store.save_note(note, Path(note["file_path"]))
                self.upsert_note(saved)
                return {"id": waiting_id, "resolved": new_resolved}
        with self.connect() as conn:
            conn.execute("UPDATE waiting_on SET resolved = ? WHERE id = ?", (1 if new_resolved else 0, waiting_id))
            conn.commit()
        return {"id": waiting_id, "resolved": new_resolved}

    def resolve_question(self, question_id: str, resolution: str = "") -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM open_questions WHERE id = ?", (question_id,)).fetchone()
        if not row:
            return None
        note_id = row["note_id"]
        if note_id:
            note = self.get_note(note_id)
            if note:
                for q in note["open_questions"]:
                    if q["id"] == question_id:
                        q["resolved"] = True
                        if resolution.strip():
                            q["resolution"] = resolution.strip()
                saved = self.store.save_note(note, Path(note["file_path"]))
                self.upsert_note(saved)
                return {"id": question_id, "resolved": True, "resolution": resolution.strip()}
        with self.connect() as conn:
            conn.execute(
                "UPDATE open_questions SET resolved = 1, resolution = ? WHERE id = ?",
                (resolution.strip(), question_id),
            )
            conn.commit()
        return {"id": question_id, "resolved": True, "resolution": resolution.strip()}

    def get_recent_notes(self, days: int = 7) -> list[dict[str, Any]]:
        cutoff = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM notes WHERE date >= ? ORDER BY date DESC, updated_at DESC",
                (cutoff,),
            ).fetchall()
        return [self._row_to_summary(r) for r in rows]

    def get_topics(self, limit: int = 12) -> list[str]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT title, tags_json, category FROM notes ORDER BY date DESC LIMIT 40"
            ).fetchall()
        counts: dict[str, int] = {}
        for r in rows:
            for tag in json.loads(r["tags_json"] or "[]"):
                t = tag.strip().lstrip("#")
                if len(t) >= 2:
                    counts[t] = counts.get(t, 0) + 2
            if r["category"] == "Meeting" and r["title"]:
                counts[r["title"]] = counts.get(r["title"], 0) + 1
        ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0].lower()))
        return [k for k, _ in ranked[:limit]]
