# Clarity

**Turn scattered meeting notes and handwritten captures into one follow-up list and a 1-click brief for your next meeting.**

Clarity is a local-first, radically minimalist macOS app that brings together Granola notes, Google Meet Gemini summaries, and Supernote captures into plain, Obsidian-compatible Markdown files in `~/ClarityVault/` — indexed locally with SQLite FTS5 and working **100% offline by default**.

---

## How Clarity Works: Import → Merge → Follow Up → Prep

```text
  Granola / Gemini / Supernote / Quick Dump
                     │
                     ▼
         1. IMPORT & ORGANIZE
    Auto-extracts summary, tasks, due dates,
     waiting-on items, and open questions
                     │
                     ▼
           2. 1-CLICK MERGE
  Combines Gemini + Granola + Supernote for the
  same meeting side-by-side — zero overwrites
                     │
                     ▼
             3. FOLLOW UP
    Due Now tiles, My Tasks, Waiting on Others,
       and Open Questions (with Resolve)
                     │
                     ▼
           4. 1-CLICK PREP
    Generate a Meeting Prep Brief by topic
   pulling prior notes, open tasks, & questions
```

### Watch Clarity in Action

- **Why Clarity? (23s Teaser)**: [docs/clarity-why.mp4](docs/clarity-why.mp4) — *Why scattered notes fail and what changes when every note becomes your next move.*
- **How It Works (32s Walkthrough)**: [docs/clarity-demo.mp4](docs/clarity-demo.mp4) — *Guided tour of Import → 1-Click Merge → Due Now → Meeting Prep Brief → Ask Clarity.*

### A 60-Second Demo

Suppose you just finished **Q4 Search & Sync Architecture Sync** with notes in two places:
1. **Import**: Paste your Granola notes into the Home omnibox (or click the paperclip to upload a Gemini `.docx` summary / sync your Google Drive `Meet Recordings` & `Supernote` folders).
2. **Merge**: Open **Today → Action & Due Now**. Clarity detects the matching meeting and offers **1-Click Merge** — combining both sources into one clean Markdown file in `~/ClarityVault/Notes/` while keeping **Gemini**, **Granola**, and **Supernote** intact in their own tabs.
3. **Follow Up**: Everything actionable surfaces automatically:
   - **Due Now** tiles highlight overdue and due-today tasks (with `+1d` snooze).
   - **My Tasks** lets you check items off or quick-add new ones with a due date.
   - **Waiting on Others** tracks delegated items (`Maya: Share sample CSV export`).
   - **Open Questions** lets you click **Resolve** and record the decision straight back into the `.md` file.
4. **Prep**: Before next week's sync, switch to **Today → Weekly & Prep**, click `architecture`, and get an instant **Meeting Prep Brief** with prior context, open tasks, blockers, and unresolved questions.

#### What Clarity Writes to `~/ClarityVault/`
Every note is a plain Markdown file you own forever (and can edit in Obsidian without losing custom YAML properties or custom `##` sections):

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

- **Radically minimalist UX**: A Google-Search-simple Home omnibox (**Ask Clarity**, **Dump & Organize**, plus a **paperclip** for imports & settings) and just **2 top-right links**: **Today** (`Action & Due Now` | `Weekly & Prep`) and **Catalog**.
- **You own your notes**: Atomic writes preserve unknown Obsidian YAML frontmatter and user-authored `##` sections verbatim.
- **Offline & private by default**: Instant SQLite FTS5 search (`Offline Search · Matching Snippets`), local-only CORS, and a per-session `X-Clarity-Token` protecting write endpoints. Optional **Gemini API** or **local Ollama** can be enabled anytime.

---

## Install & Run (macOS)

### Prerequisites
- **macOS**
- **Python 3.10+** (`python3 --version`)
- **Node.js 18+** & **npm** (`node --version`)
- **Git** (`git --version`)

### Option 1: 1-Command Installer (Recommended)

Clones Clarity into `~/Clarity`, installs Python/Node dependencies, builds the UI, creates `~/ClarityVault/`, adds the `clarity` CLI command, and creates `~/Applications/Clarity.app` for Spotlight:

```bash
curl -fsSL https://raw.githubusercontent.com/randeepgupta/clarity/main/install.sh | bash
```

Launch Clarity from anywhere:

```bash
source ~/.zshrc   # first time only
clarity --prod    # lightweight single-server mode (http://127.0.0.1:8765)
```

Or launch **Clarity** from Spotlight (`⌘ Space` → `Clarity`).

### Option 2: Clone & Run Locally

```bash
git clone https://github.com/randeepgupta/clarity.git
cd clarity
./install.sh      # sets up venv, installs deps, builds UI, adds 'clarity' CLI + Clarity.app
```

Or run directly with `./start.sh`:

```bash
./start.sh        # dev mode: FastAPI (127.0.0.1:8765) + Vite HMR (localhost:5173)
./start.sh --prod # production mode: single FastAPI server (127.0.0.1:8765)
```

Press `Ctrl+C` in Terminal to stop Clarity cleanly.

---

## Integrating with Google Drive (macOS)

Clarity syncs directly from your local **Google Drive for Desktop** mirror on macOS — no OAuth apps or cloud credentials required.

### 1. Install & Sign In to Google Drive for Desktop
1. Install [Google Drive for Desktop](https://www.google.com/drive/download/) and sign in.
2. Confirm your Drive is mounted under `~/Library/CloudStorage/GoogleDrive-<your-email>/My Drive/`.

### 2. Auto-Detected Folders
On startup, Clarity automatically scans `~/Library/CloudStorage/GoogleDrive-*/My Drive/` for:
- **Gemini Meet Summaries**: `My Drive/Meet Recordings` (imports `.docx`, `.md`, `.txt`)
- **Supernote Exports**: `My Drive/Supernote`, `My Drive/Supernote/EXPORT`, or `My Drive/Supernote/Note` (imports `.note`, `.pdf`, `.png`, `.jpg`, `.txt`)
- **Phone Voice Notes**: `My Drive/ClarityVoice` (or `My Drive/Voice Notes` — imports `.m4a`, `.mp3`, `.wav`, `.webm`, `.txt`, `.md`)

*(In Supernote, enable Google Drive sync under **Settings → Sync → Google Drive** so your exported notes land in `My Drive/Supernote`.)*

### 3. On-the-Fly Phone Voice Notes (iPhone / Android → Google Drive)
Capture thoughts while walking or right after a hallway chat in 3 seconds:
1. Create a folder named `ClarityVoice` in your Google Drive (`My Drive/ClarityVoice`).
2. On **iPhone** (Shortcuts app — bind to your Action Button or Lock Screen):
   - Add **Record Audio** *(or **Dictate Text** for instant offline text)* → **Save File** to `Google Drive / ClarityVoice`.
3. On your Mac, open Clarity → **Paperclip → Voice Notes → Sync Voice Notes Folder Now**:
   - Audio recordings are archived in `~/ClarityVault/Attachments/` (playable inline in the **Voice** tab), transcribed via **Gemini Audio** (when Gemini is enabled) or optional local `faster-whisper`, and organized into tasks, due dates, waiting-on items, and open questions.
   - Dictated `.txt`/`.md` files are indexed immediately with zero transcription needed.

### 4. Manual Folder Override & Syncing
1. Click the **paperclip icon** in the Home omnibox → **AI & Vault Settings**.
2. Verify or paste your custom paths into **Google Drive Meet Recordings Folder**, **Google Drive Supernote Folder**, and **Google Drive Voice Notes Folder**, then click **Save Settings**.
3. Switch to **Gemini Summaries**, **Supernote**, or **Voice Notes** and click **Sync Now** (files are hashed and deduplicated automatically).

> **macOS Permissions Tip:** If macOS blocks Terminal/Python from reading `~/Library/CloudStorage`, grant **Full Disk Access** to your terminal app in **System Settings → Privacy & Security → Full Disk Access**, then restart Clarity.

---

## Configuring AI: Offline, Gemini API, or Local Ollama

Clarity works **offline by default** using SQLite FTS5 + heuristic extraction. If an optional AI provider is unreachable or unconfigured, Clarity automatically falls back to offline mode.

### Option A: Gemini API (Optional)
1. Get an API key from [Google AI Studio](https://aistudio.google.com/apikey).
2. **Via the Clarity UI** (key is stored locally in `~/ClarityVault/.clarity/settings.json` and never returned in full to the browser):
   - Click the **paperclip icon** → **AI & Vault Settings**.
   - Set **AI Engine** to **Gemini API (Optional)**, paste your key, and click **Save Settings**.
3. **Or via Environment Variables**:
   ```bash
   export CLARITY_AI_PROVIDER=gemini
   export GEMINI_API_KEY="AIza..."
   export CLARITY_GEMINI_MODEL="gemini-2.5-flash"
   clarity --prod
   ```
   *(When Gemini is enabled, Clarity sends only the active note text being organized, or your query/topic + top matching note snippets — never raw binary attachments or unrelated vault notes.)*

### Option B: Local Ollama (100% Private Local LLM)
1. Install [Ollama for macOS](https://ollama.com/download) and pull a model:
   ```bash
   ollama pull llama3.2
   ```
2. **Via the Clarity UI**: Paperclip → **AI & Vault Settings** → **Local Ollama (Optional)** → set URL (`http://localhost:11434`) and model (`llama3.2`).
3. **Or via Environment Variables**:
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
| **Supernote** | `.txt`, `.pdf`, `.png`/`.jpg`, `.note`, Drive sync | `.txt` and text-layer `.pdf` are full-text searchable; `.png`/`.jpg`, image-only `.pdf`, and raw `.note` files are archived as attachments with an inline **Add Recognized Text** editor in the Note Reader to make handwriting searchable |
| **Voice Notes** | `.m4a`, `.mp3`, `.wav`, `.webm`, `.txt`, `.md`, Drive `ClarityVoice` sync | Dictated `.txt`/`.md` and transcribed audio (via Gemini Audio or optional local `faster-whisper`) are full-text searchable; untranscribed audio is archived with an inline audio player + **Add Transcript** editor in the **Voice** tab |

## Vault Layout

```text
~/ClarityVault/
├── Notes/          # Obsidian-compatible YYYY-MM-DD-slug.md files with YAML frontmatter
├── Attachments/    # Archived Supernote .note / .pdf / .png files
└── .clarity/       # SQLite FTS5 index (clarity.db) and settings.json
```
