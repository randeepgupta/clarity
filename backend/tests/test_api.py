from __future__ import annotations

import io
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient

from app.config import ClarityConfig
from app.main import create_app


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


def test_full_clarity_flow(tmp_path: Path) -> None:
    cfg = ClarityConfig(vault_path=tmp_path / "ClarityVault")
    app = create_app(cfg)
    client = TestClient(app)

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
    r = client.post("/api/dump", json=dump_payload)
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
    )
    assert r.status_code == 200
    imp = r.json()
    assert imp["imported"] == 1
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
    r = client.post("/api/notes/merge", json={"source_note_id": note2_id, "target_note_id": note1["id"]})
    assert r.status_code == 200
    merged = r.json()
    assert "gemini" in merged["sources"]
    assert "granola" in merged["sources"]
    assert "Gemini summary" in merged["gemini_content"]
    assert "SQLite FTS5" in merged["granola_content"]
    assert merged["status"] == "organized"

    # 6. Inline quick-add task + toggle + resolve question
    r = client.post("/api/tasks", json={"text": "Review release checklist"})
    assert r.status_code == 200
    task_id = r.json()["id"]
    r = client.post(f"/api/tasks/{task_id}/toggle")
    assert r.status_code == 200
    assert r.json()["completed"] is True

    q_id = merged["open_questions"][0]["id"]
    r = client.post(f"/api/questions/{q_id}/resolve", json={"resolution": "Yes, target v2.1"})
    assert r.status_code == 200
    assert r.json()["resolved"] is True

    # 7. Granola CSV deduplicated import
    csv_data = (
        "id,title,date,notes,attendees\n"
        "g1,Product Weekly,2026-11-28,Discussed minimalist UI and onboarding.,Alice;Bob\n"
        "g2,Design Critique,2026-11-27,Reviewed omnibox spacing.,Carol\n"
    ).encode("utf-8")
    r1 = client.post("/api/import/granola/csv", files={"file": ("granola.csv", csv_data, "text/csv")})
    assert r1.status_code == 200
    assert r1.json()["imported"] == 2
    assert r1.json()["skipped_duplicates"] == 0

    # Re-importing the exact same CSV skips all duplicates
    r2 = client.post("/api/import/granola/csv", files={"file": ("granola.csv", csv_data, "text/csv")})
    assert r2.status_code == 200
    assert r2.json()["imported"] == 0
    assert r2.json()["skipped_duplicates"] == 2

    # 8. Supernote upload (.note binary + .txt)
    fake_note = b"SN_FILE_VER_20230015<PAGE1:0001>\"label\":\"System Diagram Sketch\""
    r = client.post(
        "/api/import/supernote",
        files=[("files", ("Whiteboard_Sketch.note", fake_note, "application/octet-stream"))],
    )
    assert r.status_code == 200
    assert r.json()["imported"] == 1
    sn_id = r.json()["note_ids"][0]
    sn_detail = client.get(f"/api/notes/{sn_id}").json()
    assert sn_detail["category"] == "Supernote"
    assert "System Diagram Sketch" in sn_detail["supernote_content"]

    # 9. Ask Clarity (FTS5 search)
    r = client.post("/api/ask", json={"query": "SQLite FTS5"})
    assert r.status_code == 200
    ask = r.json()
    assert len(ask["citations"]) >= 1
    assert any(c["note_id"] == note1["id"] for c in ask["citations"])

    # 10. Digest + 1-click Meeting Prep Brief
    r = client.get("/api/digest?days=7")
    assert r.status_code == 200
    assert r.json()["stats"]["notes_count"] >= 3

    r = client.post("/api/digest/prep-brief", json={"topic": "Architecture"})
    assert r.status_code == 200
    assert "Architecture" in r.json()["brief_markdown"]
