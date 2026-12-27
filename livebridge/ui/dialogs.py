"""Apple-styled Settings, Preset Voice Browser, and Live API Usage & Quota dialogs for LiveBridge."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..config import AppConfig, ThemeMode
from ..diagnostics import export_diagnostics_zip
from ..i18n import UI_LANGUAGE_OPTIONS, t
from ..live_client import VoiceItem, fetch_prebuilt_voices, test_api_connection
from ..secrets import SecretStore
from ..usage import UsageTracker, format_duration, format_tokens
from .icons import sf_icon
from .theme import get_palette
from .widgets import AppleSegmentedControl, AppleToggleSwitch


class _ApiTestThread(QThread):
    finished_result = Signal(bool, str)

    def __init__(self, api_key: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._api_key = api_key

    def run(self) -> None:
        ok, msg = test_api_connection(self._api_key)
        self.finished_result.emit(ok, msg)


class _VoicesFetchThread(QThread):
    fetched = Signal(list, object, str)

    def __init__(
        self,
        api_key: str,
        search: str,
        gender: str,
        page_token: str | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._api_key = api_key
        self._search = search
        self._gender = gender
        self._page_token = page_token

    def run(self) -> None:
        try:
            items, next_token = fetch_prebuilt_voices(
                api_key=self._api_key,
                search=self._search,
                gender=self._gender,
                page_size=80,
                page_token=self._page_token,
            )
            self.fetched.emit(items, next_token, "")
        except Exception as exc:  # noqa: BLE001
            self.fetched.emit([], None, str(exc))


class SettingsDialog(QDialog):
    """macOS System Settings styled preferences: OS Keychain API key, UI language, headset, theme & diagnostics."""

    run_wizard_requested = Signal()

    def __init__(
        self,
        config: AppConfig,
        secrets: SecretStore,
        *,
        input_devices: list[str] | None = None,
        output_devices: list[str] | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self._secrets = secrets
        self._input_devices = input_devices or []
        self._output_devices = output_devices or []
        self._test_thread: _ApiTestThread | None = None

        self.setWindowTitle(t("settings_title", config.ui_language))
        self.setModal(True)
        self.setMinimumWidth(600)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 20, 20, 18)
        root.setSpacing(14)

        # --- Group 1: Google AI Studio API Key ---
        api_group, api_lay = self._make_group("GOOGLE AI STUDIO API KEY")

        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self.api_key_edit = QLineEdit(secrets.get_api_key())
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_edit.setPlaceholderText(
            "Using GEMINI_API_KEY from environment"
            if config.api_key_from_env(secrets)
            else "Paste your Google AI Studio API key…"
        )
        self.toggle_key_btn = QPushButton("Show")
        self.toggle_key_btn.setCheckable(True)
        self.toggle_key_btn.setFixedWidth(64)
        self.toggle_key_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.toggle_key_btn.toggled.connect(self._on_toggle_key_visibility)

        self.test_btn = QPushButton("Test Key")
        self.test_btn.setFixedWidth(88)
        self.test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.test_btn.clicked.connect(self._on_test_key)

        key_row.addWidget(self.api_key_edit, 1)
        key_row.addWidget(self.toggle_key_btn)
        key_row.addWidget(self.test_btn)
        api_lay.addLayout(key_row)

        key_hint = QLabel(
            f"Storage backend: {secrets.backend_description()}. "
            "Leave blank to use GEMINI_API_KEY from your environment."
        )
        key_hint.setObjectName("MutedLabel")
        key_hint.setWordWrap(True)
        api_lay.addWidget(key_hint)

        self.test_status_label = QLabel("")
        self.test_status_label.setWordWrap(True)
        self.test_status_label.setVisible(False)
        api_lay.addWidget(self.test_status_label)
        root.addWidget(api_group)

        # --- Group 2: Translation & Headset Behavior ---
        beh_group, beh_lay = self._make_group("TRANSLATION & HEADSET BEHAVIOR")

        self.echo_target_cb = AppleToggleSwitch(
            "Echo speech already in the target language", config.theme, accent="blue"
        )
        self.echo_target_cb.setChecked(config.echo_target_language)
        beh_lay.addWidget(self.echo_target_cb)

        echo_hint = QLabel(
            "Off by default: output stays silent when speech is already in the target language. "
            "Turn on if listeners wear sound-isolating headsets."
        )
        echo_hint.setObjectName("MutedLabel")
        echo_hint.setWordWrap(True)
        beh_lay.addWidget(echo_hint)
        root.addWidget(beh_group)

        # --- Group 3: Appearance, Language & Storage ---
        pref_group, pref_lay = self._make_group("INTERFACE, STORAGE & UPDATES")

        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)

        def _row_lbl(text: str) -> QLabel:
            lbl = QLabel(text)
            lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            return lbl

        self.ui_lang_combo = QComboBox()
        self.ui_lang_combo.setFixedHeight(32)
        for code, label in UI_LANGUAGE_OPTIONS:
            self.ui_lang_combo.addItem(label, code)
        u_idx = self.ui_lang_combo.findData(config.ui_language)
        self.ui_lang_combo.setCurrentIndex(max(0, u_idx))
        grid.addWidget(_row_lbl("Interface language:"), 0, 0)
        grid.addWidget(self.ui_lang_combo, 0, 1)

        self.theme_combo = QComboBox()
        self.theme_combo.setFixedHeight(32)
        self.theme_combo.addItem("Dark Mode (AV Booth / Stage)", "dark")
        self.theme_combo.addItem("Light Mode", "light")
        t_idx = self.theme_combo.findData(config.theme)
        self.theme_combo.setCurrentIndex(max(0, t_idx))
        grid.addWidget(_row_lbl("Appearance:"), 1, 0)
        grid.addWidget(self.theme_combo, 1, 1)

        dir_wrap = QWidget()
        dir_wrap.setFixedHeight(32)
        dir_wrap.setStyleSheet("background: transparent;")
        dir_row = QHBoxLayout(dir_wrap)
        dir_row.setContentsMargins(0, 0, 0, 0)
        dir_row.setSpacing(8)
        self.save_dir_edit = QLineEdit(config.transcript_save_dir)
        self.save_dir_edit.setFixedHeight(32)
        browse_dir_btn = QPushButton("Choose…")
        browse_dir_btn.setFixedHeight(32)
        browse_dir_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        browse_dir_btn.clicked.connect(self._on_browse_dir)
        dir_row.addWidget(self.save_dir_edit, 1)
        dir_row.addWidget(browse_dir_btn)
        grid.addWidget(_row_lbl("Transcript folder:"), 2, 0)
        grid.addWidget(dir_wrap, 2, 1)

        self.updates_cb = AppleToggleSwitch(
            "Check GitHub Releases on startup", config.theme, accent="blue"
        )
        self.updates_cb.setFixedHeight(24)
        self.updates_cb.setChecked(config.check_updates_on_startup)
        grid.addWidget(_row_lbl("Updates:"), 3, 0)
        grid.addWidget(self.updates_cb, 3, 1)

        pref_lay.addLayout(grid)
        root.addWidget(pref_group)

        # --- Support, Diagnostics & Primary Actions ---
        diag_row = QHBoxLayout()
        diag_row.setSpacing(8)
        diag_btn = QPushButton("Export Diagnostics…")
        diag_btn.setObjectName("GhostButton")
        diag_btn.setToolTip("Export sanitized OS/Qt/audio info and logs (no API keys or transcripts)")
        diag_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        diag_btn.clicked.connect(self._on_export_diagnostics)

        wizard_btn = QPushButton("Setup Wizard…")
        wizard_btn.setObjectName("GhostButton")
        wizard_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        wizard_btn.clicked.connect(self._on_run_wizard)

        ver_lbl = QLabel(f"LiveBridge v{__version__}")
        ver_lbl.setObjectName("MutedLabel")

        diag_row.addWidget(diag_btn)
        diag_row.addWidget(wizard_btn)
        diag_row.addStretch(1)
        diag_row.addWidget(ver_lbl)
        root.addLayout(diag_row)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)
        save_btn = QPushButton("Save Settings")
        save_btn.setObjectName("PrimaryButton")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self.accept)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)
        self.adjustSize()

    @staticmethod
    def _make_group(title: str) -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("SettingsGroup")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 13, 16, 14)
        lay.setSpacing(9)
        hdr = QLabel(title)
        hdr.setObjectName("SectionTitle")
        lay.addWidget(hdr)
        return card, lay

    def _on_toggle_key_visibility(self, checked: bool) -> None:
        self.api_key_edit.setEchoMode(
            QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password
        )
        self.toggle_key_btn.setText("Hide" if checked else "Show")

    def _on_browse_dir(self) -> None:
        chosen = QFileDialog.getExistingDirectory(
            self, "Select Transcript Folder", self.save_dir_edit.text() or str(Path.home())
        )
        if chosen:
            self.save_dir_edit.setText(chosen)

    def _on_test_key(self) -> None:
        key = self.api_key_edit.text().strip() or self._config.effective_api_key(self._secrets)
        pal = get_palette(self._config.theme)
        self.test_status_label.setVisible(True)
        self.test_status_label.setStyleSheet(f"color: {pal.text_secondary}; font-size: 12px;")
        self.test_status_label.setText("Testing Gemini v1beta connection…")
        self.test_btn.setEnabled(False)

        self._test_thread = _ApiTestThread(key, self)
        self._test_thread.finished_result.connect(self._on_test_done)
        self._test_thread.start()

    def _on_test_done(self, ok: bool, msg: str) -> None:
        self.test_btn.setEnabled(True)
        pal = get_palette(self._config.theme)
        color = pal.live if ok else pal.danger
        self.test_status_label.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")
        self.test_status_label.setText(msg)

    def _on_export_diagnostics(self) -> None:
        stamp = datetime.now().strftime("%Y-%m-%d_%H-%M")
        default_path = str(Path.home() / f"livebridge_diagnostics_{stamp}.zip")
        path_str, _ = QFileDialog.getSaveFileName(
            self, "Export Diagnostics Bundle", default_path, "ZIP Archive (*.zip)"
        )
        if not path_str:
            return
        try:
            dest = export_diagnostics_zip(
                Path(path_str),
                self._config,
                input_devices=self._input_devices,
                output_devices=self._output_devices,
                secret_backend=self._secrets.backend_description(),
            )
            QMessageBox.information(
                self,
                "Diagnostics Exported",
                f"Sanitized diagnostics saved to:\n{dest}\n\n"
                "(No API keys or transcripts were included.)",
            )
        except OSError as exc:
            QMessageBox.warning(self, "Export Failed", f"Could not write diagnostics:\n{exc}")

    def _on_run_wizard(self) -> None:
        self.reject()
        self.run_wizard_requested.emit()

    def apply_to_config(self, config: AppConfig) -> None:
        self._secrets.set_api_key(self.api_key_edit.text().strip())
        config.echo_target_language = self.echo_target_cb.isChecked()
        ui_lang = str(self.ui_lang_combo.currentData() or "en")
        if ui_lang in ("en", "fr", "tr", "es"):
            config.ui_language = ui_lang  # type: ignore[assignment]
        theme_val = self.theme_combo.currentData()
        if theme_val in ("dark", "light"):
            config.theme = theme_val
        save_dir = self.save_dir_edit.text().strip()
        if save_dir:
            config.transcript_save_dir = save_dir
        config.check_updates_on_startup = self.updates_cb.isChecked()


class VoiceBrowserDialog(QDialog):
    """Searchable browser for Gemini 4's 2,000+ prebuilt preset voices."""

    def __init__(
        self,
        api_key: str,
        current_voice: str,
        theme: ThemeMode = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._api_key = api_key
        self._theme = theme
        self._selected_voice: str = current_voice
        self._next_page_token: str | None = None
        self._voices: list[VoiceItem] = []
        self._fetch_thread: _VoicesFetchThread | None = None

        self.setWindowTitle("Browse Gemini Preset Voices")
        self.setModal(True)
        self.setMinimumSize(700, 490)

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 16)
        root.setSpacing(12)

        search_row = QHBoxLayout()
        search_row.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Search voice name, tone, or description (e.g., warm, calm, Kore)…")
        self.search_edit.returnPressed.connect(self._on_search)

        self.gender_combo = QComboBox()
        self.gender_combo.addItems(["All", "Female", "Male", "Neutral"])
        self.gender_combo.setFixedWidth(112)
        self.gender_combo.currentIndexChanged.connect(lambda _: self._on_search())

        self.search_btn = QPushButton("Search")
        self.search_btn.setObjectName("PrimaryButton")
        self.search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_btn.clicked.connect(self._on_search)

        search_row.addWidget(self.search_edit, 1)
        search_row.addWidget(self.gender_combo)
        search_row.addWidget(self.search_btn)
        root.addLayout(search_row)

        self.status_label = QLabel("Loading preset voices from Gemini Voices API…")
        self.status_label.setObjectName("MutedLabel")
        root.addWidget(self.status_label)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Voice", "Gender", "Accent", "Persona", "Description"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        for col in range(4):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.itemDoubleClicked.connect(lambda _: self._on_use_selected())
        root.addWidget(self.table, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.load_more_btn = QPushButton("Load More Voices")
        self.load_more_btn.setVisible(False)
        self.load_more_btn.clicked.connect(self._on_load_more)
        btn_row.addWidget(self.load_more_btn)
        btn_row.addStretch(1)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        self.select_btn = QPushButton("Use Selected Voice")
        self.select_btn.setObjectName("PrimaryButton")
        self.select_btn.clicked.connect(self._on_use_selected)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.select_btn)
        root.addLayout(btn_row)

        self._start_fetch(reset=True)

    @property
    def selected_voice(self) -> str:
        return self._selected_voice

    def _on_search(self) -> None:
        self._start_fetch(reset=True)

    def _on_load_more(self) -> None:
        if self._next_page_token:
            self._start_fetch(reset=False)

    def _start_fetch(self, reset: bool) -> None:
        if not self._api_key.strip():
            self.status_label.setText(
                "No Google AI Studio API key configured. Add your API key in Settings first."
            )
            self.search_btn.setEnabled(False)
            return

        if reset:
            self._voices.clear()
            self.table.setRowCount(0)
            self._next_page_token = None

        self.search_btn.setEnabled(False)
        self.load_more_btn.setEnabled(False)
        self.status_label.setText("Fetching voices…")

        self._fetch_thread = _VoicesFetchThread(
            api_key=self._api_key,
            search=self.search_edit.text(),
            gender=self.gender_combo.currentText(),
            page_token=None if reset else self._next_page_token,
            parent=self,
        )
        self._fetch_thread.fetched.connect(self._on_fetched)
        self._fetch_thread.start()

    def _on_fetched(self, items: list[VoiceItem], next_token: object, error_msg: str) -> None:
        self.search_btn.setEnabled(True)
        self.load_more_btn.setEnabled(True)

        if error_msg:
            self.status_label.setText(f"Could not fetch voices: {error_msg}")
            self.load_more_btn.setVisible(False)
            return

        start_row = self.table.rowCount()
        self._voices.extend(items)
        self.table.setRowCount(len(self._voices))

        for offset, voice in enumerate(items):
            row = start_row + offset
            self.table.setItem(row, 0, QTableWidgetItem(voice.name))
            self.table.setItem(row, 1, QTableWidgetItem(voice.gender.title()))
            self.table.setItem(row, 2, QTableWidgetItem(voice.accent))
            self.table.setItem(row, 3, QTableWidgetItem(voice.persona))
            self.table.setItem(row, 4, QTableWidgetItem(voice.description))
            if voice.name == self._selected_voice:
                self.table.selectRow(row)

        self._next_page_token = str(next_token) if next_token else None
        self.load_more_btn.setVisible(bool(self._next_page_token))
        self.status_label.setText(
            f"Showing {len(self._voices)} preset voice(s)."
            + (" Click 'Load More Voices' for additional results." if self._next_page_token else "")
        )

    def _on_use_selected(self) -> None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            QMessageBox.information(self, "Select a Voice", "Please select a voice from the table first.")
            return
        row_idx = rows[0].row()
        if 0 <= row_idx < len(self._voices):
            self._selected_voice = self._voices[row_idx].name
            self.accept()


class UsageDialog(QDialog):
    """Apple-styled Live API usage dashboard showing Free Tier quota / Paid Tier budget, forecast, and history."""

    def __init__(
        self,
        config: AppConfig,
        tracker: UsageTracker,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self._tracker = tracker

        self.setWindowTitle(t("usage_title", config.ui_language))
        self.setModal(False)
        self.setMinimumSize(740, 590)

        pal = get_palette(config.theme)

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 16)
        root.setSpacing(14)

        plan_card = QFrame()
        plan_card.setObjectName("ControlCard")
        pl = QVBoxLayout(plan_card)
        pl.setContentsMargins(16, 14, 16, 14)
        pl.setSpacing(12)

        hdr = QHBoxLayout()
        hdr_title = QLabel("PLAN & QUOTA TRACKER")
        hdr_title.setObjectName("SectionTitle")
        self.tier_badge = QLabel("")
        self.tier_badge.setObjectName("BadgePill")
        self.tier_badge.setVisible(False)
        hdr.addWidget(hdr_title)
        hdr.addStretch(1)
        hdr.addWidget(self.tier_badge)
        pl.addLayout(hdr)

        mode_row = QHBoxLayout()
        mode_row.setSpacing(12)
        self.plan_segment = AppleSegmentedControl(
            [("free", "Free Tier (Daily)"), ("paid", "Paid Tier (Budget)")],
            initial=config.usage_plan_mode,
        )
        self.plan_segment.setFixedWidth(340)

        self.limit_label = QLabel("Daily limit:")
        self.limit_label.setObjectName("MutedLabel")

        self.free_limit_spin = QSpinBox()
        self.free_limit_spin.setRange(10_000, 100_000_000)
        self.free_limit_spin.setSingleStep(100_000)
        self.free_limit_spin.setGroupSeparatorShown(True)
        self.free_limit_spin.setSuffix(" tok/day")
        self.free_limit_spin.setValue(config.free_daily_token_limit)
        self.free_limit_spin.setFixedWidth(185)
        self.free_limit_spin.setFixedHeight(32)

        self.paid_budget_spin = QDoubleSpinBox()
        self.paid_budget_spin.setRange(0.50, 10000.0)
        self.paid_budget_spin.setSingleStep(1.0)
        self.paid_budget_spin.setDecimals(2)
        self.paid_budget_spin.setPrefix("$")
        self.paid_budget_spin.setValue(config.paid_credit_budget_usd)
        self.paid_budget_spin.setFixedWidth(120)
        self.paid_budget_spin.setFixedHeight(32)

        mode_row.addWidget(self.plan_segment)
        mode_row.addStretch(1)
        mode_row.addWidget(self.limit_label)
        mode_row.addWidget(self.free_limit_spin)
        mode_row.addWidget(self.paid_budget_spin)
        pl.addLayout(mode_row)

        self.quota_bar = QProgressBar()
        self.quota_bar.setRange(0, 1000)
        self.quota_bar.setTextVisible(False)
        self.quota_bar.setFixedHeight(8)
        pl.addWidget(self.quota_bar)

        status_row = QHBoxLayout()
        self.quota_headline = QLabel("")
        self.quota_headline.setStyleSheet("font-size: 15px; font-weight: 600; letter-spacing: -0.2px;")
        self.forecast_verdict = QLabel("")
        status_row.addWidget(self.quota_headline, 1)
        status_row.addWidget(self.forecast_verdict)
        pl.addLayout(status_row)

        self.quota_subline = QLabel("")
        self.quota_subline.setObjectName("MutedLabel")
        self.quota_subline.setWordWrap(True)
        pl.addWidget(self.quota_subline)
        root.addWidget(plan_card)

        grid = QGridLayout()
        grid.setSpacing(10)
        self._session_val, self._session_sub = self._make_metric_card(grid, 0, 0, "CURRENT SESSION")
        self._forecast_val, self._forecast_sub = self._make_metric_card(grid, 0, 1, "60-MIN EVENT FORECAST")
        self._today_val, self._today_sub = self._make_metric_card(grid, 1, 0, "TODAY'S TOTAL")
        self._month_val, self._month_sub = self._make_metric_card(grid, 1, 1, "THIS MONTH")
        root.addLayout(grid)

        hist_title = QLabel("RECENT SESSIONS")
        hist_title.setObjectName("SectionTitle")
        root.addWidget(hist_title)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(
            ["Started", "Pair", "Duration", "Input Tokens", "Output Tokens", "Est. Paid Cost"]
        )
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for col in range(1, 6):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        root.addWidget(self.table, 1)

        note = QLabel(
            "Token counts come from Gemini Live API usage_metadata (with a 25 tok/s audio fallback "
            "between updates). Set your daily limit above to match your AI Studio Rate Limits page."
        )
        note.setObjectName("MutedLabel")
        note.setWordWrap(True)
        root.addWidget(note)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        ai_usage_btn = QPushButton("AI Studio Usage")
        ai_usage_btn.setIcon(sf_icon("external", pal.text_secondary, size=13))
        ai_usage_btn.setIconSize(QSize(13, 13))
        ai_usage_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ai_usage_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://aistudio.google.com/usage"))
        )
        ai_limits_btn = QPushButton("Rate Limits")
        ai_limits_btn.setIcon(sf_icon("external", pal.text_secondary, size=13))
        ai_limits_btn.setIconSize(QSize(13, 13))
        ai_limits_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        ai_limits_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl("https://aistudio.google.com/rate-limit"))
        )
        reset_btn = QPushButton("Reset Counters")
        reset_btn.setObjectName("GhostButton")
        reset_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        reset_btn.clicked.connect(self._on_reset)

        close_btn = QPushButton("Done")
        close_btn.setObjectName("PrimaryButton")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)

        btn_row.addWidget(ai_usage_btn)
        btn_row.addWidget(ai_limits_btn)
        btn_row.addWidget(reset_btn)
        btn_row.addStretch(1)
        btn_row.addWidget(close_btn)
        root.addLayout(btn_row)

        self.plan_segment.value_changed.connect(self._on_plan_changed)
        self.free_limit_spin.valueChanged.connect(self._on_limit_changed)
        self.paid_budget_spin.valueChanged.connect(self._on_budget_changed)

        self._sync_plan_inputs()
        self.refresh()

        self._refresh_timer = QTimer(self)
        self._refresh_timer.setInterval(1000)
        self._refresh_timer.timeout.connect(self.refresh)
        self._refresh_timer.start()

    def _make_metric_card(self, grid: QGridLayout, row: int, col: int, title: str) -> tuple[QLabel, QLabel]:
        card = QFrame()
        card.setObjectName("ControlCard")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(15, 12, 15, 12)
        lay.setSpacing(4)
        lbl_t = QLabel(title)
        lbl_t.setObjectName("SectionTitle")
        lbl_v = QLabel("—")
        lbl_v.setStyleSheet("font-size: 19px; font-weight: 600; letter-spacing: -0.3px;")
        lbl_s = QLabel("")
        lbl_s.setObjectName("MutedLabel")
        lbl_s.setWordWrap(True)
        lay.addWidget(lbl_t)
        lay.addWidget(lbl_v)
        lay.addWidget(lbl_s)
        grid.addWidget(card, row, col)
        return lbl_v, lbl_s

    def _sync_plan_inputs(self) -> None:
        is_free = self.plan_segment.value() == "free"
        self.limit_label.setText("Daily limit:" if is_free else "Budget:")
        self.free_limit_spin.setVisible(is_free)
        self.paid_budget_spin.setVisible(not is_free)

    def _on_plan_changed(self, value: str) -> None:
        self._config.usage_plan_mode = "free" if value == "free" else "paid"
        self._config.save()
        self._sync_plan_inputs()
        self.refresh()

    def _on_limit_changed(self, value: int) -> None:
        self._config.free_daily_token_limit = value
        self._config.save()
        self.refresh()

    def _on_budget_changed(self, value: float) -> None:
        self._config.paid_credit_budget_usd = value
        self._config.save()
        self.refresh()

    def _on_reset(self) -> None:
        msg = QMessageBox(self)
        msg.setWindowTitle("Reset Usage Counters")
        msg.setText("Which local usage counters would you like to reset?")
        btn_today = msg.addButton("Reset Today Only", QMessageBox.ButtonRole.AcceptRole)
        btn_all = msg.addButton("Reset All History", QMessageBox.ButtonRole.DestructiveRole)
        msg.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        msg.exec()
        clicked = msg.clickedButton()
        if clicked == btn_today:
            self._tracker.reset_today()
            self.refresh()
        elif clicked == btn_all:
            self._tracker.reset_all()
            self.refresh()

    def refresh(self) -> None:
        snap = self._tracker.snapshot()
        pal = get_palette(self._config.theme)
        is_free = self._config.usage_plan_mode == "free"

        if snap.service_tier:
            self.tier_badge.setText(f"Tier · {snap.service_tier.title()}")
            self.tier_badge.setVisible(True)
        else:
            self.tier_badge.setVisible(False)

        if is_free:
            limit = max(1, self._config.free_daily_token_limit)
            used = snap.today_tokens
            ratio = used / limit
            remaining = max(0, limit - used)
            est_mins_left = remaining / max(1.0, snap.tokens_per_minute)
            fits_60m = remaining >= snap.projected_60m_tokens
            self.quota_headline.setText(
                f"{format_tokens(used)} / {format_tokens(limit)} tokens today ({ratio * 100:.1f}%)"
            )
            self.quota_subline.setText(
                f"{format_tokens(remaining)} remaining  ·  "
                f"~{format_duration(est_mins_left * 60.0)} live translation left  ·  "
                f"60s TPM: {format_tokens(snap.rolling_tpm)}/min"
            )
        else:
            budget = max(0.01, self._config.paid_credit_budget_usd)
            spent = snap.month_cost_usd
            ratio = spent / budget
            remaining_usd = max(0.0, budget - spent)
            est_hrs_left = remaining_usd / max(0.01, snap.projected_60m_cost_usd)
            fits_60m = remaining_usd >= snap.projected_60m_cost_usd
            self.quota_headline.setText(
                f"${spent:.2f} / ${budget:.2f} this month ({ratio * 100:.1f}%) — ${remaining_usd:.2f} left"
            )
            self.quota_subline.setText(
                f"~{format_duration(est_hrs_left * 3600.0)} continuous speech remaining  ·  "
                f"60s TPM: {format_tokens(snap.rolling_tpm)}/min"
            )

        pct_val = min(1000, int(round(ratio * 1000)))
        self.quota_bar.setValue(pct_val)
        bar_color = pal.danger if ratio >= 0.85 else (pal.paused if ratio >= 0.60 else pal.live)
        self.quota_bar.setStyleSheet(
            f"QProgressBar {{ background-color: {pal.bg_well}; border: none; "
            f"border-radius: 4px; height: 8px; }} "
            f"QProgressBar::chunk {{ background-color: {bar_color}; border-radius: 4px; }}"
        )

        if fits_60m:
            self.forecast_verdict.setText("60m event fits")
            self.forecast_verdict.setStyleSheet(
                f"background-color: {pal.live_bg}; color: {pal.live}; border: 1px solid {pal.live_border}; "
                f"border-radius: 11px; padding: 3px 10px; font-size: 11px; font-weight: 600;"
            )
        else:
            self.forecast_verdict.setText("May exceed limit")
            self.forecast_verdict.setStyleSheet(
                f"background-color: {pal.danger_bg}; color: {pal.danger}; border: 1px solid {pal.danger_border}; "
                f"border-radius: 11px; padding: 3px 10px; font-size: 11px; font-weight: 600;"
            )

        src_tag = "Live API" if snap.session_used_server_metrics else "Audio est."
        self._session_val.setText(f"{format_tokens(snap.session_total_tokens)} tokens")
        self._session_sub.setText(
            f"In {format_tokens(snap.session_input_tokens)} · Out {format_tokens(snap.session_output_tokens)} · "
            f"{format_duration(snap.session_seconds)} · Est. ${snap.session_cost_usd:.3f} ({src_tag})"
        )
        self._forecast_val.setText(f"~{format_tokens(snap.projected_60m_tokens)} tok/hr")
        self._forecast_sub.setText(
            f"Rate ~{format_tokens(int(snap.tokens_per_minute))}/min  ·  "
            f"Paid equiv. ~${snap.projected_60m_cost_usd:.2f}/hr"
        )
        self._today_val.setText(f"{format_tokens(snap.today_tokens)} tokens")
        self._today_sub.setText(
            f"{snap.today_sessions} session(s) · {format_duration(snap.today_seconds)} · "
            f"Paid equiv. ${snap.today_cost_usd:.2f}"
        )
        self._month_val.setText(f"{format_tokens(snap.month_tokens)} tokens")
        self._month_sub.setText(
            f"{format_duration(snap.month_seconds)} active · "
            f"Paid equiv. ${snap.month_cost_usd:.2f} (All-time ${snap.all_time_cost_usd:.2f})"
        )

        self.table.setRowCount(len(snap.recent_sessions))
        for row, rec in enumerate(snap.recent_sessions):
            self.table.setItem(row, 0, QTableWidgetItem(rec.started_at))
            self.table.setItem(row, 1, QTableWidgetItem(rec.direction))
            self.table.setItem(row, 2, QTableWidgetItem(format_duration(rec.active_seconds)))
            self.table.setItem(row, 3, QTableWidgetItem(f"{rec.input_tokens:,}"))
            self.table.setItem(row, 4, QTableWidgetItem(f"{rec.output_tokens:,}"))
            self.table.setItem(row, 5, QTableWidgetItem(f"${rec.estimated_cost_usd:.3f}"))

    def closeEvent(self, event) -> None:  # noqa: N802
        self._refresh_timer.stop()
        super().closeEvent(event)

    def done(self, result: int) -> None:
        self._refresh_timer.stop()
        super().done(result)
