"""Tests for SecretStore fallback, AppConfig persistence, and legacy sermon-translator migration."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

from livebridge.config import AppConfig
from livebridge.profiles import ProfileStore
from livebridge.secrets import SecretStore


def test_secret_store_fallback_permissions(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LIVEBRIDGE_DISABLE_KEYRING", "1")
    fb = tmp_path / "credentials.json"
    store = SecretStore(fallback_path=fb)
    store.set_api_key("AIza-secret-123")

    assert store.get_api_key() == "AIza-secret-123"
    if os.name != "nt":
        assert stat.S_IMODE(os.stat(fb).st_mode) == 0o600
    assert "0600" in store.backend_description()

    store.set_api_key("")
    assert store.get_api_key() == ""
    assert not fb.exists()


def test_config_roundtrip_and_favorites(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LIVEBRIDGE_CONFIG_DIR", str(tmp_path))
    monkeypatch.setenv("LIVEBRIDGE_DISABLE_KEYRING", "1")
    cfg = AppConfig(
        lang_a="de",
        lang_b="ja",
        active_direction="b_to_a",
        ui_language="fr",
        captions_bg_mode="chroma_green",
        input_gain=9.0,
    )
    cfg.add_favorite_pair("de", "ja")
    cfg.save()

    loaded = AppConfig.load()
    assert loaded.source_language_code() == "ja"
    assert loaded.target_language_code() == "de"
    assert loaded.ui_language == "fr"
    assert loaded.captions_bg_mode == "chroma_green"
    assert loaded.input_gain == 3.0
    assert loaded.favorite_pairs[0] == ["de", "ja"]


def test_legacy_migration_imports_without_modifying_legacy(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LIVEBRIDGE_DISABLE_KEYRING", "1")
    monkeypatch.setenv("LIVEBRIDGE_CONFIG_DIR", str(tmp_path / "lb_cfg"))
    monkeypatch.setenv("LIVEBRIDGE_DATA_DIR", str(tmp_path / "lb_data"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))

    legacy_dir = tmp_path / "xdg" / "gemini-sermon-translator"
    legacy_dir.mkdir(parents=True)
    legacy_cfg = legacy_dir / "config.json"
    legacy_payload = {
        "api_key": "legacy-key-999",
        "direction": "tr_to_fr",
        "voice_mode": "preset",
        "preset_voice_name": "Orus",
        "sermon_topic": "Grace & Peace",
        "custom_glossary": "louange -> övgü",
    }
    legacy_cfg.write_text(json.dumps(legacy_payload), encoding="utf-8")

    secrets = SecretStore()
    profiles = ProfileStore()
    cfg = AppConfig.load(secrets=secrets, profiles=profiles, allow_legacy_migration=True)

    assert cfg.lang_a == "fr" and cfg.lang_b == "tr"
    assert cfg.active_direction == "b_to_a"
    assert cfg.active_profile_id == "church_protestant"
    assert cfg.preset_voice_name == "Orus"
    assert cfg.first_run_completed is True
    assert secrets.get_api_key() == "legacy-key-999"
    assert profiles.get_profile("church_protestant").topic == "Grace & Peace"
    # Original legacy file remains untouched
    assert json.loads(legacy_cfg.read_text(encoding="utf-8"))["api_key"] == "legacy-key-999"
