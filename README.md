# Clarity

A local-first, radically minimalist personal knowledge hub for macOS.

Clarity stores every note as a plain, Obsidian-compatible Markdown file with YAML frontmatter in `~/ClarityVault/`, indexed locally with SQLite FTS5. It works 100% offline by default, with optional toggles for the Gemini API or local Ollama.

## Quick Start

```bash
./start.sh
```

`./start.sh` automatically sets up the Python virtual environment, installs backend & frontend dependencies on first run, launches FastAPI (`127.0.0.1:8765`) and Vite (`localhost:5173`), and opens Clarity in your browser.

## UX Overview

- **Home**: One central omnibox with **Ask Clarity** (FTS5 search + grounded synthesis with citations), **Dump & Organize** (auto-extracts summary, tasks, waiting-on items, open questions, tags), and a **paperclip icon** for imports & settings.
- **Outstanding**: Unified dashboard/inbox with:
  - **Incoming to Organize** with **1-click Merge** (combine Gemini, Granola, and Supernote captures for the same meeting without overwriting any source)
  - **My Tasks** with inline quick-add
  - **Waiting on Others**
  - **Open Questions** with inline **Resolve** (written directly back to the Markdown file)
- **Digest**: Weekly synthesis (7d / 14d / 30d) + **1-click Meeting Prep Brief** by topic.
- **Catalog**: Filterable by `Meeting`, `Idea`, `Architecture`, `Research`, and `Supernote`, with a clean Note Reader showing **Clarity View**, **Gemini**, **Granola**, **Supernote**, and editable **Raw `.md`**.

## Sources (MVP)

- **Granola (Free Plan)**: Markdown paste + deduplicated CSV import.
- **Supernote**: `.note`, `.pdf`, `.png`/`.jpg`, and `.txt` upload + macOS Google Drive Supernote folder sync.
- **Gemini Summaries**: `.docx` and `.md` upload + auto-detected macOS Google Drive `Meet Recordings` folder sync.
- **AI Engine**: Works offline by default (`offline`), with optional **Gemini API** or **Local Ollama** toggle in Settings.

## Vault Layout

```text
~/ClarityVault/
├── Notes/          # Obsidian-compatible YYYY-MM-DD-slug.md files with YAML frontmatter
├── Attachments/    # Imported Supernote .note / .pdf / .png files
└── .clarity/       # SQLite FTS5 index (clarity.db) and settings.json
```
