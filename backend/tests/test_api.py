from __future__ import annotations

import io
import zipfile
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from app.config import ClarityConfig
from app.main import create_app
from app.markdown_store import parse_frontmatter


def _make_minimal_docx(paragraphs: list[str]) -> bytes:
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f"<w:body>{body}</w:body></w:document>"
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("word/document.xml", xml)
    return buf.getvalue()


def _auth_client(tmp_path: Path) -> tuple[TestClient, dict[str, str], ClarityConfig]:
    cfg = ClarityConfig(vault_path=tmp_path / "ClarityVault")
    app = create_app(cfg)
    client = TestClient(app)
    token = client.get("/api/session").json()["token"]
    return client, {"X-Clarity-Token": token}, cfg


def test_full_clarity_flow(tmp_path: Path) -> None:
    client, headers, _ = _auth_client(tmp_path)

    # 1. Health check
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["ai_provider"] == "offline"

    # 2. Dump & Organize
    dump_payload = {
        "content": (
            "# Q4 Architecture Sync\n"
            "Attendees: Alice, Bob\n"
            "We decided to move search to SQLite FTS5 for instant offline queries.\n"
            "- [ ] Benchmark FTS5 query latency\n"
            "Waiting on Alice: Share final schema diagram\n"
            "Should we support Ollama streaming in v2?\n"
            "#architecture #sqlite"
        ),
        "source": "granola",
        "status": "inbox",
    }
    r = client.post("/api/dump", json=dump_payload, headers=headers)
    assert r.status_code == 200
    note1 = r.json()
    assert note1["category"] == "Meeting"
    assert len(note1["tasks"]) == 1
    assert len(note1["waiting_on"]) == 1
    assert len(note1["open_questions"]) == 1
    assert Path(note1["file_path"]).exists()

    # 3. Gemini .docx upload (similar title/date for 1-click merge!)
    docx_bytes = _make_minimal_docx([
        "Q4 Architecture Sync",
        "Gemini summary: Agreed on local-first SQLite FTS5 design.",
        "TODO: Publish migration guide",
    ])
    r = client.post(
        "/api/import/gemini",
        files=[("files", ("Q4 Architecture Sync.docx", docx_bytes, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"))],
        headers=headers,
    )
    assert r.status_code == 200
    imp = r.json()
    assert imp["imported"] == 1
    assert imp["items"][0]["searchable_level"] == "full_text"
    note2_id = imp["note_ids"][0]

    # 4. Outstanding shows inbox + suggested merge, tasks, waiting_on, open_questions
    r = client.get("/api/outstanding")
    assert r.status_code == 200
    out = r.json()
    assert len(out["inbox"]) == 2
    assert len(out["tasks"]) >= 2
    assert len(out["waiting_on"]) == 1
    assert len(out["open_questions"]) == 1

    # 5. 1-click Merge note2 (Gemini) into note1 (Granola)
    r = client.post("/api/notes/merge", json={"source_note_id": note2_id, "target_note_id": note1["id"]}, headers=headers)
    assert r.status_code == 200
    merged = r.json()
    assert "gemini" in merged["sources"]
    assert "granola" in merged["sources"]
    assert "Gemini summary" in merged["gemini_content"]
    assert "SQLite FTS5" in merged["granola_content"]
    assert merged["status"] == "organized"

    # 6. Inline quick-add task + toggle + resolve question
    r = client.post("/api/tasks", json={"text": "Review release checklist"}, headers=headers)
    assert r.status_code == 200
    task_id = r.json()["id"]
    r = client.post(f"/api/tasks/{task_id}/toggle", headers=headers)
    assert r.status_code == 200
    assert r.json()["completed"] is True

    q_id = merged["open_questions"][0]["id"]
    r = client.post(f"/api/questions/{q_id}/resolve", json={"resolution": "Yes, target v2.1"}, headers=headers)
    assert r.status_code == 200
    assert r.json()["resolved"] is True

    # 7. Granola CSV deduplicated import
    csv_data = (
        "id,title,date,notes,attendees\n"
        "g1,Product Weekly,2026-11-28,Discussed minimalist UI and onboarding.,Alice;Bob\n"
        "g2,Design Critique,2026-11-27,Reviewed omnibox spacing.,Carol\n"
    ).encode("utf-8")
    r1 = client.post("/api/import/granola/csv", files={"file": ("granola.csv", csv_data, "text/csv")}, headers=headers)
    assert r1.status_code == 200
    assert r1.json()["imported"] == 2
    assert r1.json()["skipped_duplicates"] == 0

    r2 = client.post("/api/import/granola/csv", files={"file": ("granola.csv", csv_data, "text/csv")}, headers=headers)
    assert r2.status_code == 200
    assert r2.json()["imported"] == 0
    assert r2.json()["skipped_duplicates"] == 2

    # 8. Supernote upload (.note binary with embedded label)
    fake_note = b'SN_FILE_VER_20230015<PAGE1:0001>"label":"System Diagram Sketch"'
    r = client.post(
        "/api/import/supernote",
        files=[("files", ("Whiteboard_Sketch.note", fake_note, "application/octet-stream"))],
        headers=headers,
    )
    assert r.status_code == 200
    assert r.json()["imported"] == 1
    assert r.json()["items"][0]["searchable_level"] == "partial_text"
    sn_id = r.json()["note_ids"][0]
    sn_detail = client.get(f"/api/notes/{sn_id}").json()
    assert sn_detail["category"] == "Supernote"
    assert "System Diagram Sketch" in sn_detail["supernote_content"]

    # 9. Ask Clarity (FTS5 search)
    r = client.post("/api/ask", json={"query": "SQLite FTS5"}, headers=headers)
    assert r.status_code == 200
    ask = r.json()
    assert len(ask["citations"]) >= 1
    assert any(c["note_id"] == note1["id"] for c in ask["citations"])

    # 10. Digest + 1-click Meeting Prep Brief
    r = client.get("/api/digest?days=7")
    assert r.status_code == 200
    assert r.json()["stats"]["notes_count"] >= 3

    r = client.post("/api/digest/prep-brief", json={"topic": "Architecture"}, headers=headers)
    assert r.status_code == 200
    assert "Architecture" in r.json()["brief_markdown"]


def test_obsidian_round_trip_preserves_custom_yaml_and_sections(tmp_path: Path) -> None:
    """Editing a note in Obsidian (custom YAML properties + user-authored sections) must survive Clarity writes."""
    client, headers, cfg = _auth_client(tmp_path)

    obsidian_note = """---
id: 2026-11-29-obsidian-strategy
title: Obsidian Strategy Note
date: '2026-11-29'
category: Architecture
status: organized
sources:
- manual
tags:
- strategy
aliases:
- Strategy Doc
- Q4 Plan
cssclasses:
- wide-page
project: ClarityCore
priority_score: 9
review:
  owner: randeep
  quarter: Q4
---

# Obsidian Strategy Note

## Clarity Summary
Core local-first architecture notes.

## My Tasks
- [ ] Verify atomic writes

## Open Questions
- [ ] Should we support custom Dataview fields?

## Personal Reflections
Written directly inside Obsidian with [[Wikilinks]] and a callout.

## Related Links
- [[2026-11-28-product-weekly]]
- https://obsidian.md
"""
    note_path = cfg.notes_dir / "2026-11-29-obsidian-strategy.md"
    note_path.write_text(obsidian_note, encoding="utf-8")

    # Sync vault so Clarity picks up the Obsidian-edited file
    r = client.post("/api/vault/reindex", headers=headers)
    assert r.status_code == 200
    assert r.json()["indexed_notes"] == 1

    note = client.get("/api/notes/2026-11-29-obsidian-strategy").json()
    task_id = note["tasks"][0]["id"]
    q_id = note["open_questions"][0]["id"]

    # Routine Clarity actions that rewrite the note on disk
    assert client.post(f"/api/tasks/{task_id}/toggle", headers=headers).status_code == 200
    assert client.patch(f"/api/tasks/{task_id}", json={"due_date": "2026-12-01"}, headers=headers).status_code == 200
    assert client.post(f"/api/questions/{q_id}/resolve", json={"resolution": "Yes, preserve all YAML"}, headers=headers).status_code == 200
    assert client.patch(
        "/api/notes/2026-11-29-obsidian-strategy",
        json={
            "clarity_summary": "Updated local-first architecture notes (typo fixed).",
            "granola_content": "Corrected Granola transcript excerpt.",
        },
        headers=headers,
    ).status_code == 200

    # Verify the rewritten file on disk preserved EVERY custom YAML property and custom section
    raw_after = note_path.read_text(encoding="utf-8")
    meta_after, body_after = parse_frontmatter(raw_after)
    assert meta_after["aliases"] == ["Strategy Doc", "Q4 Plan"]
    assert meta_after["cssclasses"] == ["wide-page"]
    assert meta_after["project"] == "ClarityCore"
    assert meta_after["priority_score"] == 9
    assert meta_after["review"] == {"owner": "randeep", "quarter": "Q4"}
    assert "## Personal Reflections\nWritten directly inside Obsidian with [[Wikilinks]] and a callout." in body_after
    assert "## Related Links\n- [[2026-11-28-product-weekly]]\n- https://obsidian.md" in body_after
    assert "- [x] Verify atomic writes (due: 2026-12-01)" in body_after
    assert "-> Resolved: Yes, preserve all YAML" in body_after

    # Verify custom Obsidian section is also searchable in SQLite FTS5
    ask = client.post("/api/ask", json={"query": "Wikilinks callout"}, headers=headers).json()
    assert any(c["note_id"] == "2026-11-29-obsidian-strategy" for c in ask["citations"])

    # Edit Clarity Summary (adding "follow up meeting on 12/1") AND source content, then Re-organize:
    # must NEVER delete user edits in Clarity Summary, and should extract the dated follow-up!
    client.patch(
        "/api/notes/2026-11-29-obsidian-strategy",
        json={
            "clarity_summary": "Updated local-first architecture notes (typo fixed).\nFollow up meeting on 12/1",
            "granola_content": (
                "Follow-up discussion on architecture.\n"
                "- [ ] Ship benchmark dashboard due today\n"
                "Waiting on Devon: Approve final API contract\n"
                "Should we cache FTS5 snippets?"
            ),
        },
        headers=headers,
    )
    reorg = client.post("/api/notes/2026-11-29-obsidian-strategy/reorganize", headers=headers)
    assert reorg.status_code == 200
    reorg_note = reorg.json()
    assert "Follow up meeting on 12/1" in reorg_note["clarity_summary"]
    task_texts = {t["text"]: t for t in reorg_note["tasks"]}
    assert "Verify atomic writes" in task_texts and task_texts["Verify atomic writes"]["completed"] is True
    assert "Follow up meeting on 12/1" in task_texts and task_texts["Follow up meeting on 12/1"]["due_date"].endswith("-12-01")
    assert "Ship benchmark dashboard due today" in task_texts and task_texts["Ship benchmark dashboard due today"]["due_date"] is not None
    assert any(w["owner"] == "Devon" for w in reorg_note["waiting_on"])
    assert any("cache FTS5 snippets" in q["question"] for q in reorg_note["open_questions"])
    # Verify the follow-up meeting appears in Meeting Prep Brief
    brief = client.post("/api/digest/prep-brief", json={"topic": "Obsidian Strategy"}, headers=headers).json()
    assert "Follow up meeting on 12/1" in brief["brief_markdown"]
    # Verify editing the date in the note replaces the stale open task on Re-organize
    client.patch(
        "/api/notes/2026-11-29-obsidian-strategy",
        json={
            "clarity_summary": "Updated local-first architecture notes (typo fixed).\nFollow up meeting On Dec 5",
        },
        headers=headers,
    )
    reorg2 = client.post("/api/notes/2026-11-29-obsidian-strategy/reorganize", headers=headers).json()
    task_texts2 = {t["text"]: t for t in reorg2["tasks"]}
    assert "Follow up meeting on 12/1" not in task_texts2
    assert "Follow up meeting On Dec 5" in task_texts2
    assert task_texts2["Follow up meeting On Dec 5"]["due_date"].endswith("-12-05")
    assert "Verify atomic writes" in task_texts2 and task_texts2["Verify atomic writes"]["completed"] is True

    # Custom Obsidian YAML & sections still intact after Re-organize
    meta_reorg, body_reorg = parse_frontmatter(note_path.read_text(encoding="utf-8"))
    assert meta_reorg["project"] == "ClarityCore"
    assert "## Personal Reflections" in body_reorg


def test_api_security_and_settings_redaction(tmp_path: Path) -> None:
    client, headers, cfg = _auth_client(tmp_path)

    # 1. Write endpoints reject requests missing or with wrong X-Clarity-Token
    assert client.post("/api/dump", json={"content": "Unauthorized note"}).status_code == 403
    assert client.post("/api/dump", json={"content": "Wrong token"}, headers={"X-Clarity-Token": "bad"}).status_code == 403
    assert client.put("/api/settings", json={"ai_provider": "gemini"}).status_code == 403

    # 2. CORS allows Clarity local origin and blocks arbitrary external origins
    ok_cors = client.options(
        "/api/health",
        headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"},
    )
    assert ok_cors.headers.get("access-control-allow-origin") == "http://localhost:5173"

    bad_cors = client.options(
        "/api/health",
        headers={"Origin": "https://evil.example.com", "Access-Control-Request-Method": "GET"},
    )
    assert "access-control-allow-origin" not in bad_cors.headers

    # 3. Settings never returns the full Gemini API key
    secret_key = "AIzaSySuperSecretKeyValue1234567890"
    r = client.put(
        "/api/settings",
        json={"ai_provider": "gemini", "gemini_api_key": secret_key},
        headers=headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert "gemini_api_key" not in body
    assert body["gemini_api_key_configured"] is True
    assert secret_key not in str(body)

    get_body = client.get("/api/settings").json()
    assert "gemini_api_key" not in get_body
    assert get_body["gemini_api_key_configured"] is True
    assert secret_key not in str(get_body)

    # Confirm the full key IS still persisted server-side in settings.json
    assert cfg.load_settings()["gemini_api_key"] == secret_key


def test_supernote_searchability_and_recognized_text(tmp_path: Path) -> None:
    client, headers, _ = _auth_client(tmp_path)

    # Upload a handwritten Supernote PNG (no OCR text yet)
    fake_png = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
    r = client.post(
        "/api/import/supernote",
        files=[("files", ("Architecture_Sketch.png", fake_png, "image/png"))],
        headers=headers,
    )
    assert r.status_code == 200
    res = r.json()
    assert res["imported"] == 1
    assert res["items"][0]["searchable_level"] == "metadata_only"
    assert "not searchable" in res["items"][0]["detail"].lower()

    note_id = res["note_ids"][0]

    # Handwriting keyword is not searchable yet
    before = client.post("/api/ask", json={"query": "quantumflux"}, headers=headers).json()
    assert not any(c["note_id"] == note_id for c in before["citations"])

    # User adds recognized text via the Supernote editor endpoint
    upd = client.put(
        f"/api/notes/{note_id}/supernote",
        json={"supernote_content": "Handwritten whiteboard notes about quantumflux caching layer."},
        headers=headers,
    )
    assert upd.status_code == 200

    # Now it is immediately searchable in FTS5!
    after = client.post("/api/ask", json={"query": "quantumflux"}, headers=headers).json()
    assert any(c["note_id"] == note_id for c in after["citations"])


def test_voice_note_import_and_google_drive_sync(tmp_path: Path) -> None:
    client, headers, _ = _auth_client(tmp_path)

    # 1. Upload an offline .m4a audio recording -> archived as attachment, metadata_only until transcribed
    fake_m4a = b"\x00\x00\x00\x18ftypM4A \x00\x00\x00\x00M4A mp42isom"
    r = client.post(
        "/api/import/voice",
        files=[("files", ("Hallway_Devon.m4a", fake_m4a, "audio/mp4"))],
        headers=headers,
    )
    assert r.status_code == 200
    res = r.json()
    assert res["imported"] == 1
    assert res["items"][0]["searchable_level"] == "metadata_only"
    voice_id = res["note_ids"][0]
    detail = client.get(f"/api/notes/{voice_id}").json()
    assert len(detail["attachments"]) == 1
    assert detail["attachments"][0].endswith(".m4a")

    # 2. Add transcript via PATCH + Re-organize -> extracts dated task and becomes searchable
    client.patch(
        f"/api/notes/{voice_id}",
        json={"voice_content": "Hallway sync with Devon. Follow up meeting On Dec 5. Waiting on Maya: Send CSV."},
        headers=headers,
    )
    reorg = client.post(f"/api/notes/{voice_id}/reorganize", headers=headers).json()
    assert any("Follow up meeting On Dec 5" in t["text"] for t in reorg["tasks"])
    assert any(w["owner"] == "Maya" for w in reorg["waiting_on"])
    ask = client.post("/api/ask", json={"query": "Hallway sync Devon"}, headers=headers).json()
    assert any(c["note_id"] == voice_id for c in ask["citations"])

    # 3. Sync a Google Drive ClarityVoice folder containing a dictated .txt voice note (deduplicated)
    voice_dir = tmp_path / "ClarityVoice"
    voice_dir.mkdir()
    (voice_dir / "2026-11-29-walking-idea.txt").write_text(
        "Walking idea: Add keyboard shortcut for instant voice capture.\nTODO: Test on iPhone Action Button due today",
        encoding="utf-8",
    )
    client.put("/api/settings", json={"voice_drive_folder": str(voice_dir)}, headers=headers)
    s1 = client.post("/api/sync/voice", headers=headers).json()
    assert s1["imported"] == 1
    assert s1["items"][0]["searchable_level"] == "full_text"
    # Re-syncing the same folder skips duplicates
    s2 = client.post("/api/sync/voice", headers=headers).json()
    assert s2["imported"] == 0
    assert s2["skipped_duplicates"] == 1


def test_delete_task_and_clear_due_date(tmp_path: Path) -> None:
    client, headers, _ = _auth_client(tmp_path)

    note = client.post(
        "/api/dump",
        json={
            "content": "# Sprint Tasks\n- [ ] Draft launch blog post due today\n- [ ] Update changelog",
            "status": "organized",
        },
        headers=headers,
    ).json()
    assert len(note["tasks"]) == 2
    dated_task = next(t for t in note["tasks"] if "Draft launch blog post" in t["text"])
    assert dated_task["due_date"] is not None

    # 1. Clear due date -> sets due_date to None in DB and removes (due: ...) from Markdown
    cleared = client.patch(f"/api/tasks/{dated_task['id']}", json={"due_date": None}, headers=headers)
    assert cleared.status_code == 200
    assert cleared.json()["due_date"] is None
    refreshed = client.get(f"/api/notes/{note['id']}").json()
    assert "(due:" not in refreshed["raw_markdown"]

    # 2. Delete task -> removes from note, Outstanding, Markdown, AND stays deleted after Re-organize
    del_res = client.delete(f"/api/tasks/{dated_task['id']}", headers=headers)
    assert del_res.status_code == 200
    assert del_res.json()["deleted"] is True

    out = client.get("/api/outstanding").json()
    assert all(t["id"] != dated_task["id"] for t in out["tasks"])

    reorg = client.post(f"/api/notes/{note['id']}/reorganize", headers=headers).json()
    assert all("Draft launch blog post" not in t["text"] for t in reorg["tasks"])
    assert any("Update changelog" in t["text"] for t in reorg["tasks"])

    # 3. Inline folder_path sync saves & imports in 1 request
    meet_dir = tmp_path / "Meet Recordings"
    meet_dir.mkdir()
    (meet_dir / "Sprint Retro.md").write_text("# Sprint Retro\n- [ ] Celebrate launch", encoding="utf-8")
    sync_res = client.post(
        "/api/sync/gemini",
        json={"folder_path": str(meet_dir)},
        headers=headers,
    ).json()
    assert sync_res["imported"] == 1
    assert client.get("/api/settings").json()["gemini_drive_folder"] == str(meet_dir)


def test_desktop_launcher_probe(monkeypatch) -> None:
    import app.desktop as desktop

    monkeypatch.setattr(desktop, "BASE_URL", "http://127.0.0.1:59999")
    assert desktop.is_server_healthy(timeout=0.1) is False
