from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml

from .config import ClarityConfig

SECTION_HEADERS = {
    "clarity_summary": "Clarity Summary",
    "tasks": "My Tasks",
    "waiting_on": "Waiting on Others",
    "open_questions": "Open Questions",
    "gemini_content": "Gemini Summary",
    "granola_content": "Granola Notes",
    "supernote_content": "Supernote",
    "notes": "Notes",
}

HEADER_TO_KEY = {v.lower(): k for k, v in SECTION_HEADERS.items()}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def slugify(text: str, max_len: int = 56) -> str:
    s = text.lower().strip()
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    if not s:
        s = "note"
    return s[:max_len].rstrip("-")


def content_hash(text: str) -> str:
    return hashlib.sha256(text.strip().encode("utf-8")).hexdigest()[:20]


def make_item_id(note_id: str, kind: str, text: str) -> str:
    digest = hashlib.sha256(f"{note_id}:{kind}:{text.strip().lower()}".encode("utf-8")).hexdigest()[:12]
    return f"{kind}_{digest}"


def parse_frontmatter(raw: str) -> tuple[dict[str, Any], str]:
    if raw.startswith("---\n") or raw.startswith("---\r\n"):
        parts = re.split(r"^---\s*$", raw, maxsplit=2, flags=re.MULTILINE)
        if len(parts) == 3:
            try:
                meta = yaml.safe_load(parts[1]) or {}
                if not isinstance(meta, dict):
                    meta = {}
            except Exception:
                meta = {}
            return meta, parts[2].lstrip("\r\n")
    return {}, raw


def split_sections(body: str) -> dict[str, str]:
    sections: dict[str, str] = {
        "clarity_summary": "",
        "tasks": "",
        "waiting_on": "",
        "open_questions": "",
        "gemini_content": "",
        "granola_content": "",
        "supernote_content": "",
        "notes": "",
    }
    lines = body.splitlines()
    current_key: str | None = None
    buffer: list[str] = []
    preamble: list[str] = []

    def flush() -> None:
        if current_key is not None:
            content = "\n".join(buffer).strip()
            if sections[current_key]:
                sections[current_key] = f"{sections[current_key]}\n\n{content}".strip()
            else:
                sections[current_key] = content

    for line in lines:
        m = re.match(r"^##\s+(.+?)\s*$", line)
        if m:
            flush()
            buffer = []
            header = m.group(1).strip().lower()
            current_key = HEADER_TO_KEY.get(header, "notes")
            if current_key == "notes" and header != "notes":
                buffer.append(f"### {m.group(1).strip()}")
        else:
            if current_key is None:
                # Skip top-level H1 title line in preamble
                if not line.startswith("# "):
                    preamble.append(line)
            else:
                buffer.append(line)
    flush()

    preamble_text = "\n".join(preamble).strip()
    if preamble_text and not sections["clarity_summary"]:
        sections["clarity_summary"] = preamble_text
    elif preamble_text:
        sections["notes"] = f"{preamble_text}\n\n{sections['notes']}".strip()

    return sections


def parse_checklist_tasks(section_text: str, note_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for line in section_text.splitlines():
        m = re.match(r"^\s*[-*]\s*\[(x|X| )\]\s*(.+?)\s*$", line)
        if not m:
            continue
        completed = m.group(1).lower() == "x"
        text = m.group(2).strip()
        due_date = None
        due_match = re.search(r"\(due:\s*(\d{4}-\d{2}-\d{2})\)", text)
        if due_match:
            due_date = due_match.group(1)
            text = re.sub(r"\s*\(due:\s*\d{4}-\d{2}-\d{2}\)", "", text).strip()
        items.append(
            {
                "id": make_item_id(note_id, "task", text),
                "note_id": note_id,
                "text": text,
                "completed": completed,
                "due_date": due_date,
            }
        )
    return items


def parse_waiting_on(section_text: str, note_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for line in section_text.splitlines():
        m = re.match(r"^\s*[-*]\s*\[(x|X| )\]\s*(.+?)\s*$", line)
        if not m:
            continue
        resolved = m.group(1).lower() == "x"
        raw_text = m.group(2).strip()
        owner = "Someone"
        text = raw_text
        if ":" in raw_text:
            maybe_owner, rest = raw_text.split(":", 1)
            if 1 <= len(maybe_owner.strip()) <= 40 and rest.strip():
                owner = maybe_owner.strip().lstrip("@")
                text = rest.strip()
        items.append(
            {
                "id": make_item_id(note_id, "wait", f"{owner}:{text}"),
                "note_id": note_id,
                "owner": owner,
                "text": text,
                "resolved": resolved,
            }
        )
    return items


def parse_open_questions(section_text: str, note_id: str) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for line in section_text.splitlines():
        m = re.match(r"^\s*[-*]\s*\[(x|X| )\]\s*(.+?)\s*$", line)
        if not m:
            continue
        resolved = m.group(1).lower() == "x"
        raw_text = m.group(2).strip()
        resolution = ""
        question = raw_text
        if " -> Resolved:" in raw_text:
            question, resolution = raw_text.split(" -> Resolved:", 1)
            question = question.strip()
            resolution = resolution.strip()
        items.append(
            {
                "id": make_item_id(note_id, "q", question),
                "note_id": note_id,
                "question": question,
                "resolved": resolved,
                "resolution": resolution,
            }
        )
    return items


def render_markdown(note: dict[str, Any]) -> str:
    meta = {
        "id": note["id"],
        "title": note["title"],
        "date": note.get("date") or today_iso(),
        "category": note.get("category") or "Idea",
        "status": note.get("status") or "organized",
        "sources": sorted(set(note.get("sources") or [])),
        "tags": sorted(set(note.get("tags") or [])),
        "attendees": sorted(set(note.get("attendees") or [])),
        "attachments": list(dict.fromkeys(note.get("attachments") or [])),
        "source_hashes": list(dict.fromkeys(note.get("source_hashes") or [])),
        "created_at": note.get("created_at") or utc_now_iso(),
        "updated_at": note.get("updated_at") or utc_now_iso(),
    }
    yaml_str = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
    parts = [f"---\n{yaml_str}\n---", f"# {note['title']}"]

    if note.get("clarity_summary"):
        parts.append(f"## Clarity Summary\n{note['clarity_summary'].strip()}")

    tasks = note.get("tasks") or []
    if tasks:
        lines = []
        for t in tasks:
            box = "x" if t.get("completed") else " "
            due = f" (due: {t['due_date']})" if t.get("due_date") else ""
            lines.append(f"- [{box}] {t['text'].strip()}{due}")
        parts.append("## My Tasks\n" + "\n".join(lines))

    waiting = note.get("waiting_on") or []
    if waiting:
        lines = []
        for w in waiting:
            box = "x" if w.get("resolved") else " "
            owner = w.get("owner") or "Someone"
            lines.append(f"- [{box}] {owner}: {w['text'].strip()}")
        parts.append("## Waiting on Others\n" + "\n".join(lines))

    questions = note.get("open_questions") or []
    if questions:
        lines = []
        for q in questions:
            box = "x" if q.get("resolved") else " "
            res = f" -> Resolved: {q['resolution'].strip()}" if q.get("resolution") else ""
            lines.append(f"- [{box}] {q['question'].strip()}{res}")
        parts.append("## Open Questions\n" + "\n".join(lines))

    if note.get("gemini_content"):
        parts.append(f"## Gemini Summary\n{note['gemini_content'].strip()}")

    if note.get("granola_content"):
        parts.append(f"## Granola Notes\n{note['granola_content'].strip()}")

    if note.get("supernote_content"):
        parts.append(f"## Supernote\n{note['supernote_content'].strip()}")

    if note.get("notes"):
        parts.append(f"## Notes\n{note['notes'].strip()}")

    return "\n\n".join(parts).rstrip() + "\n"


def parse_markdown_file(path: Path) -> dict[str, Any]:
    raw = path.read_text(encoding="utf-8", errors="replace")
    meta, body = parse_frontmatter(raw)
    sections = split_sections(body)

    note_id = str(meta.get("id") or path.stem)
    title = str(meta.get("title") or "")
    if not title:
        h1 = re.search(r"^#\s+(.+?)\s*$", body, flags=re.MULTILINE)
        title = h1.group(1).strip() if h1 else path.stem.replace("-", " ").title()

    date_str = str(meta.get("date") or "")
    if not date_str:
        m_date = re.match(r"^(\d{4}-\d{2}-\d{2})", path.stem)
        date_str = m_date.group(1) if m_date else today_iso()

    category = str(meta.get("category") or "Idea")
    if category not in ("Meeting", "Idea", "Architecture", "Research", "Supernote"):
        category = "Idea"

    status = str(meta.get("status") or "organized")
    if status not in ("inbox", "organized"):
        status = "organized"

    tasks = parse_checklist_tasks(sections["tasks"], note_id)
    waiting_on = parse_waiting_on(sections["waiting_on"], note_id)
    open_questions = parse_open_questions(sections["open_questions"], note_id)

    return {
        "id": note_id,
        "title": title,
        "date": date_str,
        "category": category,
        "status": status,
        "sources": [str(x) for x in (meta.get("sources") or [])],
        "tags": [str(x) for x in (meta.get("tags") or [])],
        "attendees": [str(x) for x in (meta.get("attendees") or [])],
        "attachments": [str(x) for x in (meta.get("attachments") or [])],
        "source_hashes": [str(x) for x in (meta.get("source_hashes") or [])],
        "created_at": str(meta.get("created_at") or utc_now_iso()),
        "updated_at": str(meta.get("updated_at") or utc_now_iso()),
        "clarity_summary": sections["clarity_summary"],
        "gemini_content": sections["gemini_content"],
        "granola_content": sections["granola_content"],
        "supernote_content": sections["supernote_content"],
        "notes": sections["notes"],
        "tasks": tasks,
        "waiting_on": waiting_on,
        "open_questions": open_questions,
        "file_path": str(path),
        "raw_markdown": raw,
    }


class MarkdownVaultStore:
    def __init__(self, cfg: ClarityConfig) -> None:
        self.cfg = cfg

    def list_markdown_files(self) -> list[Path]:
        self.cfg.ensure_dirs()
        files: list[Path] = []
        for p in sorted(self.cfg.vault_path.rglob("*.md")):
            # Ignore hidden directories (.clarity, .obsidian, .trash)
            if any(part.startswith(".") for part in p.relative_to(self.cfg.vault_path).parts):
                continue
            files.append(p)
        return files

    def unique_note_path(self, date_str: str, title: str) -> tuple[str, Path]:
        base_id = f"{date_str}-{slugify(title)}"
        candidate_id = base_id
        candidate_path = self.cfg.notes_dir / f"{candidate_id}.md"
        counter = 2
        while candidate_path.exists():
            candidate_id = f"{base_id}-{counter}"
            candidate_path = self.cfg.notes_dir / f"{candidate_id}.md"
            counter += 1
        return candidate_id, candidate_path

    def save_note(self, note: dict[str, Any], existing_path: Path | None = None) -> dict[str, Any]:
        self.cfg.ensure_dirs()
        if existing_path and existing_path.exists():
            path = existing_path
        elif note.get("file_path") and Path(note["file_path"]).exists():
            path = Path(note["file_path"])
        else:
            date_str = note.get("date") or today_iso()
            note_id, path = self.unique_note_path(date_str, note.get("title") or "Untitled")
            note["id"] = note.get("id") or note_id

        note["updated_at"] = utc_now_iso()
        if not note.get("created_at"):
            note["created_at"] = note["updated_at"]

        raw = render_markdown(note)
        path.write_text(raw, encoding="utf-8")
        return parse_markdown_file(path)

    def write_raw_markdown(self, path: Path, raw_markdown: str) -> dict[str, Any]:
        path.write_text(raw_markdown, encoding="utf-8")
        return parse_markdown_file(path)

    def delete_note_file(self, path: Path) -> None:
        if path.exists():
            path.unlink()

    def save_attachment(self, filename: str, data: bytes) -> str:
        self.cfg.ensure_dirs()
        safe_name = re.sub(r"[^a-zA-Z0-9._-]+", "_", filename).strip("_") or "attachment"
        target = self.cfg.attachments_dir / safe_name
        if target.exists():
            stem = target.stem
            suffix = target.suffix
            digest = hashlib.sha256(data).hexdigest()[:8]
            target = self.cfg.attachments_dir / f"{stem}_{digest}{suffix}"
        target.write_bytes(data)
        return target.name
