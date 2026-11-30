# Clarity

**Turn scattered meeting notes, handwritten captures, and phone voice notes into one follow-up list and a 1-click brief for your next meeting.**

Clarity is a local-first, radically minimalist macOS app that brings together **Granola**, **Google Meet Gemini**, **Supernote**, and **Phone Voice Notes** into plain, Obsidian-compatible Markdown files in `~/ClarityVault/` — indexed locally with SQLite FTS5 and working **100% offline by default**.

- **Launch Trailer (35s)**: [docs/clarity-launch.mp4](docs/clarity-launch.mp4)
- **Guided Walkthrough (32s)**: [docs/clarity-demo.mp4](docs/clarity-demo.mp4)

---

## The Workflow: Import → Merge → Follow Up → Prep

```text
  Granola · Gemini · Supernote · Voice Notes · Quick Dump
                            │
                            ▼
                 1. IMPORT & ORGANIZE
        Extracts summary, tasks, due dates, waiting-on
                items, and open questions
                            │
                            ▼
                   2. 1-CLICK MERGE
      Combines Gemini, Granola, Supernote, and Voice for
       the same meeting side-by-side — zero overwrites
                            │
                            ▼
                     3. FOLLOW UP
       Due Now tiles, My Tasks, Waiting on Others, and
               Open Questions (with Resolve)
                            │
                            ▼
                    4. 1-CLICK PREP
         Generate a Meeting Prep Brief by topic with
          prior context, open tasks, and blockers
```

### A 60-Second Example

1. **Capture or Import**: Paste Granola notes into the omnibox, drop a voice memo from your phone into `Google Drive / ClarityVoice`, or click the **paperclip** to import Gemini `.docx` summaries and Supernote files.
2. **Merge**: Open **Focus → Action & Due Now**. Clarity detects matching meetings and suggests **1-Click Merge** — combining every source into one Markdown file in `~/ClarityVault/Notes/` while keeping each source intact in its own tab.
3. **Follow Up**: **Due Now** tiles surface overdue and due-today tasks (`MM/DD/YYYY`, with `+1d` snooze); **My Tasks**, **Waiting on Others**, and **Open Questions** (with inline **Resolve**) keep every loop closed.
4. **Prep**: Switch to **Focus → Weekly & Prep**, click a topic chip, and generate a **Meeting Prep Brief** before your next sync.

#### Plain Markdown You Own (`~/ClarityVault/Notes/`)

```markdown
---
id: 2026-11-29-q4-search-sync-architecture-sync
title: Q4 Search & Sync Architecture Sync
date: '2026-11-29'
category: Meeting
status: organized
sources: [gemini, granola]
tags: [architecture, clarity, q4, search]
attendees: [Devon, Maya, Randeep]
---

# Q4 Search & Sync Architecture Sync

## Clarity Summary
- Agreed to keep plain Obsidian-compatible Markdown files as the single source of truth with SQLite FTS5.

## My Tasks
- [ ] Benchmark FTS5 query latency with 5,000 markdown notes (due: 2026-11-29)

## Waiting on Others
- [ ] Maya: Share sample Granola Free Plan CSV export

## Open Questions
- [ ] Should we support automatic background Drive sync every 15 minutes?

## Gemini Summary
...

## Granola Notes
...
```

---

## Key Principles

- **Radically minimalist UX**: A Google-Search-simple Home omnibox (**Ask Clarity**, **Dump & Organize**, and a **paperclip** for imports & settings), a persistent search/dump bar in the header, and just **2 top-right links**: **Focus** (`Action & Due Now` | `Weekly & Prep`) and **Catalog**.
- **Full ownership & Obsidian safety**: Atomic writes preserve custom Obsidian YAML frontmatter and user-authored `##` sections verbatim. Edit any tab inline in **Catalog** and click **Re-organize** to reconcile tasks without losing completed items.
- **Offline & private by default**: Instant local SQLite FTS5 search (`Offline Search · Matching Snippets`), local-only CORS, and a per-session `X-Clarity-Token` on write endpoints. Optional **Gemini API** or **local Ollama** can be toggled on anytime.

---

## Install & Run (macOS)

**Prerequisites**: macOS · Python 3.10+ · Node.js 18+ & npm · Git

### 1-Command Native App Installer (Recommended — Zero Terminal)

Clones Clarity to `~/Clarity`, builds the UI, creates `~/ClarityVault/`, registers a silent macOS **`launchd` login daemon** (auto-starts in the background on Mac login and syncs configured Drive folders every 5 minutes), and installs a native **`~/Applications/Clarity.app`** (`WKWebView` desktop window with custom icon — no Terminal window):

```bash
curl -fsSL https://raw.githubusercontent.com/randeepgupta/clarity/main/install.sh | bash
```

Open **Clarity** anytime from **Spotlight** (`⌘ Space` → `Clarity`), your Dock, or the `clarity` CLI:

```bash
source ~/.zshrc   # first time only
clarity           # opens the native macOS Clarity desktop window
clarity web       # opens http://127.0.0.1:8765 in your browser
clarity status    # check background daemon health & log path
clarity restart   # restart the background daemon (also: stop | start | logs)
```

### Clone & Run Locally (Development)

```bash
git clone https://github.com/randeepgupta/clarity.git
cd clarity
./install.sh        # install native Clarity.app + launchd login daemon
# — or run foreground dev/desktop modes directly —
./start.sh          # dev mode: FastAPI --reload (8765) + Vite HMR (5173)
./start.sh --desktop # open native macOS desktop window directly
./start.sh --prod   # single-server browser mode (http://127.0.0.1:8765)
```

---

## Google Drive & Phone Voice Notes (macOS)

Clarity syncs directly from your local **Google Drive for Desktop** mirror (`~/Library/CloudStorage/GoogleDrive-<you>/My Drive/`) — no OAuth apps or cloud servers required.

### Auto-Detected Drive Folders
- **Gemini Meet Summaries**: `My Drive/Meet Recordings` (`.docx`, `.md`, `.txt`)
- **Supernote Exports**: `My Drive/Supernote`, `Supernote/EXPORT`, or `Supernote/Note` (`.note`, `.pdf`, `.png`, `.jpg`, `.txt`)
- **Phone Voice Notes**: `My Drive/ClarityVoice` or `My Drive/Voice Notes` (`.m4a`, `.mp3`, `.wav`, `.webm`, `.txt`, `.md`)

You can override any folder path in **Paperclip → AI & Vault Settings** and trigger deduplicated syncs from each import tab.

### On-the-Fly Phone Voice Notes (iPhone / Android → Google Drive)
1. Create `My Drive/ClarityVoice` in Google Drive.
2. On **iPhone** (Shortcuts app — bind to your Action Button or Lock Screen): **Record Audio** *(or **Dictate Text** for instant offline text)* → **Save File** to `Google Drive / ClarityVoice`.
3. In Clarity, open **Paperclip → Voice Notes → Sync Voice Notes Folder Now**. Recordings are archived in `Attachments/` with an inline audio player in the **Voice** tab, transcribed via Gemini Audio (when enabled) or optional local `faster-whisper`, and organized into tasks & follow-ups.

> **macOS Permissions Tip**: If macOS blocks reading `~/Library/CloudStorage`, grant **Full Disk Access** to your terminal app in **System Settings → Privacy & Security → Full Disk Access**, then restart Clarity.

---

## Optional AI Setup (Gemini API or Local Ollama)

Clarity works **offline by default** and falls back to offline mode if an AI provider is unreachable.

### Gemini API
1. Get a key from [Google AI Studio](https://aistudio.google.com/apikey).
2. Configure via **Paperclip → AI & Vault Settings → Gemini API** (stored locally in `~/ClarityVault/.clarity/settings.json`; the full key is never returned to the browser), or via env vars:
   ```bash
   export CLARITY_AI_PROVIDER=gemini
   export GEMINI_API_KEY="AIza..."
   export CLARITY_GEMINI_MODEL="gemini-2.5-flash"
   clarity --prod
   ```
   *What is sent to Google when enabled*: only the note text being organized, your query/topic + top matching note snippets, and (for audio voice notes) the audio file being transcribed. Images, PDFs, `.note` files, and unrelated vault notes are never sent.

### Local Ollama (100% Private Local LLM)
1. Install [Ollama](https://ollama.com/download) and pull a model (`ollama pull llama3.2`).
2. Configure via **Paperclip → AI & Vault Settings → Local Ollama**, or via env vars:
   ```bash
   export CLARITY_AI_PROVIDER=ollama
   export CLARITY_OLLAMA_URL="http://localhost:11434"
   export CLARITY_OLLAMA_MODEL="llama3.2"
   clarity --prod
   ```

---

## Sources & Searchability

| Source | Formats | Searchability |
| :--- | :--- | :--- |
| **Granola (Free Plan)** | Markdown paste, deduplicated CSV | Full-text indexed in SQLite FTS5 |
| **Gemini Summaries** | `.docx`, `.md`, Drive `Meet Recordings` sync | Full-text indexed in SQLite FTS5 |
| **Supernote** | `.txt`, `.pdf`, `.png`/`.jpg`, `.note`, Drive sync | `.txt` and text-layer `.pdf` are full-text searchable; images, image-only `.pdf`, and raw `.note` files are archived with an inline **Add Recognized Text** editor |
| **Voice Notes** | `.m4a`, `.mp3`, `.wav`, `.webm`, `.txt`, `.md`, Drive `ClarityVoice` sync | Dictated `.txt`/`.md` and transcribed audio (Gemini Audio or local `faster-whisper`) are full-text searchable; untranscribed audio is archived with an inline audio player + **Add Transcript** editor |

## Vault Layout

```text
~/ClarityVault/
├── Notes/          # Obsidian-compatible YYYY-MM-DD-slug.md files with YAML frontmatter
├── Attachments/    # Archived Supernote (.note/.pdf/.png) and Voice (.m4a/.mp3/.wav) files
└── .clarity/       # SQLite FTS5 index (clarity.db) and settings.json
```
