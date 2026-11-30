from __future__ import annotations

import csv
import hashlib
import io
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any

from .ai_engine import organize_note_content, transcribe_audio
from .database import ClarityDB
from .markdown_store import MarkdownVaultStore, content_hash, make_item_id, today_iso


def _normalize_date(raw: str | None) -> str:
    if not raw:
        return today_iso()
    s = raw.strip()
    m = re.search(r"(\d{4}-\d{2}-\d{2})", s)
    if m:
        return m.group(1)
    for fmt in ("%m/%d/%Y", "%d/%m/%Y", "%B %d, %Y", "%b %d, %Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s[:20], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    return today_iso()


def extract_docx_text(data: bytes) -> str:
    """Extract clean markdown-like text from a .docx binary using Python stdlib only."""
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            xml_bytes = zf.read("word/document.xml")
    except Exception:
        return ""

    ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    root = ET.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for p in root.findall(".//w:p", ns):
        texts = [t.text for t in p.findall(".//w:t", ns) if t.text]
        line = "".join(texts).strip()
        if not line:
            continue
        pstyle = p.find("./w:pPr/w:pStyle", ns)
        style_val = pstyle.attrib.get(f"{{{ns['w']}}}val", "") if pstyle is not None else ""
        if style_val.lower().startswith("heading1"):
            paragraphs.append(f"# {line}")
        elif style_val.lower().startswith("heading2"):
            paragraphs.append(f"## {line}")
        elif style_val.lower().startswith("heading"):
            paragraphs.append(f"### {line}")
        else:
            paragraphs.append(line)
    return "\n\n".join(paragraphs)


def extract_pdf_text(data: bytes) -> str:
    try:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        pages = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            if txt:
                pages.append(f"### Page {idx}\n{txt}")
        return "\n\n".join(pages)
    except Exception:
        return ""


def parse_supernote_binary(data: bytes, filename: str) -> tuple[str, bool]:
    """Parse Supernote .note binary header and any embedded recognition text.
    Returns (markdown_content, has_recognition_text)."""
    header_info: list[str] = []
    head = data[:256]
    ver_match = re.search(rb"SN_FILE_VER_(\d+)", head)
    if ver_match:
        header_info.append(f"Supernote format version: `{ver_match.group(1).decode('ascii', errors='ignore')}`")

    page_markers = len(re.findall(rb"<PAGE\d+:", data))
    if page_markers:
        header_info.append(f"Detected pages: **{page_markers}**")

    decoded_chunks: list[str] = []
    for m in re.finditer(rb'"label"\s*:\s*"([^"]{3,300})"', data):
        chunk = m.group(1).decode("utf-8", errors="ignore").strip()
        if chunk and chunk not in decoded_chunks:
            decoded_chunks.append(chunk)

    lines = [
        f"Imported Supernote notebook: `{filename}` ({len(data):,} bytes).",
        *header_info,
    ]
    if decoded_chunks:
        lines.append("\n### Extracted Text / Recognition")
        lines.extend(f"- {c}" for c in decoded_chunks[:40])
        return "\n".join(lines), True
    lines.append(
        "\n*Original `.note` file archived in `Attachments/`. Handwriting is not indexed yet — add recognized text below or export as TXT/searchable PDF from Supernote.*"
    )
    return "\n".join(lines), False


def _summarize_searchability(items: list[dict[str, Any]]) -> str:
    if not items:
        return ""
    full = sum(1 for i in items if i["searchable_level"] == "full_text")
    partial = sum(1 for i in items if i["searchable_level"] == "partial_text")
    meta_only = sum(1 for i in items if i["searchable_level"] == "metadata_only")
    parts: list[str] = []
    if full:
        parts.append(f"{full} full-text searchable")
    if partial:
        parts.append(f"{partial} partially searchable (embedded labels only)")
    if meta_only:
        parts.append(f"{meta_only} archived without searchable text (add recognized text to search handwriting)")
    return "; ".join(parts) + "."


async def _create_note_from_source(
    *,
    db: ClarityDB,
    store: MarkdownVaultStore,
    settings: dict[str, Any],
    source: str,
    raw_content: str,
    title_hint: str | None = None,
    date_str: str | None = None,
    category_hint: str | None = None,
    status: str = "inbox",
    dedup_hash: str | None = None,
    attachments: list[str] | None = None,
    extra_attendees: list[str] | None = None,
) -> dict[str, Any]:
    organized = await organize_note_content(
        raw_content,
        settings=settings,
        source=source,
        title_hint=title_hint,
        category_hint=category_hint,
    )
    note_date = _normalize_date(date_str)
    note_id, note_path = store.unique_note_path(note_date, organized["title"])

    tasks = [
        {
            "id": make_item_id(note_id, "task", t["text"]),
            "note_id": note_id,
            "text": t["text"],
            "completed": bool(t.get("completed", False)),
            "due_date": t.get("due_date"),
        }
        for t in organized["tasks"]
    ]
    waiting = [
        {
            "id": make_item_id(note_id, "wait", f"{w['owner']}:{w['text']}"),
            "note_id": note_id,
            "owner": w["owner"],
            "text": w["text"],
            "resolved": False,
        }
        for w in organized["waiting_on"]
    ]
    questions = [
        {
            "id": make_item_id(note_id, "q", q["question"]),
            "note_id": note_id,
            "question": q["question"],
            "resolved": False,
            "resolution": "",
        }
        for q in organized["open_questions"]
    ]

    note: dict[str, Any] = {
        "id": note_id,
        "title": organized["title"],
        "date": note_date,
        "category": organized["category"],
        "status": status,
        "sources": [source],
        "tags": organized["tags"],
        "attendees": sorted(set((organized["attendees"] or []) + (extra_attendees or []))),
        "attachments": attachments or [],
        "source_hashes": [dedup_hash] if dedup_hash else [],
        "clarity_summary": organized["clarity_summary"],
        "gemini_content": raw_content if source == "gemini" else "",
        "granola_content": raw_content if source == "granola" else "",
        "supernote_content": raw_content if source == "supernote" else "",
        "voice_content": raw_content if source == "voice" else "",
        "notes": raw_content if source == "manual" else "",
        "tasks": tasks,
        "waiting_on": waiting,
        "open_questions": questions,
    }
    saved = store.save_note(note, note_path)
    db.upsert_note(saved)
    if dedup_hash:
        db.record_imported_hash(dedup_hash, source, saved["id"])
    return saved


async def import_granola_markdown(
    *,
    db: ClarityDB,
    store: MarkdownVaultStore,
    settings: dict[str, Any],
    markdown_text: str,
    title: str | None = None,
    date_str: str | None = None,
) -> dict[str, Any]:
    h = f"granola_md:{content_hash(markdown_text)}"
    if db.has_imported_hash(h):
        return {"source": "granola", "imported": 0, "skipped_duplicates": 1, "errors": [], "note_ids": []}
    saved = await _create_note_from_source(
        db=db,
        store=store,
        settings=settings,
        source="granola",
        raw_content=markdown_text.strip(),
        title_hint=title,
        date_str=date_str,
        category_hint="Meeting",
        status="inbox",
        dedup_hash=h,
    )
    item = {
        "note_id": saved["id"],
        "title": saved["title"],
        "filename": "pasted-markdown",
        "searchable_level": "full_text",
        "detail": "Full Granola markdown text indexed in SQLite FTS5.",
    }
    return {
        "source": "granola",
        "imported": 1,
        "skipped_duplicates": 0,
        "errors": [],
        "note_ids": [saved["id"]],
        "items": [item],
        "searchability_summary": _summarize_searchability([item]),
    }


async def import_granola_csv(
    *,
    db: ClarityDB,
    store: MarkdownVaultStore,
    settings: dict[str, Any],
    csv_bytes: bytes,
) -> dict[str, Any]:
    text = csv_bytes.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    imported = 0
    skipped = 0
    errors: list[str] = []
    note_ids: list[str] = []
    items: list[dict[str, Any]] = []

    for idx, row in enumerate(reader, start=1):
        try:
            norm = {k.strip().lower(): (v or "").strip() for k, v in row.items() if k}
            title = (
                norm.get("title")
                or norm.get("meeting_title")
                or norm.get("name")
                or norm.get("subject")
                or f"Granola Meeting #{idx}"
            )
            date_raw = (
                norm.get("date")
                or norm.get("meeting_date")
                or norm.get("created_at")
                or norm.get("start_time")
                or ""
            )
            body = (
                norm.get("notes")
                or norm.get("markdown")
                or norm.get("summary")
                or norm.get("content")
                or norm.get("transcript")
                or ""
            )
            if not body:
                # Fallback: combine remaining columns
                body = "\n".join(f"**{k}**: {v}" for k, v in norm.items() if v)
            if not body.strip():
                continue

            row_id = norm.get("id") or norm.get("meeting_id") or ""
            dedup_key = row_id if row_id else f"{_normalize_date(date_raw)}|{title.lower()}|{body[:200]}"
            h = f"granola_csv:{content_hash(dedup_key)}"
            if db.has_imported_hash(h):
                skipped += 1
                continue

            attendees_raw = norm.get("attendees") or norm.get("participants") or ""
            attendees = [a.strip() for a in re.split(r"[,;]", attendees_raw) if a.strip()]

            saved = await _create_note_from_source(
                db=db,
                store=store,
                settings=settings,
                source="granola",
                raw_content=body,
                title_hint=title,
                date_str=date_raw,
                category_hint="Meeting",
                status="inbox",
                dedup_hash=h,
                extra_attendees=attendees,
            )
            imported += 1
            note_ids.append(saved["id"])
            items.append(
                {
                    "note_id": saved["id"],
                    "title": saved["title"],
                    "filename": "granola.csv",
                    "searchable_level": "full_text",
                    "detail": "Full CSV note text indexed in SQLite FTS5.",
                }
            )
        except Exception as exc:
            errors.append(f"Row {idx}: {exc}")

    return {
        "source": "granola_csv",
        "imported": imported,
        "skipped_duplicates": skipped,
        "errors": errors,
        "note_ids": note_ids,
        "items": items,
        "searchability_summary": _summarize_searchability(items),
    }


async def import_supernote_file(
    *,
    db: ClarityDB,
    store: MarkdownVaultStore,
    settings: dict[str, Any],
    filename: str,
    data: bytes,
    source_key: str | None = None,
) -> dict[str, Any]:
    file_hash = hashlib.sha256(data).hexdigest()[:20]
    h = f"supernote:{source_key or file_hash}"
    if db.has_imported_hash(h):
        return {"source": "supernote", "imported": 0, "skipped_duplicates": 1, "errors": [], "note_ids": []}

    suffix = Path(filename).suffix.lower()
    stem = Path(filename).stem.replace("_", " ").replace("-", " ").strip() or "Supernote Page"
    attachments: list[str] = []

    if suffix == ".txt":
        content = data.decode("utf-8", errors="replace").strip()
        searchable_level = "full_text"
        search_detail = "Plain text indexed in SQLite FTS5."
    elif suffix == ".pdf":
        saved_att = store.save_attachment(filename, data)
        attachments.append(saved_att)
        extracted = extract_pdf_text(data)
        if extracted:
            content = extracted
            searchable_level = "full_text"
            search_detail = "Embedded PDF text layer extracted and indexed."
        else:
            content = f"Attached Supernote PDF: ![[{saved_att}]]\n\n*No embedded text layer detected in this PDF. Add recognized text below to make its content searchable.*"
            searchable_level = "metadata_only"
            search_detail = "PDF archived without a text layer — handwriting/scans are not searchable yet."
    elif suffix in (".png", ".jpg", ".jpeg", ".webp"):
        saved_att = store.save_attachment(filename, data)
        attachments.append(saved_att)
        content = f"![[{saved_att}]]\n\nCaptured handwritten Supernote image (`{filename}`). *Image archived as attachment — add recognized text below to make handwriting searchable.*"
        searchable_level = "metadata_only"
        search_detail = "Image archived as attachment — handwriting is not searchable yet."
    elif suffix == ".note":
        saved_att = store.save_attachment(filename, data)
        attachments.append(saved_att)
        content, has_recog = parse_supernote_binary(data, filename)
        if has_recog:
            searchable_level = "partial_text"
            search_detail = "Archived .note file and indexed embedded recognition labels."
        else:
            searchable_level = "metadata_only"
            search_detail = "Archived .note file (metadata only) — handwriting is not searchable yet."
    else:
        return {
            "source": "supernote",
            "imported": 0,
            "skipped_duplicates": 0,
            "errors": [f"Unsupported Supernote file type: {suffix}"],
            "note_ids": [],
            "items": [],
            "searchability_summary": "",
        }

    saved = await _create_note_from_source(
        db=db,
        store=store,
        settings=settings,
        source="supernote",
        raw_content=content,
        title_hint=stem,
        date_str=stem,
        category_hint="Supernote",
        status="inbox",
        dedup_hash=h,
        attachments=attachments,
    )
    item = {
        "note_id": saved["id"],
        "title": saved["title"],
        "filename": filename,
        "searchable_level": searchable_level,
        "detail": search_detail,
    }
    return {
        "source": "supernote",
        "imported": 1,
        "skipped_duplicates": 0,
        "errors": [],
        "note_ids": [saved["id"]],
        "items": [item],
        "searchability_summary": _summarize_searchability([item]),
    }


async def import_gemini_file(
    *,
    db: ClarityDB,
    store: MarkdownVaultStore,
    settings: dict[str, Any],
    filename: str,
    data: bytes,
    source_key: str | None = None,
) -> dict[str, Any]:
    file_hash = hashlib.sha256(data).hexdigest()[:20]
    h = f"gemini:{source_key or file_hash}"
    if db.has_imported_hash(h):
        return {"source": "gemini", "imported": 0, "skipped_duplicates": 1, "errors": [], "note_ids": []}

    suffix = Path(filename).suffix.lower()
    stem = Path(filename).stem.replace("_", " ").strip() or "Gemini Meeting Summary"

    if suffix == ".docx":
        content = extract_docx_text(data)
        if not content:
            return {
                "source": "gemini",
                "imported": 0,
                "skipped_duplicates": 0,
                "errors": [f"Could not extract text from {filename}"],
                "note_ids": [],
            }
    elif suffix in (".md", ".txt"):
        content = data.decode("utf-8", errors="replace").strip()
    elif suffix == ".pdf":
        content = extract_pdf_text(data)
        if not content:
            return {
                "source": "gemini",
                "imported": 0,
                "skipped_duplicates": 0,
                "errors": [f"No text layer found in {filename}"],
                "note_ids": [],
                "items": [],
                "searchability_summary": "",
            }
    else:
        return {
            "source": "gemini",
            "imported": 0,
            "skipped_duplicates": 0,
            "errors": [f"Unsupported Gemini summary format: {suffix} (expected .docx, .md, .txt, or .pdf)"],
            "note_ids": [],
            "items": [],
            "searchability_summary": "",
        }

    saved = await _create_note_from_source(
        db=db,
        store=store,
        settings=settings,
        source="gemini",
        raw_content=content,
        title_hint=stem,
        date_str=stem,
        category_hint="Meeting",
        status="inbox",
        dedup_hash=h,
    )
    item = {
        "note_id": saved["id"],
        "title": saved["title"],
        "filename": filename,
        "searchable_level": "full_text",
        "detail": "Full Gemini summary text extracted and indexed in SQLite FTS5.",
    }
    return {
        "source": "gemini",
        "imported": 1,
        "skipped_duplicates": 0,
        "errors": [],
        "note_ids": [saved["id"]],
        "items": [item],
        "searchability_summary": _summarize_searchability([item]),
    }


AUDIO_EXTS = {".m4a", ".mp3", ".wav", ".webm", ".ogg", ".aac"}


async def import_voice_file(
    *,
    db: ClarityDB,
    store: MarkdownVaultStore,
    settings: dict[str, Any],
    filename: str,
    data: bytes,
    source_key: str | None = None,
) -> dict[str, Any]:
    file_hash = hashlib.sha256(data).hexdigest()[:20]
    h = f"voice:{source_key or file_hash}"
    if db.has_imported_hash(h):
        return {
            "source": "voice",
            "imported": 0,
            "skipped_duplicates": 1,
            "errors": [],
            "note_ids": [],
            "items": [],
            "searchability_summary": "",
        }

    suffix = Path(filename).suffix.lower()
    stem = Path(filename).stem.replace("_", " ").replace("-", " ").strip() or "Voice Note"
    attachments: list[str] = []

    if suffix in (".txt", ".md"):
        content = data.decode("utf-8", errors="replace").strip()
        searchable_level = "full_text"
        search_detail = "Dictated voice transcript indexed in SQLite FTS5."
    elif suffix in AUDIO_EXTS:
        saved_att = store.save_attachment(filename, data)
        attachments.append(saved_att)
        transcript, engine = await transcribe_audio(data, filename, settings)
        if transcript:
            content = f"![[{saved_att}]]\n\n{transcript}"
            searchable_level = "full_text"
            search_detail = f"Audio archived & transcribed ({engine}) — full text indexed in SQLite FTS5."
        else:
            content = (
                f"![[{saved_att}]]\n\n"
                f"*Voice recording (`{filename}`) archived in `Attachments/`. "
                f"Enable Gemini API, install local `faster-whisper`, or add a transcript in the Voice tab to make it searchable.*"
            )
            searchable_level = "metadata_only"
            search_detail = "Audio archived as attachment — not transcribed yet. Add transcript or enable Gemini/Whisper."
    else:
        return {
            "source": "voice",
            "imported": 0,
            "skipped_duplicates": 0,
            "errors": [f"Unsupported voice note format: {suffix} (expected .m4a, .mp3, .wav, .webm, .txt, .md)"],
            "note_ids": [],
            "items": [],
            "searchability_summary": "",
        }

    saved = await _create_note_from_source(
        db=db,
        store=store,
        settings=settings,
        source="voice",
        raw_content=content,
        title_hint=stem,
        date_str=stem,
        category_hint=None,
        status="inbox",
        dedup_hash=h,
        attachments=attachments,
    )
    item = {
        "note_id": saved["id"],
        "title": saved["title"],
        "filename": filename,
        "searchable_level": searchable_level,
        "detail": search_detail,
    }
    return {
        "source": "voice",
        "imported": 1,
        "skipped_duplicates": 0,
        "errors": [],
        "note_ids": [saved["id"]],
        "items": [item],
        "searchability_summary": _summarize_searchability([item]),
    }


async def sync_folder(
    *,
    db: ClarityDB,
    store: MarkdownVaultStore,
    settings: dict[str, Any],
    folder_path: str,
    kind: str,
) -> dict[str, Any]:
    friendly_name = {
        "gemini": "Meet Recordings",
        "supernote": "Supernote",
        "voice": "Voice Notes",
    }.get(kind, kind)
    if not folder_path or not folder_path.strip():
        return {
            "source": f"{kind}_sync",
            "imported": 0,
            "skipped_duplicates": 0,
            "errors": [
                f"No {friendly_name} folder selected yet. Click 'Choose Folder…' or paste a folder path above."
            ],
            "note_ids": [],
            "items": [],
            "searchability_summary": "",
        }
    root = Path(folder_path).expanduser()
    if not root.exists() or not root.is_dir():
        return {
            "source": f"{kind}_sync",
            "imported": 0,
            "skipped_duplicates": 0,
            "errors": [f"Folder does not exist on this Mac: {root}"],
            "note_ids": [],
            "items": [],
            "searchability_summary": "",
        }

    if kind == "supernote":
        exts = {".note", ".pdf", ".png", ".jpg", ".jpeg", ".txt"}
    elif kind == "voice":
        exts = AUDIO_EXTS | {".txt", ".md"}
    else:
        exts = {".docx", ".md", ".txt", ".pdf"}
    imported = 0
    skipped = 0
    gdoc_shortcuts = 0
    errors: list[str] = []
    note_ids: list[str] = []
    items: list[dict[str, Any]] = []

    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.name.startswith("."):
            continue
        if p.suffix.lower() == ".gdoc" and kind == "gemini":
            gdoc_shortcuts += 1
            continue
        if p.suffix.lower() not in exts:
            continue
        try:
            data = p.read_bytes()
            key = content_hash(f"{p.resolve()}:{len(data)}:{int(p.stat().st_mtime)}")
            if kind == "supernote":
                res = await import_supernote_file(
                    db=db, store=store, settings=settings, filename=p.name, data=data, source_key=key
                )
            elif kind == "voice":
                res = await import_voice_file(
                    db=db, store=store, settings=settings, filename=p.name, data=data, source_key=key
                )
            else:
                res = await import_gemini_file(
                    db=db, store=store, settings=settings, filename=p.name, data=data, source_key=key
                )
            imported += res["imported"]
            skipped += res["skipped_duplicates"]
            errors.extend(res["errors"])
            note_ids.extend(res["note_ids"])
            items.extend(res.get("items") or [])
        except Exception as exc:
            errors.append(f"{p.name}: {exc}")

    if gdoc_shortcuts > 0 and imported == 0:
        errors.append(
            f"Found {gdoc_shortcuts} .gdoc cloud shortcut(s) — Google Drive .gdoc files contain links rather than text; export as .docx or .md to import offline."
        )

    return {
        "source": f"{kind}_sync",
        "imported": imported,
        "skipped_duplicates": skipped,
        "errors": errors,
        "note_ids": note_ids,
        "items": items,
        "searchability_summary": _summarize_searchability(items),
    }
