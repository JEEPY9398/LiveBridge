"""Cross-platform OS directories and one-time legacy config discovery."""

from __future__ import annotations

import os
from pathlib import Path

from platformdirs import user_config_dir, user_data_dir, user_documents_dir, user_log_dir

from . import APP_ID


def config_dir() -> Path:
    override = os.environ.get("LIVEBRIDGE_CONFIG_DIR", "").strip()
    if override:
        p = Path(override)
    else:
        p = Path(user_config_dir(APP_ID, appauthor=False))
    p.mkdir(parents=True, exist_ok=True)
    return p


def data_dir() -> Path:
    override = os.environ.get("LIVEBRIDGE_DATA_DIR", "").strip()
    if override:
        p = Path(override)
    else:
        p = Path(user_data_dir(APP_ID, appauthor=False))
    p.mkdir(parents=True, exist_ok=True)
    return p


def log_dir() -> Path:
    override = os.environ.get("LIVEBRIDGE_LOG_DIR", "").strip()
    if override:
        p = Path(override)
    else:
        p = Path(user_log_dir(APP_ID, appauthor=False))
    p.mkdir(parents=True, exist_ok=True)
    return p


def default_transcript_dir() -> Path:
    try:
        docs = Path(user_documents_dir())
    except Exception:  # noqa: BLE001
        docs = Path.home() / "Documents"
    return docs / "LiveBridge Transcripts"


def config_file_path() -> Path:
    return config_dir() / "config.json"


def profiles_file_path() -> Path:
    return config_dir() / "profiles.json"


def usage_file_path() -> Path:
    return data_dir() / "usage.json"


def fallback_credentials_path() -> Path:
    return config_dir() / "credentials.json"


def legacy_gemini_sermon_config_path() -> Path:
    """Path of the earlier Gemini Sermon Translator prototype config (never touches Soniox)."""
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "gemini-sermon-translator" / "config.json"


def legacy_gemini_sermon_usage_path() -> Path:
    xdg = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg) if xdg else Path.home() / ".config"
    return base / "gemini-sermon-translator" / "usage.json"
