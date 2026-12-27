"""Rotating file logging, sanitized diagnostics zip export, and GitHub update check."""

from __future__ import annotations

import json
import logging
import platform
import sys
import urllib.request
import zipfile
from dataclasses import asdict
from datetime import datetime
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any

from . import APP_NAME, MODEL_ID, __version__
from .config import AppConfig
from .paths import log_dir

log = logging.getLogger(__name__)


def configure_logging(level: int = logging.INFO) -> Path:
    """Configure console + rotating file logging (~3 MB x 3 files)."""
    logs_path = log_dir() / "livebridge.log"
    root = logging.getLogger()
    root.setLevel(level)

    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    if not any(isinstance(h, RotatingFileHandler) for h in root.handlers):
        try:
            fh = RotatingFileHandler(
                logs_path, maxBytes=3 * 1024 * 1024, backupCount=3, encoding="utf-8"
            )
            fh.setFormatter(fmt)
            root.addHandler(fh)
        except OSError:
            pass

    if not any(isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler) for h in root.handlers):
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)

    return logs_path


def _sanitize_config(config: AppConfig) -> dict[str, Any]:
    data = asdict(config)
    # Strip any potentially sensitive or user-identifying paths/keys
    data.pop("api_key", None)
    data["transcript_save_dir"] = "<redacted>"
    return data


def export_diagnostics_zip(
    dest_path: Path,
    config: AppConfig,
    *,
    input_devices: list[str] | None = None,
    output_devices: list[str] | None = None,
    secret_backend: str = "",
) -> Path:
    """Export a sanitized diagnostics bundle (.zip) with zero API keys or transcripts."""
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    try:
        import PySide6

        pyside_ver = getattr(PySide6, "__version__", "unknown")
    except Exception:  # noqa: BLE001
        pyside_ver = "unknown"

    system_info = {
        "app": APP_NAME,
        "version": __version__,
        "model": MODEL_ID,
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "os": platform.platform(),
        "machine": platform.machine(),
        "python": sys.version,
        "pyside6": pyside_ver,
        "secret_backend": secret_backend,
        "audio_inputs": input_devices or [],
        "audio_outputs": output_devices or [],
        "config_sanitized": _sanitize_config(config),
    }

    with zipfile.ZipFile(dest_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("system_info.json", json.dumps(system_info, indent=2, ensure_ascii=False))
        logs_root = log_dir()
        for log_file in sorted(logs_root.glob("livebridge.log*")):
            try:
                zf.write(log_file, arcname=f"logs/{log_file.name}")
            except OSError:
                pass

    return dest_path


def parse_semver(version_str: str) -> tuple[int, ...]:
    cleaned = version_str.strip().lstrip("vV").split("-", 1)[0]
    parts: list[int] = []
    for seg in cleaned.split("."):
        try:
            parts.append(int(seg))
        except ValueError:
            parts.append(0)
    return tuple(parts or [0])


def check_github_latest_release(
    repo: str,
    current_version: str = __version__,
    timeout_sec: float = 5.0,
) -> tuple[bool, str, str]:
    """Query GitHub Releases API for a newer version.

    Returns (update_available, latest_version, release_url).
    """
    slug = repo.strip().strip("/")
    if "/" not in slug:
        return False, current_version, ""
    url = f"https://api.github.com/repos/{slug}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"{APP_NAME}/{current_version}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        tag = str(payload.get("tag_name") or "").strip()
        html_url = str(payload.get("html_url") or f"https://github.com/{slug}/releases").strip()
        if not tag:
            return False, current_version, html_url
        latest = tag.lstrip("vV")
        is_newer = parse_semver(latest) > parse_semver(current_version)
        return is_newer, latest, html_url
    except Exception as exc:  # noqa: BLE001
        log.debug("Update check skipped (%s): %s", slug, exc)
        return False, current_version, ""
