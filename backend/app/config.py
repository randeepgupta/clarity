from __future__ import annotations

import glob
import json
import os
from pathlib import Path
from typing import Any


DEFAULT_VAULT_PATH = Path(
    os.environ.get("CLARITY_VAULT_PATH", str(Path.home() / "ClarityVault"))
).expanduser()


def detect_gdrive_folders() -> dict[str, str]:
    """Auto-detect macOS Google Drive Meet Recordings, Supernote, and Voice Notes folders."""
    detected: dict[str, str] = {"gemini_folder": "", "supernote_folder": "", "voice_folder": ""}
    try:
        cloud_storage = Path.home() / "Library" / "CloudStorage"
        if not cloud_storage.exists():
            return detected

        drive_roots = sorted(glob.glob(str(cloud_storage / "GoogleDrive-*")))
        for root in drive_roots:
            my_drive = Path(root) / "My Drive"
            if not my_drive.exists():
                continue
            meet_dir = my_drive / "Meet Recordings"
            if meet_dir.exists() and not detected["gemini_folder"]:
                detected["gemini_folder"] = str(meet_dir)
            for sn_name in ("Supernote", "Supernote/EXPORT", "Supernote/Note"):
                sn_dir = my_drive / sn_name
                if sn_dir.exists() and not detected["supernote_folder"]:
                    detected["supernote_folder"] = str(sn_dir)
            for v_name in ("ClarityVoice", "Voice Notes", "Clarity/Voice"):
                v_dir = my_drive / v_name
                if v_dir.exists() and not detected["voice_folder"]:
                    detected["voice_folder"] = str(v_dir)
    except OSError:
        return detected
    return detected


class ClarityConfig:
    def __init__(self, vault_path: Path | None = None, ensure: bool = False) -> None:
        self.vault_path: Path = (vault_path or DEFAULT_VAULT_PATH).expanduser()
        self.notes_dir: Path = self.vault_path / "Notes"
        self.attachments_dir: Path = self.vault_path / "Attachments"
        self.meta_dir: Path = self.vault_path / ".clarity"
        self.db_path: Path = self.meta_dir / "clarity.db"
        self.settings_path: Path = self.meta_dir / "settings.json"
        if ensure:
            self.ensure_dirs()

    def ensure_dirs(self) -> None:
        self.vault_path.mkdir(parents=True, exist_ok=True)
        self.notes_dir.mkdir(parents=True, exist_ok=True)
        self.attachments_dir.mkdir(parents=True, exist_ok=True)
        self.meta_dir.mkdir(parents=True, exist_ok=True)

    def load_settings(self) -> dict[str, Any]:
        detected = detect_gdrive_folders()
        defaults: dict[str, Any] = {
            "vault_path": str(self.vault_path),
            "ai_provider": os.environ.get("CLARITY_AI_PROVIDER", "offline"),
            "gemini_api_key": os.environ.get("GEMINI_API_KEY", ""),
            "gemini_model": os.environ.get("CLARITY_GEMINI_MODEL", "gemini-2.5-flash"),
            "ollama_url": os.environ.get("CLARITY_OLLAMA_URL", "http://localhost:11434"),
            "ollama_model": os.environ.get("CLARITY_OLLAMA_MODEL", "llama3.2"),
            "gemini_drive_folder": detected["gemini_folder"],
            "supernote_drive_folder": detected["supernote_folder"],
            "voice_drive_folder": detected["voice_folder"],
            "detected_gemini_folder": detected["gemini_folder"],
            "detected_supernote_folder": detected["supernote_folder"],
            "detected_voice_folder": detected["voice_folder"],
        }
        if self.settings_path.exists():
            try:
                saved = json.loads(self.settings_path.read_text(encoding="utf-8"))
                defaults.update({k: v for k, v in saved.items() if v is not None})
            except Exception:
                pass
        # Always expose latest auto-detected paths as hints
        defaults["detected_gemini_folder"] = detected["gemini_folder"]
        defaults["detected_supernote_folder"] = detected["supernote_folder"]
        defaults["detected_voice_folder"] = detected["voice_folder"]
        return defaults

    def public_settings(self, settings: dict[str, Any] | None = None) -> dict[str, Any]:
        """Return settings safe for browser exposure (never returns the full Gemini API key)."""
        s = settings if settings is not None else self.load_settings()
        raw_key = str(s.get("gemini_api_key") or "").strip()
        preview = ""
        if len(raw_key) >= 8:
            preview = f"{raw_key[:4]}…{raw_key[-4:]}"
        elif raw_key:
            preview = "••••"
        redacted = dict(s)
        redacted.pop("gemini_api_key", None)
        redacted["gemini_api_key_configured"] = bool(raw_key)
        redacted["gemini_api_key_preview"] = preview
        return redacted

    def save_settings(self, updates: dict[str, Any]) -> dict[str, Any]:
        current = self.load_settings()
        if updates.get("clear_gemini_api_key"):
            current["gemini_api_key"] = ""
        elif updates.get("gemini_api_key") and str(updates["gemini_api_key"]).strip():
            current["gemini_api_key"] = str(updates["gemini_api_key"]).strip()

        for key in (
            "ai_provider",
            "gemini_model",
            "ollama_url",
            "ollama_model",
            "gemini_drive_folder",
            "supernote_drive_folder",
            "voice_drive_folder",
        ):
            if key in updates and updates[key] is not None:
                current[key] = updates[key]
        to_persist = {
            k: current[k]
            for k in (
                "ai_provider",
                "gemini_api_key",
                "gemini_model",
                "ollama_url",
                "ollama_model",
                "gemini_drive_folder",
                "supernote_drive_folder",
                "voice_drive_folder",
            )
        }
        self.ensure_dirs()
        self.settings_path.write_text(
            json.dumps(to_persist, indent=2), encoding="utf-8"
        )
        return self.load_settings()


config = ClarityConfig()
