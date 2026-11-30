from __future__ import annotations

import base64
import json
import mimetypes
import re
import tempfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx

from .markdown_store import make_item_id, today_iso


MONTH_MAP = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}


def _extract_inline_due_date(text: str) -> tuple[str, str | None]:
    """Extract (due: YYYY-MM-DD), 'by YYYY-MM-DD', 'on/by MM/DD', 'on/by Dec 5', 'due today', or 'due tomorrow'."""
    m_iso = re.search(
        r"(?:\(due:\s*(\d{4}-\d{2}-\d{2})\)|\b(?:due|by|on)\s+(\d{4}-\d{2}-\d{2})\b)",
        text,
        flags=re.IGNORECASE,
    )
    if m_iso:
        due = m_iso.group(1) or m_iso.group(2)
        cleaned = re.sub(r"\s*\(due:\s*\d{4}-\d{2}-\d{2}\)", "", text, flags=re.IGNORECASE).strip()
        return cleaned, due

    today = datetime.now()
    m_md = re.search(r"\b(?:due|by|on)\s+(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b", text, flags=re.IGNORECASE)
    if m_md:
        month, day = int(m_md.group(1)), int(m_md.group(2))
        yr_raw = m_md.group(3)
        year = int(yr_raw) if yr_raw else today.year
        if year < 100:
            year += 2000
        try:
            dt = datetime(year, month, day)
            if not yr_raw and (today - dt).days > 60:
                dt = datetime(year + 1, month, day)
            return text.strip(), dt.strftime("%Y-%m-%d")
        except ValueError:
            pass

    m_mon = re.search(
        r"\b(?:due|by|on)?\s*(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|jun(?:e)?|jul(?:y)?|aug(?:ust)?|sep(?:t|tember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)\s+(\d{1,2})(?:st|nd|rd|th)?(?:,?\s*(\d{4}))?\b",
        text,
        flags=re.IGNORECASE,
    )
    if m_mon:
        month = MONTH_MAP[m_mon.group(1).lower()]
        day = int(m_mon.group(2))
        yr_raw = m_mon.group(3)
        year = int(yr_raw) if yr_raw else today.year
        try:
            dt = datetime(year, month, day)
            if not yr_raw and (today - dt).days > 60:
                dt = datetime(year + 1, month, day)
            return text.strip(), dt.strftime("%Y-%m-%d")
        except ValueError:
            pass

    if re.search(r"\b(?:due|by)\s+today\b|\btoday\b", text, flags=re.IGNORECASE):
        return text.strip(), today.strftime("%Y-%m-%d")
    if re.search(r"\b(?:due|by)\s+tomorrow\b", text, flags=re.IGNORECASE):
        return text.strip(), (today + timedelta(days=1)).strftime("%Y-%m-%d")
    if re.search(r"\boverdue\b|\b(?:due|by)\s+yesterday\b", text, flags=re.IGNORECASE):
        return text.strip(), (today - timedelta(days=1)).strftime("%Y-%m-%d")
    return text.strip(), None

STOPWORDS = {
    "the", "and", "for", "that", "this", "with", "from", "have", "were", "been",
    "will", "would", "could", "should", "about", "there", "their", "what", "when",
    "where", "which", "your", "into", "more", "some", "also", "just", "than",
    "then", "them", "they", "over", "very", "after", "before", "note", "notes",
    "meeting", "summary", "action", "items", "today", "next", "week",
}

CATEGORY_KEYWORDS = {
    "Meeting": ["meeting", "sync", "standup", "1:1", "one-on-one", "retro", "attendees", "transcript", "granola", "meet recording", "discussed", "agenda"],
    "Architecture": ["architecture", "system design", "rfc", "schema", "database", "api", "latency", "microservice", "infra", "pipeline", "diagram", "scalability"],
    "Research": ["research", "paper", "benchmark", "study", "analysis", "experiment", "hypothesis", "findings", "literature", "evaluation", "comparison"],
    "Supernote": ["supernote", "handwritten", "sketch", "whiteboard", "stylus", "ink"],
    "Idea": ["idea", "brainstorm", "concept", "thought", "pitch", "proposal", "experiment", "what if"],
}


def _infer_category(text: str, source: str = "manual", hint: str | None = None) -> str:
    if hint in ("Meeting", "Idea", "Architecture", "Research", "Supernote"):
        return hint
    if source == "supernote":
        return "Supernote"
    if source in ("granola", "gemini"):
        return "Meeting"
    lower = text.lower()
    scores: dict[str, int] = {}
    for cat, kws in CATEGORY_KEYWORDS.items():
        scores[cat] = sum(1 for kw in kws if kw in lower)
    best_cat, best_score = max(scores.items(), key=lambda kv: kv[1])
    return best_cat if best_score > 0 else "Idea"


def _extract_title(text: str, fallback: str | None = None) -> str:
    if fallback and fallback.strip():
        return fallback.strip()
    for line in text.splitlines():
        clean = line.strip()
        if not clean:
            continue
        clean = re.sub(r"^#+\s*", "", clean)
        clean = re.sub(r"^(Title|Subject|Meeting)\s*:\s*", "", clean, flags=re.IGNORECASE)
        if 2 <= len(clean) <= 100:
            return clean
        if len(clean) > 100:
            return clean[:97].rstrip() + "..."
    return f"Note {today_iso()}"


def _extract_tags(text: str) -> list[str]:
    explicit = re.findall(r"(?<!\w)#([a-zA-Z][a-zA-Z0-9_-]{1,24})", text)
    tags = [t.lower() for t in explicit]
    if len(tags) < 4:
        words = re.findall(r"\b[a-zA-Z][a-zA-Z0-9-]{3,18}\b", text.lower())
        counts = Counter(w for w in words if w not in STOPWORDS)
        for w, _ in counts.most_common(6):
            if w not in tags:
                tags.append(w)
            if len(tags) >= 5:
                break
    return tags[:6]


def _extract_attendees(text: str) -> list[str]:
    attendees: list[str] = []
    m = re.search(r"(?im)^(?:attendees|participants|people)\s*:\s*(.+)$", text)
    if m:
        for part in re.split(r"[,;]", m.group(1)):
            name = part.strip().lstrip("@")
            if 1 < len(name) <= 40:
                attendees.append(name)
    return list(dict.fromkeys(attendees))[:12]


def _offline_organize(
    text: str,
    source: str = "manual",
    title_hint: str | None = None,
    category_hint: str | None = None,
) -> dict[str, Any]:
    title = _extract_title(text, title_hint)
    category = _infer_category(text, source=source, hint=category_hint)
    tags = _extract_tags(text)
    attendees = _extract_attendees(text)

    tasks: list[dict[str, Any]] = []
    waiting_on: list[dict[str, Any]] = []
    open_questions: list[dict[str, Any]] = []
    summary_lines: list[str] = []

    seen_tasks: set[str] = set()
    seen_waiting: set[str] = set()
    seen_questions: set[str] = set()

    # Expand single-paragraph voice transcripts into sentence units while keeping bullet/checkbox lines intact
    candidate_lines: list[str] = []
    for raw_line in text.splitlines():
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith("---"):
            continue
        if re.match(r"^[-*•]\s*", stripped):
            candidate_lines.append(stripped)
        else:
            sentences = re.split(r"(?<=[.!?])\s+", stripped)
            candidate_lines.extend(s.strip() for s in sentences if s.strip())

    for line in candidate_lines:
        clean_bullet = re.sub(r"^[-*•]\s*", "", line).strip().rstrip(".")

        # Waiting on Others detection
        wait_match = re.match(
            r"^(?:waiting\s+on|blocked\s+by|follow\s*up\s+with|pending\s+from)\s+([^:—-]+?)[\s:—-]+(.+)$",
            clean_bullet,
            flags=re.IGNORECASE,
        )
        at_match = re.match(r"^@([A-Za-z][A-Za-z0-9 ._-]{1,28})\s+(?:to|will|needs to|should)\s+(.+)$", clean_bullet)
        if wait_match:
            owner = wait_match.group(1).strip().lstrip("@")
            item = wait_match.group(2).strip()
            key = f"{owner.lower()}:{item.lower()}"
            if key not in seen_waiting:
                seen_waiting.add(key)
                waiting_on.append({"owner": owner, "text": item, "resolved": False})
            continue
        if at_match:
            owner = at_match.group(1).strip()
            item = at_match.group(2).strip()
            key = f"{owner.lower()}:{item.lower()}"
            if key not in seen_waiting:
                seen_waiting.add(key)
                waiting_on.append({"owner": owner, "text": item, "resolved": False})
            continue

        # Task detection
        checkbox_match = re.match(r"^[-*]\s*\[( |x|X)\]\s*(.+)$", line)
        todo_match = re.match(
            r"^(?:TODO|TASK|ACTION|NEXT STEP|MY TASK|I WILL|I NEED TO|NEED TO)\s*:?\s+(.+)$",
            clean_bullet,
            flags=re.IGNORECASE,
        )
        followup_match = re.match(
            r"^(follow[- ]?up\b.+)$",
            clean_bullet,
            flags=re.IGNORECASE,
        )
        if checkbox_match:
            completed = checkbox_match.group(1).lower() == "x"
            t_text, due_date = _extract_inline_due_date(checkbox_match.group(2).strip())
            if t_text.lower() not in seen_tasks:
                seen_tasks.add(t_text.lower())
                tasks.append({"text": t_text, "completed": completed, "due_date": due_date})
            continue
        if todo_match:
            t_text, due_date = _extract_inline_due_date(todo_match.group(1).strip())
            if t_text.lower() not in seen_tasks and len(t_text) > 3:
                seen_tasks.add(t_text.lower())
                tasks.append({"text": t_text, "completed": False, "due_date": due_date})
            continue
        if followup_match:
            t_text, due_date = _extract_inline_due_date(followup_match.group(1).strip())
            if t_text.lower() not in seen_tasks and len(t_text) > 4:
                seen_tasks.add(t_text.lower())
                tasks.append({"text": t_text, "completed": False, "due_date": due_date})
            if len(summary_lines) < 5:
                summary_lines.append(f"- {clean_bullet}")
            continue

        # Open Question detection
        q_prefix = re.match(r"^(?:QUESTION|OPEN QUESTION|TBD|Q)\s*:\s*(.+)$", clean_bullet, flags=re.IGNORECASE)
        if q_prefix:
            q_text = q_prefix.group(1).strip()
            if q_text.lower() not in seen_questions:
                seen_questions.add(q_text.lower())
                open_questions.append({"question": q_text, "resolved": False, "resolution": ""})
            continue
        if clean_bullet.endswith("?") and 10 <= len(clean_bullet) <= 240:
            if clean_bullet.lower() not in seen_questions:
                seen_questions.add(clean_bullet.lower())
                open_questions.append({"question": clean_bullet, "resolved": False, "resolution": ""})
            continue

        if len(summary_lines) < 5 and len(clean_bullet) > 12:
            summary_lines.append(f"- {clean_bullet}")

    if summary_lines:
        clarity_summary = "\n".join(summary_lines)
    else:
        trimmed = text.strip()
        clarity_summary = trimmed[:400] + ("..." if len(trimmed) > 400 else "")

    return {
        "title": title,
        "category": category,
        "clarity_summary": clarity_summary,
        "tasks": tasks,
        "waiting_on": waiting_on,
        "open_questions": open_questions,
        "tags": tags,
        "attendees": attendees,
        "provider": "offline",
    }


async def _call_gemini(prompt: str, api_key: str, model: str, json_mode: bool = False) -> str | None:
    if not api_key:
        return None
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    payload: dict[str, Any] = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2},
    }
    if json_mode:
        payload["generationConfig"]["responseMimeType"] = "application/json"
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            candidates = data.get("candidates") or []
            if not candidates:
                return None
            parts = candidates[0].get("content", {}).get("parts") or []
            return "".join(p.get("text", "") for p in parts).strip() or None
    except Exception:
        return None


async def _call_ollama(prompt: str, base_url: str, model: str, json_mode: bool = False) -> str | None:
    url = f"{base_url.rstrip('/')}/api/generate"
    payload: dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
    }
    if json_mode:
        payload["format"] = "json"
    try:
        async with httpx.AsyncClient(timeout=35.0) as client:
            resp = await client.post(url, json=payload)
            if resp.status_code != 200:
                return None
            data = resp.json()
            return (data.get("response") or "").strip() or None
    except Exception:
        return None


async def _llm_generate(prompt: str, settings: dict[str, Any], json_mode: bool = False) -> tuple[str | None, str]:
    provider = settings.get("ai_provider", "offline")
    if provider == "gemini":
        res = await _call_gemini(
            prompt,
            settings.get("gemini_api_key", ""),
            settings.get("gemini_model", "gemini-2.5-flash"),
            json_mode=json_mode,
        )
        if res:
            return res, "gemini"
    elif provider == "ollama":
        res = await _call_ollama(
            prompt,
            settings.get("ollama_url", "http://localhost:11434"),
            settings.get("ollama_model", "llama3.2"),
            json_mode=json_mode,
        )
        if res:
            return res, "ollama"
    return None, "offline"


async def organize_note_content(
    text: str,
    settings: dict[str, Any],
    source: str = "manual",
    title_hint: str | None = None,
    category_hint: str | None = None,
) -> dict[str, Any]:
    offline = _offline_organize(text, source=source, title_hint=title_hint, category_hint=category_hint)
    if settings.get("ai_provider", "offline") == "offline":
        return offline

    prompt = f"""You are Clarity, a minimalist personal knowledge organizer.
Extract structured metadata from the note below and return ONLY valid JSON with keys:
- "title": concise string
- "category": one of ["Meeting", "Idea", "Architecture", "Research", "Supernote"]
- "clarity_summary": crisp 3-5 bullet markdown summary
- "tasks": list of {{"text": string, "due_date": string or null}}
- "waiting_on": list of {{"owner": string, "text": string}}
- "open_questions": list of strings
- "tags": list of 2-5 short lowercase tags
- "attendees": list of people names mentioned as attendees

Source: {source}
Note:
{text[:8000]}
"""
    raw, used_provider = await _llm_generate(prompt, settings, json_mode=True)
    if not raw:
        return offline
    try:
        parsed = json.loads(raw)
        cat = parsed.get("category")
        if cat not in ("Meeting", "Idea", "Architecture", "Research", "Supernote"):
            cat = offline["category"]
        return {
            "title": (title_hint or parsed.get("title") or offline["title"]).strip(),
            "category": category_hint or cat,
            "clarity_summary": (parsed.get("clarity_summary") or offline["clarity_summary"]).strip(),
            "tasks": [
                {"text": t["text"].strip(), "completed": False, "due_date": t.get("due_date")}
                for t in (parsed.get("tasks") or [])
                if isinstance(t, dict) and t.get("text")
            ] or offline["tasks"],
            "waiting_on": [
                {"owner": w.get("owner", "Someone").strip(), "text": w["text"].strip(), "resolved": False}
                for w in (parsed.get("waiting_on") or [])
                if isinstance(w, dict) and w.get("text")
            ] or offline["waiting_on"],
            "open_questions": [
                {"question": q.strip(), "resolved": False, "resolution": ""}
                for q in (parsed.get("open_questions") or [])
                if isinstance(q, str) and q.strip()
            ] or offline["open_questions"],
            "tags": [str(t).lower().lstrip("#") for t in (parsed.get("tags") or offline["tags"])][:6],
            "attendees": [str(a) for a in (parsed.get("attendees") or offline["attendees"])][:12],
            "provider": used_provider,
        }
    except Exception:
        return offline


async def synthesize_ask_clarity(
    query: str,
    hits: list[dict[str, Any]],
    settings: dict[str, Any],
) -> tuple[str, str]:
    if not hits:
        return (
            f"I couldn't find any notes matching \"{query}\" in your vault yet. Try dumping a note or importing from Granola, Gemini, or Supernote.",
            "offline",
        )

    context_blocks = []
    for idx, h in enumerate(hits[:6], start=1):
        body = (
            h.get("clarity_summary")
            or h.get("gemini_content")
            or h.get("granola_content")
            or h.get("supernote_content")
            or h.get("notes_content")
            or h.get("snippet")
            or ""
        )[:900]
        context_blocks.append(f"[{idx}] {h['title']} ({h['date']} · {h['category']})\n{body}")
    context = "\n\n".join(context_blocks)

    if settings.get("ai_provider", "offline") != "offline":
        prompt = f"""Answer the user's question concisely using ONLY the vault notes below. Cite sources inline as [1], [2], etc.

Question: {query}

Vault Notes:
{context}
"""
        llm_answer, used_provider = await _llm_generate(prompt, settings, json_mode=False)
        if llm_answer:
            return llm_answer, used_provider

    # Offline extractive synthesis
    lines = [f"Found **{len(hits)}** relevant note{'s' if len(hits) != 1 else ''} in your vault for *\"{query}\"*:\n"]
    for idx, h in enumerate(hits[:5], start=1):
        snippet = re.sub(r"\s+", " ", (h.get("snippet") or h.get("clarity_summary") or "")).strip()
        if len(snippet) > 220:
            snippet = snippet[:217] + "..."
        lines.append(f"- **[{idx}] {h['title']}** ({h['date']} · {h['category']}): {snippet or 'Open note to view details.'}")
    return "\n".join(lines), "offline"


async def synthesize_weekly_digest(
    notes: list[dict[str, Any]],
    outstanding: dict[str, Any],
    days: int,
    settings: dict[str, Any],
) -> dict[str, Any]:
    by_cat: dict[str, int] = {}
    for n in notes:
        by_cat[n["category"]] = by_cat.get(n["category"], 0) + 1

    open_tasks = [t for t in outstanding["tasks"] if not t["completed"]]
    done_tasks = [t for t in outstanding["tasks"] if t["completed"]]
    open_waiting = [w for w in outstanding["waiting_on"] if not w["resolved"]]
    open_qs = [q for q in outstanding["open_questions"] if not q["resolved"]]

    if settings.get("ai_provider", "offline") != "offline" and notes:
        digest_context = "\n".join(
            f"- {n['date']} [{n['category']}] {n['title']}: {n['summary']}"
            for n in notes[:20]
        )
        prompt = f"""Write a concise, executive weekly synthesis for the past {days} days based on these notes.
Include: 1) Key Themes & Progress, 2) Decisions & Momentum, 3) Risks / Open Loops. Keep it crisp and scannable in Markdown.

Notes:
{digest_context}

Open Tasks: {len(open_tasks)}, Waiting on Others: {len(open_waiting)}, Open Questions: {len(open_qs)}
"""
        llm_text, used_provider = await _llm_generate(prompt, settings, json_mode=False)
        if llm_text:
            return {
                "days": days,
                "provider": used_provider,
                "synthesis_markdown": llm_text,
                "stats": {
                    "notes_count": len(notes),
                    "by_category": by_cat,
                    "open_tasks": len(open_tasks),
                    "completed_tasks": len(done_tasks),
                    "waiting_on": len(open_waiting),
                    "open_questions": len(open_qs),
                },
                "recent_notes": notes[:12],
            }

    # Offline structured synthesis
    sections = [f"### Past {days} Days at a Glance"]
    if not notes:
        sections.append("No notes captured in this window yet. Dump a thought or sync your folders to build your weekly digest.")
    else:
        cat_summary = ", ".join(f"{cnt} {cat}" for cat, cnt in sorted(by_cat.items(), key=lambda x: -x[1]))
        sections.append(f"Captured **{len(notes)}** notes ({cat_summary}).")
        sections.append("\n### Highlights")
        for n in notes[:6]:
            first_line = (n["summary"] or "").splitlines()[0].lstrip("- ") if n["summary"] else "Captured in vault."
            sections.append(f"- **{n['title']}** ({n['date']} · {n['category']}): {first_line[:160]}")

    if open_tasks:
        sections.append("\n### Top Open Tasks")
        for t in open_tasks[:5]:
            sections.append(f"- [ ] {t['text']}")
    if open_waiting:
        sections.append("\n### Waiting on Others")
        for w in open_waiting[:5]:
            sections.append(f"- **{w['owner']}**: {w['text']}")
    if open_qs:
        sections.append("\n### Unresolved Questions")
        for q in open_qs[:5]:
            sections.append(f"- {q['question']}")

    return {
        "days": days,
        "provider": "offline",
        "synthesis_markdown": "\n".join(sections),
        "stats": {
            "notes_count": len(notes),
            "by_category": by_cat,
            "open_tasks": len(open_tasks),
            "completed_tasks": len(done_tasks),
            "waiting_on": len(open_waiting),
            "open_questions": len(open_qs),
        },
        "recent_notes": notes[:12],
    }


async def synthesize_meeting_prep_brief(
    topic: str,
    hits: list[dict[str, Any]],
    outstanding: dict[str, Any],
    settings: dict[str, Any],
) -> dict[str, Any]:
    hit_ids = {h["note_id"] for h in hits}
    topic_lower = topic.lower()

    related_tasks = [
        t for t in outstanding["tasks"]
        if not t["completed"] and (t.get("note_id") in hit_ids or topic_lower in t["text"].lower())
    ]
    related_waiting = [
        w for w in outstanding["waiting_on"]
        if not w["resolved"] and (w.get("note_id") in hit_ids or topic_lower in w["text"].lower() or topic_lower in w["owner"].lower())
    ]
    related_questions = [
        q for q in outstanding["open_questions"]
        if not q["resolved"] and (q.get("note_id") in hit_ids or topic_lower in q["question"].lower())
    ]

    if settings.get("ai_provider", "offline") != "offline" and hits:
        ctx = "\n\n".join(
            f"- {h['title']} ({h['date']}): {(h.get('clarity_summary') or h.get('snippet') or '')[:500]}"
            for h in hits[:6]
        )
        prompt = f"""Create a 1-page Meeting Prep Brief for the topic: "{topic}".
Use Markdown with these exact sections:
### Context & Recent History
### Open Tasks to Review
### Waiting on Others
### Questions to Resolve in This Meeting
### Suggested Agenda (3-4 bullets)

Relevant Notes:
{ctx}

Open Tasks: {[t['text'] for t in related_tasks[:6]]}
Waiting On: {[f"{w['owner']}: {w['text']}" for w in related_waiting[:6]]}
Open Questions: {[q['question'] for q in related_questions[:6]]}
"""
        llm_brief, used_provider = await _llm_generate(prompt, settings, json_mode=False)
        if llm_brief:
            return {
                "topic": topic,
                "provider": used_provider,
                "brief_markdown": llm_brief,
                "sources": [
                    {"note_id": h["note_id"], "title": h["title"], "date": h["date"], "category": h["category"]}
                    for h in hits[:6]
                ],
                "open_tasks": related_tasks[:8],
                "waiting_on": related_waiting[:8],
                "open_questions": related_questions[:8],
            }

    # Offline crisp Meeting Prep Brief
    md = [f"## Meeting Prep Brief: {topic}"]
    md.append("\n### Context & Prior Notes")
    if hits:
        for h in hits[:5]:
            snip = re.sub(r"\s+", " ", (h.get("clarity_summary") or h.get("snippet") or "")).strip()[:200]
            md.append(f"- **{h['title']}** ({h['date']} · {h['category']}): {snip}")
    else:
        md.append(f"- No prior notes found for *{topic}*. This will be a fresh baseline.")

    md.append("\n### Open Tasks to Review")
    if related_tasks:
        for t in related_tasks[:6]:
            md.append(f"- [ ] {t['text']}")
    else:
        md.append("- No open tasks tied to this topic.")

    md.append("\n### Waiting on Others")
    if related_waiting:
        for w in related_waiting[:6]:
            md.append(f"- **{w['owner']}**: {w['text']}")
    else:
        md.append("- No pending blockers from others.")

    md.append("\n### Open Questions to Resolve")
    if related_questions:
        for q in related_questions[:6]:
            md.append(f"- {q['question']}")
    else:
        md.append("- No unresolved questions logged.")

    md.append("\n### Suggested Agenda")
    md.append(f"1. Align on latest status & updates for {topic}")
    if related_questions:
        md.append(f"2. Resolve open questions (starting with: {related_questions[0]['question'][:80]})")
    if related_waiting:
        md.append(f"3. Unblock dependencies ({related_waiting[0]['owner']})")
    md.append("4. Confirm next owners and dates")

    return {
        "topic": topic,
        "provider": "offline",
        "brief_markdown": "\n".join(md),
        "sources": [
            {"note_id": h["note_id"], "title": h["title"], "date": h["date"], "category": h["category"]}
            for h in hits[:6]
        ],
        "open_tasks": related_tasks[:8],
        "waiting_on": related_waiting[:8],
        "open_questions": related_questions[:8],
    }


def merge_two_notes(source_note: dict[str, Any], target_note: dict[str, Any]) -> dict[str, Any]:
    """Merge source_note into target_note, preserving each source's raw section side-by-side."""
    merged = dict(target_note)
    merged["sources"] = sorted(set((target_note.get("sources") or []) + (source_note.get("sources") or [])))
    merged["tags"] = sorted(set((target_note.get("tags") or []) + (source_note.get("tags") or [])))
    merged["attendees"] = sorted(set((target_note.get("attendees") or []) + (source_note.get("attendees") or [])))
    merged["attachments"] = list(dict.fromkeys((target_note.get("attachments") or []) + (source_note.get("attachments") or [])))
    merged["source_hashes"] = list(dict.fromkeys((target_note.get("source_hashes") or []) + (source_note.get("source_hashes") or [])))
    merged["status"] = "organized"

    # Preserve custom YAML frontmatter from both notes (target wins on key collisions)
    merged_extra = dict(source_note.get("extra_frontmatter") or {})
    merged_extra.update(target_note.get("extra_frontmatter") or {})
    merged["extra_frontmatter"] = merged_extra

    # Preserve custom user-authored ## sections from both notes
    merged_custom: list[dict[str, str]] = list(target_note.get("custom_sections") or [])
    existing_headings = {(s.get("heading") or "").strip().lower() for s in merged_custom}
    for sec in source_note.get("custom_sections") or []:
        h = (sec.get("heading") or "").strip()
        if not h:
            continue
        if h.lower() in existing_headings:
            for idx, existing in enumerate(merged_custom):
                if (existing.get("heading") or "").strip().lower() == h.lower():
                    c_a = (existing.get("content") or "").strip()
                    c_b = (sec.get("content") or "").strip()
                    if c_b and c_b not in c_a:
                        merged_custom[idx] = {
                            "heading": existing["heading"],
                            "content": f"{c_a}\n\n---\n\n{c_b}".strip() if c_a else c_b,
                        }
                    break
        else:
            merged_custom.append({"heading": h, "content": sec.get("content") or ""})
            existing_headings.add(h.lower())
    merged["custom_sections"] = merged_custom

    def combine_section(a: str, b: str) -> str:
        a, b = (a or "").strip(), (b or "").strip()
        if not a:
            return b
        if not b or b in a:
            return a
        return f"{a}\n\n---\n\n{b}"

    merged["clarity_summary"] = combine_section(target_note.get("clarity_summary", ""), source_note.get("clarity_summary", ""))
    merged["gemini_content"] = combine_section(target_note.get("gemini_content", ""), source_note.get("gemini_content", ""))
    merged["granola_content"] = combine_section(target_note.get("granola_content", ""), source_note.get("granola_content", ""))
    merged["supernote_content"] = combine_section(target_note.get("supernote_content", ""), source_note.get("supernote_content", ""))
    merged["voice_content"] = combine_section(target_note.get("voice_content", ""), source_note.get("voice_content", ""))
    merged["notes"] = combine_section(target_note.get("notes", ""), source_note.get("notes", ""))

    # Deduplicate tasks, waiting_on, open_questions
    tid = merged["id"]
    tasks_by_key: dict[str, dict[str, Any]] = {}
    for t in (target_note.get("tasks") or []) + (source_note.get("tasks") or []):
        k = t["text"].strip().lower()
        if k not in tasks_by_key:
            tasks_by_key[k] = {
                "id": make_item_id(tid, "task", t["text"]),
                "note_id": tid,
                "text": t["text"].strip(),
                "completed": bool(t.get("completed")),
                "due_date": t.get("due_date"),
            }
    merged["tasks"] = list(tasks_by_key.values())

    waiting_by_key: dict[str, dict[str, Any]] = {}
    for w in (target_note.get("waiting_on") or []) + (source_note.get("waiting_on") or []):
        k = f"{w.get('owner', 'Someone').strip().lower()}:{w['text'].strip().lower()}"
        if k not in waiting_by_key:
            waiting_by_key[k] = {
                "id": make_item_id(tid, "wait", k),
                "note_id": tid,
                "owner": w.get("owner") or "Someone",
                "text": w["text"].strip(),
                "resolved": bool(w.get("resolved")),
            }
    merged["waiting_on"] = list(waiting_by_key.values())

    qs_by_key: dict[str, dict[str, Any]] = {}
    for q in (target_note.get("open_questions") or []) + (source_note.get("open_questions") or []):
        k = q["question"].strip().lower()
        if k not in qs_by_key:
            qs_by_key[k] = {
                "id": make_item_id(tid, "q", q["question"]),
                "note_id": tid,
                "question": q["question"].strip(),
                "resolved": bool(q.get("resolved")),
                "resolution": q.get("resolution") or "",
            }
    merged["open_questions"] = list(qs_by_key.values())
    return merged


async def transcribe_audio(
    data: bytes,
    filename: str,
    settings: dict[str, Any],
) -> tuple[str | None, str]:
    """Transcribe an audio voice note using Gemini Audio (when enabled) or optional local faster-whisper.
    Returns (transcript_or_none, engine_name)."""
    provider = settings.get("ai_provider", "offline")
    api_key = str(settings.get("gemini_api_key") or "").strip()

    # 1. Gemini API native audio transcription (when Gemini is enabled & key configured)
    if provider == "gemini" and api_key:
        mime, _ = mimetypes.guess_type(filename)
        if not mime or not mime.startswith("audio/"):
            ext = Path(filename).suffix.lower()
            mime = {
                ".m4a": "audio/mp4",
                ".mp3": "audio/mpeg",
                ".wav": "audio/wav",
                ".webm": "audio/webm",
                ".ogg": "audio/ogg",
                ".aac": "audio/aac",
            }.get(ext, "audio/mp4")
        model = settings.get("gemini_model", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {
                            "text": (
                                "Transcribe this voice note accurately into clean text. "
                                "Preserve any tasks, due dates, people's names, and questions clearly. "
                                "Return only the transcript."
                            )
                        },
                        {
                            "inlineData": {
                                "mimeType": mime,
                                "data": base64.b64encode(data).decode("ascii"),
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {"temperature": 0.1},
        }
        try:
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    cands = resp.json().get("candidates") or []
                    if cands:
                        parts = cands[0].get("content", {}).get("parts") or []
                        txt = "".join(p.get("text", "") for p in parts).strip()
                        if txt:
                            return txt, "gemini"
        except Exception:
            pass

    # 2. Optional local offline faster-whisper (if installed by the user)
    try:
        from faster_whisper import WhisperModel  # type: ignore

        suffix = Path(filename).suffix or ".m4a"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as tmp:
            tmp.write(data)
            tmp.flush()
            model = WhisperModel("base", device="cpu", compute_type="int8")
            segments, _ = model.transcribe(tmp.name)
            txt = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
            if txt:
                return txt, "faster-whisper"
    except Exception:
        pass

    return None, "none"
