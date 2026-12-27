"""Apple-styled First-Run 3-Step Setup Wizard for LiveBridge (API Key -> Audio Check -> Profile & Languages)."""

from __future__ import annotations

from PySide6.QtCore import QObject, QSize, Qt, QThread, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
    QWizard,
    QWizardPage,
)

from ..audio_engine import AudioEngine
from ..config import AppConfig
from ..i18n import UI_LANGUAGE_OPTIONS, t
from ..live_client import test_api_connection
from ..profiles import ProfileStore
from ..secrets import SecretStore
from .icons import sf_icon
from .profile_dialog import populate_language_combo
from .theme import get_palette
from .widgets import VUMeterBar


class _WizardKeyTestThread(QThread):
    done = Signal(bool, str)

    def __init__(self, api_key: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._api_key = api_key

    def run(self) -> None:
        ok, msg = test_api_connection(self._api_key)
        self.done.emit(ok, msg)


class SetupWizard(QWizard):
    """Guides new users through API key setup, audio verification, and initial language/profile."""

    def __init__(
        self,
        config: AppConfig,
        secrets: SecretStore,
        profiles: ProfileStore,
        audio: AudioEngine,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._config = config
        self._secrets = secrets
        self._profiles = profiles
        self._audio = audio
        self._test_thread: _WizardKeyTestThread | None = None

        self.setWindowTitle(t("wizard_title", config.ui_language))
        self.setWizardStyle(QWizard.WizardStyle.ModernStyle)
        self.setMinimumSize(640, 470)

        self._page_key = self._build_api_key_page()
        self._page_audio = self._build_audio_page()
        self._page_profile = self._build_profile_page()

        self.addPage(self._page_key)
        self.addPage(self._page_audio)
        self.addPage(self._page_profile)

        self._audio.input_level_changed.connect(self._wiz_in_vu.set_level)
        self._audio.output_level_changed.connect(self._wiz_out_vu.set_level)

    @staticmethod
    def _wrap_card() -> tuple[QFrame, QVBoxLayout]:
        card = QFrame()
        card.setObjectName("SettingsGroup")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 15, 16, 15)
        lay.setSpacing(11)
        return card, lay

    def _build_api_key_page(self) -> QWizardPage:
        page = QWizardPage(self)
        page.setTitle("Connect Google AI Studio")
        page.setSubTitle(
            "LiveBridge connects directly from your device to Gemini 4 Live Translate. "
            "No third-party servers — your audio stays between you and Google."
        )
        outer = QVBoxLayout(page)
        outer.setContentsMargins(4, 12, 4, 8)
        outer.setSpacing(12)

        card, lay = self._wrap_card()

        backend_lbl = QLabel(f"Credential storage: {self._secrets.backend_description()}")
        backend_lbl.setObjectName("MutedLabel")
        lay.addWidget(backend_lbl)

        key_row = QHBoxLayout()
        key_row.setSpacing(8)
        self._key_edit = QLineEdit(self._secrets.get_api_key())
        self._key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self._key_edit.setPlaceholderText(
            "Using GEMINI_API_KEY from environment"
            if self._config.api_key_from_env(self._secrets)
            else "Paste your Google AI Studio API key (aistudio.google.com/api-keys)…"
        )
        show_btn = QPushButton("Show")
        show_btn.setCheckable(True)
        show_btn.setFixedWidth(64)
        show_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        show_btn.toggled.connect(
            lambda c: (
                self._key_edit.setEchoMode(QLineEdit.EchoMode.Normal if c else QLineEdit.EchoMode.Password),
                show_btn.setText("Hide" if c else "Show"),
            )
        )
        self._test_btn = QPushButton("Test Key")
        self._test_btn.setFixedWidth(90)
        self._test_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._test_btn.clicked.connect(self._on_test_key)

        key_row.addWidget(self._key_edit, 1)
        key_row.addWidget(show_btn)
        key_row.addWidget(self._test_btn)
        lay.addLayout(key_row)

        self._test_status = QLabel("")
        self._test_status.setWordWrap(True)
        lay.addWidget(self._test_status)

        outer.addWidget(card)

        note = QLabel("You can also skip this step and enter your API key later in Settings.")
        note.setObjectName("MutedLabel")
        outer.addWidget(note)
        outer.addStretch(1)
        return page

    def _build_audio_page(self) -> QWizardPage:
        page = QWizardPage(self)
        page.setTitle("Audio Input & Output Check")
        page.setSubTitle(
            "Choose your microphone or soundboard feed and your headphones, speaker, "
            "or wireless tour guide transmitter."
        )
        outer = QVBoxLayout(page)
        outer.setContentsMargins(4, 12, 4, 8)
        outer.setSpacing(12)

        card, lay = self._wrap_card()
        form = QFormLayout()
        form.setSpacing(11)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self._in_combo = QComboBox()
        for dev in self._audio.list_input_devices():
            self._in_combo.addItem(dev.label, dev.device_id)
        in_idx = self._in_combo.findData(self._config.input_device_id)
        self._in_combo.setCurrentIndex(in_idx if in_idx >= 0 else 0)
        self._in_combo.currentIndexChanged.connect(
            lambda _: self._audio.set_input_device(str(self._in_combo.currentData() or ""))
        )
        form.addRow("Audio Input:", self._in_combo)

        self._wiz_in_vu = VUMeterBar(self._config.theme)
        form.addRow("Mic Level:", self._wiz_in_vu)

        self._out_combo = QComboBox()
        for dev in self._audio.list_output_devices():
            self._out_combo.addItem(dev.label, dev.device_id)
        out_idx = self._out_combo.findData(self._config.output_device_id)
        self._out_combo.setCurrentIndex(out_idx if out_idx >= 0 else 0)
        self._out_combo.currentIndexChanged.connect(
            lambda _: self._audio.set_output_device(str(self._out_combo.currentData() or ""))
        )
        form.addRow("Audio Output:", self._out_combo)

        self._wiz_out_vu = VUMeterBar(self._config.theme)
        form.addRow("Output Level:", self._wiz_out_vu)
        lay.addLayout(form)

        pal = get_palette(self._config.theme)
        sound_btn = QPushButton("Play Sound Check Chime")
        sound_btn.setIcon(sf_icon("sound", pal.text_primary, size=14))
        sound_btn.setIconSize(QSize(14, 14))
        sound_btn.setFixedWidth(210)
        sound_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        sound_btn.clicked.connect(self._audio.play_test_tone)
        lay.addWidget(sound_btn)

        outer.addWidget(card)
        outer.addStretch(1)
        return page

    def _build_profile_page(self) -> QWizardPage:
        page = QWizardPage(self)
        page.setTitle("Languages, Event Profile & Interface")
        page.setSubTitle(
            "Pick your starter event profile and the two languages you translate between most often."
        )
        outer = QVBoxLayout(page)
        outer.setContentsMargins(4, 12, 4, 8)
        outer.setSpacing(12)

        card, lay = self._wrap_card()
        form = QFormLayout()
        form.setSpacing(11)
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        self._ui_lang_combo = QComboBox()
        for code, label in UI_LANGUAGE_OPTIONS:
            self._ui_lang_combo.addItem(label, code)
        u_idx = self._ui_lang_combo.findData(self._config.ui_language)
        self._ui_lang_combo.setCurrentIndex(max(0, u_idx))
        form.addRow("App UI Language:", self._ui_lang_combo)

        self._profile_combo = QComboBox()
        for prof in self._profiles.list_profiles():
            self._profile_combo.addItem(prof.name, prof.profile_id)
        p_idx = self._profile_combo.findData(self._config.active_profile_id)
        self._profile_combo.setCurrentIndex(p_idx if p_idx >= 0 else 0)
        self._profile_combo.currentIndexChanged.connect(self._on_profile_changed)
        form.addRow("Event Profile:", self._profile_combo)

        self._lang_a_combo = QComboBox()
        self._lang_b_combo = QComboBox()
        populate_language_combo(self._lang_a_combo, self._config.lang_a)
        populate_language_combo(self._lang_b_combo, self._config.lang_b)
        form.addRow("Language A:", self._lang_a_combo)
        form.addRow("Language B:", self._lang_b_combo)

        lay.addLayout(form)
        outer.addWidget(card)
        outer.addStretch(1)
        return page

    def _on_profile_changed(self) -> None:
        pid = str(self._profile_combo.currentData() or "general")
        prof = self._profiles.get_profile(pid)
        ia = self._lang_a_combo.findData(prof.lang_a)
        ib = self._lang_b_combo.findData(prof.lang_b)
        if ia >= 0:
            self._lang_a_combo.setCurrentIndex(ia)
        if ib >= 0:
            self._lang_b_combo.setCurrentIndex(ib)

    def _on_test_key(self) -> None:
        key = self._key_edit.text().strip() or self._config.effective_api_key(self._secrets)
        pal = get_palette(self._config.theme)
        self._test_status.setStyleSheet(f"color: {pal.text_secondary}; font-size: 12px;")
        self._test_status.setText("Testing Gemini v1beta connection…")
        self._test_btn.setEnabled(False)
        self._test_thread = _WizardKeyTestThread(key, self)
        self._test_thread.done.connect(self._on_test_done)
        self._test_thread.start()

    def _on_test_done(self, ok: bool, msg: str) -> None:
        self._test_btn.setEnabled(True)
        pal = get_palette(self._config.theme)
        color = pal.live if ok else pal.danger
        self._test_status.setStyleSheet(f"color: {color}; font-size: 12px; font-weight: 600;")
        self._test_status.setText(msg)

    def apply_results(self) -> None:
        key = self._key_edit.text().strip()
        if key:
            self._secrets.set_api_key(key)

        self._config.input_device_id = str(self._in_combo.currentData() or "")
        self._config.output_device_id = str(self._out_combo.currentData() or "")

        ui_lang = str(self._ui_lang_combo.currentData() or "en")
        if ui_lang in ("en", "fr", "tr", "es"):
            self._config.ui_language = ui_lang  # type: ignore[assignment]

        self._config.active_profile_id = str(self._profile_combo.currentData() or "general")
        la = str(self._lang_a_combo.currentData() or self._config.lang_a)
        lb = str(self._lang_b_combo.currentData() or self._config.lang_b)
        if la != lb:
            self._config.lang_a = la
            self._config.lang_b = lb
            self._config.add_favorite_pair(la, lb)

        self._config.first_run_completed = True
        self._config.save()

    def closeEvent(self, event) -> None:  # noqa: N802
        try:
            self._audio.input_level_changed.disconnect(self._wiz_in_vu.set_level)
            self._audio.output_level_changed.disconnect(self._wiz_out_vu.set_level)
        except (RuntimeError, TypeError):
            pass
        super().closeEvent(event)
