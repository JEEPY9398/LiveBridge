"""Tests for 4-language i18n completeness, semver parsing, and sanitized diagnostics export."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

from livebridge.config import AppConfig
from livebridge.diagnostics import configure_logging, export_diagnostics_zip, parse_semver
from livebridge.i18n import STRINGS, t


def test_i18n_all_languages_cover_english_keys() -> None:
    en_keys = set(STRINGS["en"].keys())
    for lang in ("fr", "tr", "es"):
        missing = en_keys - set(STRINGS[lang].keys())
        assert not missing, f"Missing i18n keys in '{lang}': {missing}"
    assert "Gain 120%" == t("lbl_gain", "en", pct=120)
    assert "Kazanç %120" == t("lbl_gain", "tr", pct=120)


def test_parse_semver() -> None:
    assert parse_semver("v1.2.0") > parse_semver("1.0.0")
    assert parse_semver("1.0.1") > parse_semver("1.0.0")
    assert parse_semver("v1.0.0") == parse_semver("1.0.0")


def test_diagnostics_zip_is_sanitized(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LIVEBRIDGE_LOG_DIR", str(tmp_path / "logs"))
    configure_logging()
    cfg = AppConfig(transcript_save_dir="/home/secret/path")
    zip_path = tmp_path / "diag.zip"
    export_diagnostics_zip(
        zip_path,
        cfg,
        input_devices=["USB Mic"],
        output_devices=["Transmitter 3.5mm"],
        secret_backend="OS Keychain",
    )
    assert zip_path.exists()
    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        assert "system_info.json" in names
        info = json.loads(zf.read("system_info.json").decode("utf-8"))
        assert "api_key" not in info["config_sanitized"]
        assert info["config_sanitized"]["transcript_save_dir"] == "<redacted>"
        assert info["audio_outputs"] == ["Transmitter 3.5mm"]
