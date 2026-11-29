# Clarity

A local-first, radically minimalist personal knowledge hub for macOS.

Clarity stores every note as a plain, Obsidian-compatible Markdown file with YAML frontmatter in `~/ClarityVault/`, indexed locally with SQLite FTS5. It works **100% offline by default**, with optional toggles for the **Gemini API** or **local Ollama**.

---

## Install & Run (macOS)

### Prerequisites
- **macOS**
- **Python 3.10+** (`python3 --version`)
- **Node.js 18+** & **npm** (`node --version`)
- **Git** (`git --version`)

### Option 1: 1-Command Installer (Recommended)

Run this in Terminal to clone Clarity into `~/Clarity`, install all Python/Node dependencies, build the UI, create `~/ClarityVault/`, install the `clarity` CLI command, and add `~/Applications/Clarity.app` for Spotlight:

```bash
curl -fsSL https://raw.githubusercontent.com/randeepgupta/clarity/main/install.sh | bash
```

Then start Clarity from anywhere:

```bash
source ~/.zshrc   # first time only
clarity --prod    # lightweight single-server mode (http://127.0.0.1:8765)
```

Or open **Clarity** directly from Spotlight (`⌘ Space` → `Clarity`).

### Option 2: Clone & Run Locally

```bash
git clone https://github.com/randeepgupta/clarity.git
cd clarity
./install.sh      # sets up venv, installs deps, builds UI, adds 'clarity' CLI + Clarity.app
```

Or skip the installer and launch straight away with `./start.sh`:

```bash
./start.sh        # dev mode: FastAPI (127.0.0.1:8765) + Vite HMR (localhost:5173)
./start.sh --prod # production mode: single FastAPI server (127.0.0.1:8765)
```

Press `Ctrl+C` in Terminal to stop Clarity cleanly.

---

## UX Overview

- **Home**: One central omnibox with **Ask Clarity** (FTS5 search + grounded synthesis with citations), **Dump & Organize** (auto-extracts summary, tasks, due dates, waiting-on items, open questions, and tags), and a **paperclip icon** for imports & settings.
- **Today** *(unified Action + Digest hub)*:
  - **Action & Due Now**: **Due Now** dashboard tiles (Overdue, Due Today, Next 3 Days with `+1d` snooze), **Incoming to Organize** with **1-Click Merge** (combines Gemini, Granola, and Supernote captures side-by-side), **My Tasks** with inline quick-add + date picker, **Waiting on Others**, and **Open Questions** with inline **Resolve**.
  - **Weekly & Prep**: **Weekly Synthesis** (7d / 14d / 30d) + **1-Click Meeting Prep Brief** by topic.
- **Catalog**: Filterable by `Meeting`, `Idea`, `Architecture`, `Research`, and `Supernote`, with a clean Note Reader showing **Clarity View**, **Gemini**, **Granola**, **Supernote**, and editable **Raw `.md`**.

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

*(In Supernote, enable Google Drive sync under **Settings → Sync → Google Drive** so your exported notes land in `My Drive/Supernote`.)*

### 3. Manual Folder Override & Syncing
1. Click the **paperclip icon** in the Home omnibox → **AI & Vault Settings**.
2. Verify or paste your custom paths into:
   - **Google Drive Meet Recordings Folder**
   - **Google Drive Supernote Folder**
3. Click **Save Settings**.
4. Switch to the **Gemini Summaries** or **Supernote** tab in the paperclip modal and click **Sync Meet Recordings Now** or **Sync Supernote Folder Now**.
   - Files are hashed and deduplicated automatically, so clicking Sync again only imports new or modified files.

> **macOS Permissions Tip:** If macOS blocks terminal/Python from reading `~/Library/CloudStorage`, grant **Full Disk Access** (or Files & Folders access) to your terminal app (Terminal / iTerm / Warp) in **System Settings → Privacy & Security → Full Disk Access**, then restart Clarity.

---

## Configuring AI: Offline, Gemini API, or Local Ollama

Clarity works **offline by default** using SQLite FTS5 + heuristic extraction. If an optional AI provider is unreachable or unconfigured, Clarity automatically falls back to offline mode.

### Option A: Gemini API (Recommended for Rich Synthesis)
1. Get an API key from [Google AI Studio](https://aistudio.google.com/apikey).
2. **Via the Clarity UI (persisted in `~/ClarityVault/.clarity/settings.json`)**:
   - Click the **paperclip icon** → **AI & Vault Settings**.
   - Set **AI Engine** to **Gemini API (Optional)**.
   - Paste your key into **Gemini API Key** (e.g., `AIza...`).
   - Optionally change **Gemini Model** (defaults to `gemini-2.5-flash`).
   - Click **Save Settings**.
3. **Or via Environment Variables** before running Clarity:
   ```bash
   export CLARITY_AI_PROVIDER=gemini
   export GEMINI_API_KEY="AIza..."
   export CLARITY_GEMINI_MODEL="gemini-2.5-flash"
   clarity --prod
   ```

### Option B: Local Ollama (100% Private Local LLM)
1. Install [Ollama for macOS](https://ollama.com/download) and pull a model:
   ```bash
   ollama pull llama3.2
   ```
   *(Make sure Ollama is running locally on `http://localhost:11434`.)*
2. **Via the Clarity UI**:
   - Click the **paperclip icon** → **AI & Vault Settings**.
   - Set **AI Engine** to **Local Ollama (Optional)**.
   - Set **Ollama Base URL** (`http://localhost:11434`) and **Ollama Model** (e.g., `llama3.2` or `qwen2.5`).
   - Click **Save Settings**.
3. **Or via Environment Variables**:
   ```bash
   export CLARITY_AI_PROVIDER=ollama
   export CLARITY_OLLAMA_URL="http://localhost:11434"
   export CLARITY_OLLAMA_MODEL="llama3.2"
   clarity --prod
   ```

---

## Sources (MVP)

- **Granola (Free Plan)**: Markdown paste + deduplicated CSV import.
- **Supernote**: `.note`, `.pdf`, `.png`/`.jpg`, and `.txt` upload + macOS Google Drive Supernote folder sync.
- **Gemini Summaries**: `.docx` and `.md` upload + auto-detected macOS Google Drive `Meet Recordings` folder sync.

## Vault Layout

```text
~/ClarityVault/
├── Notes/          # Obsidian-compatible YYYY-MM-DD-slug.md files with YAML frontmatter
├── Attachments/    # Imported Supernote .note / .pdf / .png files
└── .clarity/       # SQLite FTS5 index (clarity.db) and settings.json
```
