"""Secure API key storage using OS Keychain (keyring) with a safe 0600 file fallback."""

from __future__ import annotations

import json
import logging
import os
from pathlib import Path

from .paths import fallback_credentials_path

log = logging.getLogger(__name__)

SERVICE_NAME = "livebridge"
API_KEY_ACCOUNT = "gemini_api_key"


def _keyring_allowed() -> bool:
    return os.environ.get("LIVEBRIDGE_DISABLE_KEYRING", "").strip() not in ("1", "true", "yes")


def _try_keyring():
    if not _keyring_allowed():
        return None
    try:
        import keyring
        from keyring.backends.fail import Keyring as FailKeyring

        backend = keyring.get_keyring()
        if isinstance(backend, FailKeyring):
            return None
        return keyring
    except Exception as exc:  # noqa: BLE001
        log.debug("OS keyring unavailable: %s", exc)
        return None


class SecretStore:
    """Reads and writes the Gemini API key via OS Keychain with 0600 local fallback."""

    def __init__(self, fallback_path: Path | None = None) -> None:
        self._fallback_path = fallback_path

    def _get_fallback_path(self) -> Path:
        return self._fallback_path or fallback_credentials_path()

    def backend_description(self) -> str:
        kr = _try_keyring()
        if kr is not None:
            name = type(kr.get_keyring()).__name__
            return f"OS Keychain ({name})"
        return "Local file (owner-only 0600)"

    def get_api_key(self) -> str:
        kr = _try_keyring()
        if kr is not None:
            try:
                val = kr.get_password(SERVICE_NAME, API_KEY_ACCOUNT)
                if val:
                    return val.strip()
            except Exception as exc:  # noqa: BLE001
                log.warning("Keyring read failed; falling back to local file: %s", exc)

        fb = self._get_fallback_path()
        if fb.exists():
            try:
                data = json.loads(fb.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return str(data.get(API_KEY_ACCOUNT, "")).strip()
            except (OSError, json.JSONDecodeError):
                pass
        return ""

    def set_api_key(self, api_key: str) -> None:
        key = api_key.strip()
        kr = _try_keyring()
        if kr is not None:
            try:
                if key:
                    kr.set_password(SERVICE_NAME, API_KEY_ACCOUNT, key)
                else:
                    try:
                        kr.delete_password(SERVICE_NAME, API_KEY_ACCOUNT)
                    except Exception:  # noqa: BLE001
                        pass
                # Clean up any stale plaintext fallback if keychain succeeded
                self._remove_fallback()
                return
            except Exception as exc:  # noqa: BLE001
                log.warning("Keyring write failed; using 0600 local file fallback: %s", exc)

        self._write_fallback(key)

    def _write_fallback(self, key: str) -> None:
        fb = self._get_fallback_path()
        if not key:
            self._remove_fallback()
            return
        fb.parent.mkdir(parents=True, exist_ok=True)
        tmp = fb.with_suffix(".tmp")
        tmp.write_text(json.dumps({API_KEY_ACCOUNT: key}, indent=2) + "\n", encoding="utf-8")
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        tmp.replace(fb)
        try:
            os.chmod(fb, 0o600)
        except OSError:
            pass

    def _remove_fallback(self) -> None:
        fb = self._get_fallback_path()
        if fb.exists():
            try:
                fb.unlink()
            except OSError:
                pass
