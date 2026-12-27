"""Headless PySide6 smoke tests for LiveBridge MainWindow, Captions, Wizard, Profiles, Settings & Usage."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

from livebridge.config import AppConfig
from livebridge.profiles import ProfileStore
from livebridge.secrets import SecretStore
from livebridge.ui.captions_window import CaptionsWindow
from livebridge.ui.dialogs import SettingsDialog, UsageDialog
from livebridge.ui.main_window import MainWindow
from livebridge.ui.profile_dialog import ProfileManagerDialog
from livebridge.ui.wizard import SetupWizard
from livebridge.usage import UsageTracker

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("LIVEBRIDGE_DISABLE_KEYRING", "1")


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app  # type: ignore[return-value]


def test_main_window_bilingual_i18n_and_captions(qapp: QApplication, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LIVEBRIDGE_CONFIG_DIR", str(tmp_path / "cfg"))
    monkeypatch.setenv("LIVEBRIDGE_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("LIVEBRIDGE_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("LIVEBRIDGE_DISABLE_KEYRING", "1")

    secrets = SecretStore()
    profiles = ProfileStore()
    usage = UsageTracker()
    cfg = AppConfig(
        lang_a="en",
        lang_b="es",
        first_run_completed=True,
        check_updates_on_startup=False,
        transcript_save_dir=str(tmp_path / "transcripts"),
    )

    win = MainWindow(config=cfg, secrets=secrets, profiles=profiles, usage=usage)
    win.show()
    qapp.processEvents()

    # Switch UI language live across all 4 languages
    for lang_code, expected_start in [("fr", "Démarrer"), ("tr", "Çeviriyi"), ("es", "Iniciar"), ("en", "Start")]:
        win.config.ui_language = lang_code  # type: ignore[assignment]
        win._retranslate_ui()
        assert expected_start in win.start_stop_btn.text()

    # Flip bilingual pair
    win.bilingual_switch.set_direction("b_to_a", emit=True)
    assert win.config.source_language_code() == "es"
    assert win.config.target_language_code() == "en"

    # Pop-out captions window receives live transcript updates
    win._on_open_captions()
    win._on_input_transcript("Hola a todos.", "es", "en")
    win._on_output_transcript("Hello everyone.", "es", "en")
    qapp.processEvents()
    assert win._captions_window is not None
    assert "Hello everyone." in win._captions_window._translated_label.text()

    # Verify scroll-free fit inside 700px height
    assert win.minimumHeight() <= 700

    win.close()


def test_dialogs_profile_manager_and_wizard(qapp: QApplication, tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("LIVEBRIDGE_CONFIG_DIR", str(tmp_path / "cfg2"))
    monkeypatch.setenv("LIVEBRIDGE_DATA_DIR", str(tmp_path / "data2"))
    monkeypatch.setenv("LIVEBRIDGE_DISABLE_KEYRING", "1")

    secrets = SecretStore()
    profiles = ProfileStore()
    usage = UsageTracker()
    cfg = AppConfig(transcript_save_dir=str(tmp_path))

    # Settings dialog saves key to SecretStore and updates UI language
    settings = SettingsDialog(cfg, secrets)
    settings.api_key_edit.setText("key-livebridge-test")
    settings.echo_target_cb.setChecked(True)
    settings.apply_to_config(cfg)
    assert secrets.get_api_key() == "key-livebridge-test"
    assert cfg.echo_target_language is True
    settings.close()

    # Profile Manager dialog edits & persists custom term
    pm = ProfileManagerDialog(profiles, "conference")
    pm.topic_edit.setText("Global AI Summit")
    pm._on_add_term()
    pm._persist_editor_to_store()
    assert profiles.get_profile("conference").topic == "Global AI Summit"
    pm.close()

    # Usage dialog (including populated recent_sessions history)
    usage.start_session("en", "es")
    usage.add_active_seconds(45.0)
    usage.record_server_usage({"prompt_tokens": 1200, "response_tokens": 1100, "total_tokens": 2300})
    usage.end_session()
    udlg = UsageDialog(cfg, usage)
    udlg.refresh()
    assert "2.3k" in udlg.quota_headline.text()
    assert udlg.table.rowCount() == 1
    assert "$" in udlg.table.item(0, 5).text()
    udlg.close()

    # Captions window Chroma Green mode
    cap = CaptionsWindow(cfg)
    cap._bg_combo.setCurrentIndex(2)  # chroma_green
    assert cfg.captions_bg_mode == "chroma_green"
    cap.close()

    # Setup Wizard instantiation
    from livebridge.audio_engine import AudioEngine

    eng = AudioEngine()
    wiz = SetupWizard(cfg, secrets, profiles, eng)
    wiz.apply_results()
    assert cfg.first_run_completed is True
    wiz.close()
    eng.shutdown()
