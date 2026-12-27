"""Main two-pane LiveBridge booth window with macOS Sequoia aesthetic, 70+ bilingual quick-flip, profiles, captions, and i18n."""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QCloseEvent, QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME, __version__
from ..audio_engine import AudioEngine
from ..config import CURATED_VOICES, ActiveDirection, AppConfig
from ..diagnostics import check_github_latest_release
from ..i18n import t
from ..languages import get_language
from ..live_client import LiveTranslateWorker, make_session_params
from ..profiles import EventProfile, ProfileStore
from ..secrets import SecretStore
from ..transcript import TranscriptSession
from ..usage import UsageTracker, format_tokens
from .captions_window import CaptionsWindow
from .dialogs import SettingsDialog, UsageDialog, VoiceBrowserDialog
from .icons import load_app_icon_pixmap, sf_icon
from .profile_dialog import ProfileManagerDialog, populate_language_combo
from .theme import build_stylesheet, get_palette
from .widgets import (
    AppleSegmentedControl,
    AppleSlider,
    AppleToggleSwitch,
    BilingualSwitch,
    StatusPill,
    TranscriptFeed,
    VUMeterBar,
)
from .wizard import SetupWizard

log = logging.getLogger(__name__)


def _strip_glyph_prefix(label: str) -> str:
    """Remove legacy Unicode button prefixes so crisp vector SF icons sit cleanly beside text."""
    return label.lstrip("▶■❚↻♪↓●◌▲ ").strip()


class _UpdateCheckThread(QThread):
    update_found = Signal(str, str)  # (latest_version, release_url)

    def __init__(self, repo: str, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._repo = repo

    def run(self) -> None:
        is_newer, latest, url = check_github_latest_release(self._repo, __version__)
        if is_newer and url:
            self.update_found.emit(latest, url)


class MainWindow(QMainWindow):
    """Scroll-free two-pane LiveBridge AV booth window styled after macOS Sequoia Pro apps."""

    def __init__(
        self,
        config: AppConfig | None = None,
        secrets: SecretStore | None = None,
        profiles: ProfileStore | None = None,
        usage: UsageTracker | None = None,
    ) -> None:
        super().__init__()
        self.secrets: SecretStore = secrets if secrets is not None else SecretStore()
        self.profiles: ProfileStore = profiles if profiles is not None else ProfileStore()
        self.config: AppConfig = (
            config
            if config is not None
            else AppConfig.load(secrets=self.secrets, profiles=self.profiles)
        )
        self.usage: UsageTracker = usage if usage is not None else UsageTracker()
        self.transcript = TranscriptSession()

        self._usage_dialog: UsageDialog | None = None
        self._captions_window: CaptionsWindow | None = None
        self._update_thread: _UpdateCheckThread | None = None
        self._update_url: str = ""

        self._session_state: str = "ready"
        self._elapsed_seconds: int = 0

        self.audio = AudioEngine(self)
        self.worker = LiveTranslateWorker(self)

        self.setWindowTitle(APP_NAME)
        self.resize(1140, 720)
        self.setMinimumSize(940, 660)
        self._load_app_icon()

        self._build_ui()
        self._apply_theme()
        self._populate_audio_devices()
        self._populate_preset_voices()
        self._populate_profiles_combo()
        self._load_config_into_controls()
        self._retranslate_ui()
        self._sync_transcript_metadata()
        self._connect_signals()

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(1000)
        self._elapsed_timer.timeout.connect(self._on_elapsed_tick)

        self._auto_save_timer = QTimer(self)
        self._auto_save_timer.setSingleShot(True)
        self._auto_save_timer.setInterval(3000)
        self._auto_save_timer.timeout.connect(self._flush_auto_save)

        self.audio.set_input_device(self.config.input_device_id)
        self.audio.set_output_device(self.config.output_device_id)
        self.audio.set_input_gain(self.config.input_gain)
        self.audio.set_output_volume(self.config.output_volume)
        self.audio.set_noise_suppression(self.config.noise_suppression)
        self.audio.start_input_monitor()

    def _load_app_icon(self) -> None:
        icon_path = Path(__file__).resolve().parents[2] / "assets" / "icon.svg"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

    def active_profile(self) -> EventProfile:
        return self.profiles.get_profile(self.config.active_profile_id)

    def start_background_update_check(self) -> None:
        if not self.config.check_updates_on_startup:
            return
        self._update_thread = _UpdateCheckThread(self.config.github_repo, self)
        self._update_thread.update_found.connect(self._on_update_found)
        self._update_thread.start()

    def run_first_run_wizard(self) -> None:
        wiz = SetupWizard(self.config, self.secrets, self.profiles, self.audio, self)
        if wiz.exec() == SetupWizard.DialogCode.Accepted:
            wiz.apply_results()
            self._populate_audio_devices()
            self._populate_profiles_combo()
            self._load_config_into_controls()
            self._retranslate_ui()
            self._sync_transcript_metadata()
            self.audio.set_input_device(self.config.input_device_id)
            self.audio.set_output_device(self.config.output_device_id)
            self._hide_error_banner()
        else:
            self.config.first_run_completed = True
            self.config.save()

    # ------------------------------------------------------------------
    # UI Construction (macOS Unified Toolbar + Inspector Sidebar + Canvas)
    # ------------------------------------------------------------------
    def _build_ui(self) -> None:
        central = QWidget(self)
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- Unified macOS Top Toolbar ---
        header = QFrame()
        header.setObjectName("HeaderBar")
        header.setFixedHeight(52)
        h_layout = QHBoxLayout(header)
        h_layout.setContentsMargins(16, 0, 14, 0)
        h_layout.setSpacing(8)

        icon_lbl = QLabel()
        icon_px = load_app_icon_pixmap(24)
        if icon_px is not None:
            icon_lbl.setPixmap(icon_px)
        icon_lbl.setFixedSize(24, 24)

        title = QLabel(APP_NAME)
        title.setObjectName("AppTitle")
        self.subtitle_label = QLabel()
        self.subtitle_label.setObjectName("MutedLabel")

        self.status_pill = StatusPill(self.config.theme, self.config.ui_language)
        self.timer_label = QLabel("00:00:00")
        self.timer_label.setObjectName("TimerLabel")
        self.timer_label.setFixedHeight(26)
        self.timer_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._hdr_sep = QFrame()
        self._hdr_sep.setFixedSize(1, 18)

        self.captions_btn = QPushButton()
        self.captions_btn.setObjectName("ToolbarButton")
        self.captions_btn.setFixedHeight(30)
        self.captions_btn.setIconSize(QSize(15, 15))
        self.captions_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.usage_btn = QPushButton()
        self.usage_btn.setObjectName("ToolbarButton")
        self.usage_btn.setFixedHeight(30)
        self.usage_btn.setIconSize(QSize(15, 15))
        self.usage_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.settings_btn = QPushButton()
        self.settings_btn.setObjectName("ToolbarButton")
        self.settings_btn.setFixedHeight(30)
        self.settings_btn.setIconSize(QSize(15, 15))
        self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        h_layout.addWidget(icon_lbl)
        h_layout.addWidget(title)
        h_layout.addSpacing(4)
        h_layout.addWidget(self.subtitle_label)
        h_layout.addStretch(1)
        h_layout.addWidget(self.status_pill)
        h_layout.addWidget(self.timer_label)
        h_layout.addSpacing(2)
        h_layout.addWidget(self._hdr_sep)
        h_layout.addSpacing(2)
        h_layout.addWidget(self.captions_btn)
        h_layout.addWidget(self.usage_btn)
        h_layout.addWidget(self.settings_btn)
        root.addWidget(header)

        # --- Main Two-Pane Split View (Inspector Sidebar + Calm Reading Canvas) ---
        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(0)
        root.addLayout(body, 1)

        # LEFT PANE: macOS Inspector Sidebar
        left_pane = QFrame()
        left_pane.setObjectName("InspectorPane")
        left_pane.setFixedWidth(388)
        left = QVBoxLayout(left_pane)
        left.setContentsMargins(14, 14, 14, 14)
        left.setSpacing(10)
        body.addWidget(left_pane, 0)

        # 1. Live Interpretation & Bilingual Pair Card
        session_card = QFrame()
        session_card.setObjectName("ControlCard")
        sc_layout = QVBoxLayout(session_card)
        sc_layout.setContentsMargins(14, 11, 14, 13)
        sc_layout.setSpacing(9)

        self.sec_live_lbl = QLabel()
        self.sec_live_lbl.setObjectName("SectionTitle")
        sc_layout.addWidget(self.sec_live_lbl)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.start_stop_btn = QPushButton()
        self.start_stop_btn.setObjectName("StartButton")
        self.start_stop_btn.setIconSize(QSize(14, 14))
        self.start_stop_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.pause_btn = QPushButton()
        self.pause_btn.setObjectName("PauseButton")
        self.pause_btn.setProperty("paused", "false")
        self.pause_btn.setIconSize(QSize(13, 13))
        self.pause_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pause_btn.setEnabled(False)
        self.pause_btn.setFixedWidth(108)

        btn_row.addWidget(self.start_stop_btn, 1)
        btn_row.addWidget(self.pause_btn)
        sc_layout.addLayout(btn_row)

        # Language A <-> Language B pickers + Swap + Favorite Pairs quick menu
        pair_row = QHBoxLayout()
        pair_row.setSpacing(5)
        self.lang_a_combo = QComboBox()
        self.lang_b_combo = QComboBox()
        populate_language_combo(self.lang_a_combo, self.config.lang_a, compact=True)
        populate_language_combo(self.lang_b_combo, self.config.lang_b, compact=True)

        self.swap_langs_btn = QPushButton()
        self.swap_langs_btn.setObjectName("GhostButton")
        self.swap_langs_btn.setFixedSize(28, 28)
        self.swap_langs_btn.setIconSize(QSize(14, 14))
        self.swap_langs_btn.setToolTip("Swap Language A and Language B")
        self.swap_langs_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.fav_pairs_btn = QPushButton()
        self.fav_pairs_btn.setObjectName("IconButton")
        self.fav_pairs_btn.setFixedSize(30, 30)
        self.fav_pairs_btn.setIconSize(QSize(14, 14))
        self.fav_pairs_btn.setToolTip("Favorite language pairs")
        self.fav_pairs_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        pair_row.addWidget(self.lang_a_combo, 1)
        pair_row.addWidget(self.swap_langs_btn)
        pair_row.addWidget(self.lang_b_combo, 1)
        pair_row.addWidget(self.fav_pairs_btn)
        sc_layout.addLayout(pair_row)

        self.bilingual_switch = BilingualSwitch(
            self.config.lang_a, self.config.lang_b, self.config.active_direction
        )
        sc_layout.addWidget(self.bilingual_switch)
        left.addWidget(session_card)

        # 2. Audio Input & Output Card
        audio_card = QFrame()
        audio_card.setObjectName("ControlCard")
        ac_layout = QVBoxLayout(audio_card)
        ac_layout.setContentsMargins(14, 11, 14, 13)
        ac_layout.setSpacing(7)

        in_hdr = QHBoxLayout()
        in_hdr.setSpacing(6)
        self.sec_in_lbl = QLabel()
        self.sec_in_lbl.setObjectName("SectionTitle")
        self.refresh_dev_btn = QPushButton()
        self.refresh_dev_btn.setObjectName("GhostButton")
        self.refresh_dev_btn.setIconSize(QSize(13, 13))
        self.refresh_dev_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        in_hdr.addWidget(self.sec_in_lbl)
        in_hdr.addStretch(1)
        in_hdr.addWidget(self.refresh_dev_btn)
        ac_layout.addLayout(in_hdr)

        self.input_combo = QComboBox()
        ac_layout.addWidget(self.input_combo)

        in_gain_row = QHBoxLayout()
        in_gain_row.setSpacing(6)
        self.in_gain_label = QLabel()
        self.in_gain_label.setObjectName("MutedLabel")
        self.in_gain_label.setFixedWidth(64)
        self.in_gain_slider = AppleSlider(Qt.Orientation.Horizontal, self.config.theme)
        self.in_gain_slider.setRange(20, 300)
        self.in_gain_slider.setValue(100)
        self.noise_cb = AppleToggleSwitch("", self.config.theme, accent="blue")
        in_gain_row.addWidget(self.in_gain_label)
        in_gain_row.addWidget(self.in_gain_slider, 1)
        in_gain_row.addWidget(self.noise_cb)
        ac_layout.addLayout(in_gain_row)

        self.input_vu = VUMeterBar(self.config.theme)
        ac_layout.addWidget(self.input_vu)

        ac_layout.addSpacing(2)
        sep = QFrame()
        sep.setObjectName("SubtleDivider")
        ac_layout.addWidget(sep)
        ac_layout.addSpacing(2)

        out_hdr = QHBoxLayout()
        out_hdr.setSpacing(6)
        self.sec_out_lbl = QLabel()
        self.sec_out_lbl.setObjectName("SectionTitle")
        self.test_tx_btn = QPushButton()
        self.test_tx_btn.setObjectName("GhostButton")
        self.test_tx_btn.setIconSize(QSize(13, 13))
        self.test_tx_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        out_hdr.addWidget(self.sec_out_lbl)
        out_hdr.addStretch(1)
        out_hdr.addWidget(self.test_tx_btn)
        ac_layout.addLayout(out_hdr)

        self.output_combo = QComboBox()
        ac_layout.addWidget(self.output_combo)

        out_vol_row = QHBoxLayout()
        out_vol_row.setSpacing(6)
        self.out_vol_label = QLabel()
        self.out_vol_label.setObjectName("MutedLabel")
        self.out_vol_label.setFixedWidth(64)
        self.out_vol_slider = AppleSlider(Qt.Orientation.Horizontal, self.config.theme)
        self.out_vol_slider.setRange(0, 150)
        self.out_vol_slider.setValue(100)
        out_vol_row.addWidget(self.out_vol_label)
        out_vol_row.addWidget(self.out_vol_slider, 1)
        ac_layout.addLayout(out_vol_row)

        self.output_vu = VUMeterBar(self.config.theme)
        ac_layout.addWidget(self.output_vu)
        left.addWidget(audio_card)

        # 3. Voice Style Card (Apple Segmented Control)
        voice_card = QFrame()
        voice_card.setObjectName("ControlCard")
        vc_layout = QVBoxLayout(voice_card)
        vc_layout.setContentsMargins(14, 11, 14, 13)
        vc_layout.setSpacing(8)

        self.sec_voice_lbl = QLabel()
        self.sec_voice_lbl.setObjectName("SectionTitle")
        vc_layout.addWidget(self.sec_voice_lbl)

        self.voice_mode_segment = AppleSegmentedControl(
            [("replicate", "Match Speaker"), ("preset", "Preset Voice")],
            initial=self.config.voice_mode,
        )
        vc_layout.addWidget(self.voice_mode_segment)

        preset_row = QHBoxLayout()
        preset_row.setSpacing(6)
        self.preset_voice_combo = QComboBox()
        self.browse_voices_btn = QPushButton()
        self.browse_voices_btn.setObjectName("IconButton")
        self.browse_voices_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_voices_btn.setFixedWidth(84)
        preset_row.addWidget(self.preset_voice_combo, 1)
        preset_row.addWidget(self.browse_voices_btn)
        vc_layout.addLayout(preset_row)
        left.addWidget(voice_card)

        # 4. Event Profile & Glossary Card
        prof_card = QFrame()
        prof_card.setObjectName("ControlCard")
        pc_layout = QVBoxLayout(prof_card)
        pc_layout.setContentsMargins(14, 11, 14, 13)
        pc_layout.setSpacing(7)

        pc_hdr = QHBoxLayout()
        self.sec_profile_lbl = QLabel()
        self.sec_profile_lbl.setObjectName("SectionTitle")
        self.profile_badge = QLabel()
        self.profile_badge.setObjectName("BadgePill")
        self.profile_badge.setVisible(False)
        pc_hdr.addWidget(self.sec_profile_lbl)
        pc_hdr.addStretch(1)
        pc_hdr.addWidget(self.profile_badge)
        pc_layout.addLayout(pc_hdr)

        pc_row = QHBoxLayout()
        pc_row.setSpacing(6)
        self.profile_combo = QComboBox()
        self.edit_profile_btn = QPushButton("Edit…")
        self.edit_profile_btn.setObjectName("IconButton")
        self.edit_profile_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.edit_profile_btn.setFixedWidth(74)
        pc_row.addWidget(self.profile_combo, 1)
        pc_row.addWidget(self.edit_profile_btn)
        pc_layout.addLayout(pc_row)
        left.addWidget(prof_card)

        left.addStretch(1)

        # RIGHT PANE: Calm Editorial Transcript Sheet
        right_card = QFrame()
        right_card.setObjectName("TranscriptContainer")
        right = QVBoxLayout(right_card)
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(0)
        body.addWidget(right_card, 1)

        # Transcript Utility Bar
        tb_frame = QFrame()
        tb_frame.setObjectName("TranscriptToolbar")
        tb_frame.setFixedHeight(44)
        tb = QHBoxLayout(tb_frame)
        tb.setContentsMargins(20, 0, 16, 0)
        tb.setSpacing(10)

        self.sec_transcript_lbl = QLabel()
        self.sec_transcript_lbl.setObjectName("SectionTitle")

        # Joined Apple A− / A+ typography stepper
        stepper_row = QHBoxLayout()
        stepper_row.setContentsMargins(0, 0, 0, 0)
        stepper_row.setSpacing(0)
        self.font_down_btn = QPushButton("A−")
        self.font_down_btn.setObjectName("StepperLeft")
        self.font_down_btn.setFixedSize(34, 26)
        self.font_down_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.font_up_btn = QPushButton("A+")
        self.font_up_btn.setObjectName("StepperRight")
        self.font_up_btn.setFixedSize(34, 26)
        self.font_up_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        stepper_row.addWidget(self.font_down_btn)
        stepper_row.addWidget(self.font_up_btn)

        self.auto_save_cb = AppleToggleSwitch("", self.config.theme, accent="green")

        self.save_as_btn = QPushButton()
        self.save_as_btn.setObjectName("ToolbarButton")
        self.save_as_btn.setFixedHeight(28)
        self.save_as_btn.setIconSize(QSize(14, 14))
        self.save_as_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self.clear_btn = QPushButton()
        self.clear_btn.setObjectName("ToolbarButton")
        self.clear_btn.setFixedHeight(28)
        self.clear_btn.setIconSize(QSize(14, 14))
        self.clear_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        tb.addWidget(self.sec_transcript_lbl)
        tb.addStretch(1)
        tb.addLayout(stepper_row)
        tb.addSpacing(4)
        tb.addWidget(self.auto_save_cb)
        tb.addSpacing(4)
        tb.addWidget(self.save_as_btn)
        tb.addWidget(self.clear_btn)
        right.addWidget(tb_frame)

        # Update & Error Banners
        banners_wrap = QVBoxLayout()
        banners_wrap.setContentsMargins(20, 10, 20, 0)
        banners_wrap.setSpacing(6)

        self.update_banner = QFrame()
        self.update_banner.setObjectName("UpdateBanner")
        self.update_banner.setVisible(False)
        ub_layout = QHBoxLayout(self.update_banner)
        ub_layout.setContentsMargins(14, 8, 10, 8)
        self.update_label = QLabel("")
        self.update_open_btn = QPushButton()
        self.update_open_btn.setObjectName("IconButton")
        self.update_dismiss_btn = QPushButton()
        self.update_dismiss_btn.setObjectName("GhostButton")
        self.update_dismiss_btn.setFixedSize(26, 26)
        self.update_dismiss_btn.setIconSize(QSize(13, 13))
        ub_layout.addWidget(self.update_label, 1)
        ub_layout.addWidget(self.update_open_btn)
        ub_layout.addWidget(self.update_dismiss_btn)
        banners_wrap.addWidget(self.update_banner)

        self.error_banner = QFrame()
        self.error_banner.setObjectName("ErrorBanner")
        self.error_banner.setVisible(False)
        eb_layout = QHBoxLayout(self.error_banner)
        eb_layout.setContentsMargins(14, 9, 10, 9)
        eb_layout.setSpacing(8)
        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)
        self.error_settings_btn = QPushButton()
        self.error_settings_btn.setObjectName("IconButton")
        self.error_settings_btn.setVisible(False)
        self.error_dismiss_btn = QPushButton()
        self.error_dismiss_btn.setObjectName("GhostButton")
        self.error_dismiss_btn.setFixedSize(26, 26)
        self.error_dismiss_btn.setIconSize(QSize(13, 13))
        eb_layout.addWidget(self.error_label, 1)
        eb_layout.addWidget(self.error_settings_btn)
        eb_layout.addWidget(self.error_dismiss_btn)
        banners_wrap.addWidget(self.error_banner)
        right.addLayout(banners_wrap)

        self.transcript_feed = TranscriptFeed(
            font_size=self.config.transcript_font_size,
            theme=self.config.theme,
            ui_lang=self.config.ui_language,
        )
        right.addWidget(self.transcript_feed, 1)

        footer = QFrame()
        footer.setObjectName("TranscriptFooter")
        footer.setFixedHeight(32)
        f_layout = QHBoxLayout(footer)
        f_layout.setContentsMargins(20, 0, 20, 0)
        self.footer_info_label = QLabel("")
        self.footer_info_label.setObjectName("MutedLabel")
        self.footer_save_label = QLabel("")
        self.footer_save_label.setObjectName("MutedLabel")
        f_layout.addWidget(self.footer_info_label, 1)
        f_layout.addWidget(self.footer_save_label)
        right.addWidget(footer)

    # ------------------------------------------------------------------
    # Localization, Theme, Icons & Control Population
    # ------------------------------------------------------------------
    def _refresh_icons(self) -> None:
        pal = get_palette(self.config.theme)
        self._hdr_sep.setStyleSheet(f"background-color: {pal.border_subtle};")

        self.captions_btn.setIcon(sf_icon("captions", pal.text_secondary, size=15))
        self.usage_btn.setIcon(sf_icon("usage", pal.text_secondary, size=15))
        self.settings_btn.setIcon(sf_icon("settings", pal.text_secondary, size=15, bg=pal.bg_panel))

        self.swap_langs_btn.setIcon(sf_icon("swap", pal.text_muted, size=14))
        self.fav_pairs_btn.setIcon(sf_icon("star", pal.text_secondary, size=14))
        self.refresh_dev_btn.setIcon(sf_icon("refresh", pal.text_secondary, size=13))
        self.test_tx_btn.setIcon(sf_icon("sound", pal.text_secondary, size=13))
        self.save_as_btn.setIcon(sf_icon("export", pal.text_secondary, size=14))
        self.clear_btn.setIcon(sf_icon("clear", pal.text_secondary, size=14))
        self.update_dismiss_btn.setIcon(sf_icon("close", pal.text_secondary, size=13))
        self.error_dismiss_btn.setIcon(sf_icon("close", pal.text_secondary, size=13))

        self._refresh_action_button_icons()

    def _refresh_action_button_icons(self) -> None:
        pal = get_palette(self.config.theme)
        is_active = self._is_session_active()
        self.start_stop_btn.setIcon(sf_icon("stop" if is_active else "play", "#FFFFFF", size=13))

        is_paused = self._session_state == "paused"
        pause_color = pal.paused if is_paused else (pal.text_primary if is_active else pal.text_muted)
        self.pause_btn.setIcon(sf_icon("play" if is_paused else "pause", pause_color, size=12))

    def _retranslate_ui(self) -> None:
        lang = self.config.ui_language
        self.subtitle_label.setText("Gemini 4 Live Translate")
        self.captions_btn.setText(t("btn_captions", lang))
        self.settings_btn.setText(t("btn_settings", lang))
        self.sec_live_lbl.setText(t("sec_live", lang))
        self.sec_in_lbl.setText(t("sec_audio_in", lang))
        self.sec_out_lbl.setText(t("sec_audio_out", lang))
        self.sec_voice_lbl.setText(t("sec_voice", lang))
        self.sec_profile_lbl.setText(t("sec_profile", lang))
        self.sec_transcript_lbl.setText(t("sec_transcript", lang))

        self.refresh_dev_btn.setText(_strip_glyph_prefix(t("btn_refresh", lang)))
        self.test_tx_btn.setText(_strip_glyph_prefix(t("btn_test_out", lang)))
        self.browse_voices_btn.setText(t("btn_browse", lang))
        self.noise_cb.setText(t("chk_noise", lang))
        self.voice_mode_segment.set_option_label("replicate", t("rb_match_speaker", lang))
        self.voice_mode_segment.set_option_label("preset", t("rb_preset_voice", lang))
        self.auto_save_cb.setText(t("chk_autosave", lang))
        self.save_as_btn.setText(t("btn_save_as", lang))
        self.clear_btn.setText(t("btn_clear", lang))
        self.error_settings_btn.setText(t("btn_open_settings", lang))
        self.update_open_btn.setText(t("btn_download_update", lang))

        badge_txt = t("badge_active", lang)
        self.profile_badge.setText(badge_txt.capitalize() if badge_txt.isupper() else badge_txt)

        self.in_gain_label.setText(t("lbl_gain", lang, pct=self.in_gain_slider.value()))
        self.out_vol_label.setText(t("lbl_vol", lang, pct=self.out_vol_slider.value()))

        self.status_pill.set_ui_language(lang)
        self.transcript_feed.set_ui_language(lang)
        if self._captions_window is not None:
            self._captions_window.retranslate()

        is_active = self._is_session_active()
        self.start_stop_btn.setText(
            _strip_glyph_prefix(t("btn_stop", lang) if is_active else t("btn_start", lang))
        )
        self.pause_btn.setText(
            _strip_glyph_prefix(
                t("btn_resume", lang) if self._session_state == "paused" else t("btn_pause", lang)
            )
        )
        self._refresh_action_button_icons()
        self._refresh_usage_button()

    def _apply_theme(self) -> None:
        app = QApplication.instance()
        qss = build_stylesheet(self.config.theme)
        if app is not None:
            app.setStyleSheet(qss)
        else:
            self.setStyleSheet(qss)
        self.status_pill.set_theme(self.config.theme)
        self.input_vu.set_theme(self.config.theme)
        self.output_vu.set_theme(self.config.theme)
        self.in_gain_slider.set_theme(self.config.theme)
        self.out_vol_slider.set_theme(self.config.theme)
        self.noise_cb.set_theme(self.config.theme)
        self.auto_save_cb.set_theme(self.config.theme)
        self.transcript_feed.set_theme(self.config.theme)
        if self._captions_window is not None:
            self._captions_window.sync_theme()
        self._refresh_icons()

    def _populate_audio_devices(self) -> None:
        self.input_combo.blockSignals(True)
        self.output_combo.blockSignals(True)
        try:
            self.input_combo.clear()
            for dev in self.audio.list_input_devices():
                self.input_combo.addItem(dev.label, dev.device_id)
            in_idx = self.input_combo.findData(self.config.input_device_id)
            self.input_combo.setCurrentIndex(in_idx if in_idx >= 0 else 0)

            self.output_combo.clear()
            for dev in self.audio.list_output_devices():
                self.output_combo.addItem(dev.label, dev.device_id)
            out_idx = self.output_combo.findData(self.config.output_device_id)
            self.output_combo.setCurrentIndex(out_idx if out_idx >= 0 else 0)
        finally:
            self.input_combo.blockSignals(False)
            self.output_combo.blockSignals(False)

    def _populate_preset_voices(self) -> None:
        self.preset_voice_combo.blockSignals(True)
        try:
            self.preset_voice_combo.clear()
            known: set[str] = set()
            for v in CURATED_VOICES:
                self.preset_voice_combo.addItem(f"{v['name']} ({v['gender']} • {v['style']})", v["name"])
                known.add(v["name"])
            selected = self.config.preset_voice_name.strip()
            if selected and selected not in known:
                self.preset_voice_combo.insertItem(0, f"{selected} (Catalog)", selected)
            idx = self.preset_voice_combo.findData(selected)
            self.preset_voice_combo.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self.preset_voice_combo.blockSignals(False)

    def _populate_profiles_combo(self) -> None:
        self.profile_combo.blockSignals(True)
        try:
            self.profile_combo.clear()
            for prof in self.profiles.list_profiles():
                self.profile_combo.addItem(prof.name, prof.profile_id)
            idx = self.profile_combo.findData(self.config.active_profile_id)
            self.profile_combo.setCurrentIndex(idx if idx >= 0 else 0)
        finally:
            self.profile_combo.blockSignals(False)

    def _load_config_into_controls(self) -> None:
        self.lang_a_combo.blockSignals(True)
        self.lang_b_combo.blockSignals(True)
        try:
            ia = self.lang_a_combo.findData(self.config.lang_a)
            self.lang_a_combo.setCurrentIndex(ia if ia >= 0 else 0)
            ib = self.lang_b_combo.findData(self.config.lang_b)
            self.lang_b_combo.setCurrentIndex(ib if ib >= 0 else 0)
            if self.lang_a_combo.lineEdit():
                self.lang_a_combo.lineEdit().setCursorPosition(0)
            if self.lang_b_combo.lineEdit():
                self.lang_b_combo.lineEdit().setCursorPosition(0)
        finally:
            self.lang_a_combo.blockSignals(False)
            self.lang_b_combo.blockSignals(False)

        self.bilingual_switch.set_languages(self.config.lang_a, self.config.lang_b)
        self.bilingual_switch.set_direction(self.config.active_direction, emit=False)

        gain_pct = int(round(self.config.input_gain * 100))
        self.in_gain_slider.setValue(gain_pct)
        self.noise_cb.setChecked(self.config.noise_suppression)

        vol_pct = int(round(self.config.output_volume * 100))
        self.out_vol_slider.setValue(vol_pct)

        is_preset = self.config.voice_mode == "preset"
        self.voice_mode_segment.set_value("preset" if is_preset else "replicate", emit=False)
        self.preset_voice_combo.setEnabled(is_preset)
        self.browse_voices_btn.setEnabled(is_preset)

        self.auto_save_cb.setChecked(self.config.auto_save_transcript)
        self._update_profile_badge()
        self._update_footer_info()
        self._refresh_usage_button()

    def _connect_signals(self) -> None:
        self.captions_btn.clicked.connect(self._on_open_captions)
        self.usage_btn.clicked.connect(self._on_open_usage)
        self.settings_btn.clicked.connect(self._on_open_settings)
        self.edit_profile_btn.clicked.connect(self._on_manage_profiles)
        self.profile_combo.currentIndexChanged.connect(self._on_profile_combo_changed)
        self.browse_voices_btn.clicked.connect(self._on_browse_voices)

        self.start_stop_btn.clicked.connect(self._on_start_stop_clicked)
        self.pause_btn.clicked.connect(self._on_pause_clicked)
        self.bilingual_switch.direction_changed.connect(self._on_direction_changed)
        self.lang_a_combo.currentIndexChanged.connect(self._on_language_pair_changed)
        self.lang_b_combo.currentIndexChanged.connect(self._on_language_pair_changed)
        self.swap_langs_btn.clicked.connect(self._on_swap_languages)
        self.fav_pairs_btn.clicked.connect(self._on_favorite_pairs_menu)

        self.refresh_dev_btn.clicked.connect(self._on_refresh_devices)
        self.input_combo.currentIndexChanged.connect(self._on_input_device_changed)
        self.output_combo.currentIndexChanged.connect(self._on_output_device_changed)
        self.in_gain_slider.valueChanged.connect(self._on_input_gain_changed)
        self.out_vol_slider.valueChanged.connect(self._on_output_volume_changed)
        self.noise_cb.toggled.connect(self._on_noise_toggled)
        self.test_tx_btn.clicked.connect(self._on_test_transmitter)

        self.voice_mode_segment.value_changed.connect(self._on_voice_mode_changed)
        self.preset_voice_combo.currentIndexChanged.connect(self._on_preset_voice_changed)

        self.font_down_btn.clicked.connect(lambda: self._adjust_font_size(-2))
        self.font_up_btn.clicked.connect(lambda: self._adjust_font_size(+2))
        self.auto_save_cb.toggled.connect(self._on_auto_save_toggled)
        self.save_as_btn.clicked.connect(self._on_save_transcript_as)
        self.clear_btn.clicked.connect(self._on_clear_transcript)

        self.error_dismiss_btn.clicked.connect(self._hide_error_banner)
        self.error_settings_btn.clicked.connect(self._on_open_settings)
        self.update_dismiss_btn.clicked.connect(lambda: self.update_banner.setVisible(False))
        self.update_open_btn.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl(self._update_url)) if self._update_url else None
        )

        self.audio.devices_changed.connect(self._populate_audio_devices)
        self.audio.input_level_changed.connect(self.input_vu.set_level)
        self.audio.output_level_changed.connect(self.output_vu.set_level)
        self.audio.pcm_chunk_ready.connect(self.worker.push_audio_chunk)
        self.audio.audio_error.connect(lambda msg: self._show_error_banner(msg))

        self.worker.state_changed.connect(self._on_worker_state_changed)
        self.worker.audio_received.connect(self._on_audio_received)
        self.worker.audio_sent_bytes.connect(self.usage.record_input_audio_bytes)
        self.worker.usage_received.connect(self._on_usage_received)
        self.worker.input_transcript_received.connect(self._on_input_transcript)
        self.worker.output_transcript_received.connect(self._on_output_transcript)
        self.worker.turn_sealed.connect(self.transcript.seal_current_turn)
        self.worker.error_occurred.connect(self._on_worker_error)

    # ------------------------------------------------------------------
    # Session Controls
    # ------------------------------------------------------------------
    def _is_session_active(self) -> bool:
        return self._session_state in ("connecting", "live", "paused", "reconnecting")

    def _current_session_params(self):
        return make_session_params(
            self.config,
            self.active_profile(),
            self.config.effective_api_key(self.secrets),
        )

    def _on_start_stop_clicked(self) -> None:
        lang = self.config.ui_language
        if self._is_session_active():
            reply = QMessageBox.question(
                self,
                t("confirm_stop_title", lang),
                t("confirm_stop_body", lang),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if reply != QMessageBox.StandardButton.Yes:
                return
            self._stop_translation()
        else:
            self._start_translation()

    def _start_translation(self) -> None:
        self._hide_error_banner()
        if not self.config.effective_api_key(self.secrets):
            self._show_error_banner(
                t("err_no_key", self.config.ui_language), show_settings_cta=True
            )
            return

        if not self.audio.start_output():
            return
        if not self.audio.start_input_monitor():
            return

        self._elapsed_seconds = 0
        self._update_timer_display()
        self.usage.start_session(
            self.config.source_language_code(), self.config.target_language_code()
        )
        self._refresh_usage_button()
        self.audio.set_streaming_enabled(True)
        self.worker.start_session(self._current_session_params())

    def _stop_translation(self) -> None:
        self.audio.set_streaming_enabled(False)
        self.audio.clear_output_buffer()
        self.worker.stop_session()
        self.usage.end_session()
        self._flush_auto_save()
        self._refresh_usage_button()
        self._elapsed_timer.stop()
        self._elapsed_seconds = 0
        self._update_timer_display()

    def _on_pause_clicked(self) -> None:
        if self._session_state == "paused":
            self.audio.set_streaming_enabled(True)
            self.worker.resume_session(self._current_session_params())
        elif self._session_state in ("live", "connecting", "reconnecting"):
            self.audio.set_streaming_enabled(False)
            self.audio.clear_output_buffer()
            self.worker.pause_session()
            self._flush_auto_save()

    def _on_worker_state_changed(self, state: str, detail: str) -> None:
        self._session_state = state
        self.status_pill.set_state(state, detail)
        lang = self.config.ui_language

        is_active = self._is_session_active()
        if is_active:
            self.start_stop_btn.setText(_strip_glyph_prefix(t("btn_stop", lang)))
            self.start_stop_btn.setObjectName("StopButton")
        else:
            self.start_stop_btn.setText(_strip_glyph_prefix(t("btn_start", lang)))
            self.start_stop_btn.setObjectName("StartButton")
        self._repolish(self.start_stop_btn)

        self.pause_btn.setEnabled(is_active)
        is_paused = state == "paused"
        self.pause_btn.setText(
            _strip_glyph_prefix(t("btn_resume", lang) if is_paused else t("btn_pause", lang))
        )
        self.pause_btn.setProperty("paused", "true" if is_paused else "false")
        self._repolish(self.pause_btn)
        self._refresh_action_button_icons()

        if state == "live":
            self._hide_error_banner()
            self.audio.set_streaming_enabled(True)
            if not self._elapsed_timer.isActive():
                self._elapsed_timer.start()
        elif state in ("paused", "ready", "error"):
            self.audio.set_streaming_enabled(False)
            self._elapsed_timer.stop()
            if state == "ready":
                self._elapsed_seconds = 0
                self._update_timer_display()

        self._update_footer_info()

    def _on_worker_error(self, msg: str) -> None:
        show_cta = "api key" in msg.lower() or "unauthenticated" in msg.lower()
        self._show_error_banner(msg, show_settings_cta=show_cta)

    def _on_elapsed_tick(self) -> None:
        self._elapsed_seconds += 1
        self._update_timer_display()
        self.usage.add_active_seconds(1.0)
        self._refresh_usage_button()
        self._update_footer_info()

    def _update_timer_display(self) -> None:
        hrs, rem = divmod(self._elapsed_seconds, 3600)
        mins, secs = divmod(rem, 60)
        self.timer_label.setText(f"{hrs:02d}:{mins:02d}:{secs:02d}")

    @staticmethod
    def _repolish(widget: QWidget) -> None:
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()

    # ------------------------------------------------------------------
    # Bilingual Pair, Profiles, Audio & Voice Handlers
    # ------------------------------------------------------------------
    def _on_swap_languages(self) -> None:
        self._apply_pair(self.config.lang_b, self.config.lang_a)

    def _on_language_pair_changed(self) -> None:
        la = str(self.lang_a_combo.currentData() or "")
        lb = str(self.lang_b_combo.currentData() or "")
        if not la or not lb:
            return
        if la == lb:
            if self.sender() is self.lang_a_combo:
                lb = self.config.lang_a
            else:
                la = self.config.lang_b
            self.lang_a_combo.blockSignals(True)
            self.lang_b_combo.blockSignals(True)
            self.lang_a_combo.setCurrentIndex(max(0, self.lang_a_combo.findData(la)))
            self.lang_b_combo.setCurrentIndex(max(0, self.lang_b_combo.findData(lb)))
            self.lang_a_combo.blockSignals(False)
            self.lang_b_combo.blockSignals(False)

        self.config.lang_a = la
        self.config.lang_b = lb
        self.config.add_favorite_pair(la, lb)
        self.config.save()

        self.bilingual_switch.set_languages(la, lb)
        self.usage.set_pair(self.config.source_language_code(), self.config.target_language_code())
        self._update_footer_info()
        if self._session_state in ("live", "connecting", "reconnecting"):
            self.audio.clear_output_buffer()
            self.worker.update_live_params(self._current_session_params())

    def _on_favorite_pairs_menu(self) -> None:
        menu = QMenu(self)
        for pair in self.config.favorite_pairs:
            if len(pair) != 2:
                continue
            la, lb = get_language(pair[0]), get_language(pair[1])
            act = menu.addAction(f"{la.badge} ↔ {lb.badge}   {la.name} ↔ {lb.name}")
            act.triggered.connect(lambda _=False, a=pair[0], b=pair[1]: self._apply_pair(a, b))
        menu.exec(self.fav_pairs_btn.mapToGlobal(self.fav_pairs_btn.rect().bottomLeft()))

    def _apply_pair(self, code_a: str, code_b: str) -> None:
        self.lang_a_combo.blockSignals(True)
        self.lang_b_combo.blockSignals(True)
        ia = self.lang_a_combo.findData(code_a)
        ib = self.lang_b_combo.findData(code_b)
        if ia >= 0:
            self.lang_a_combo.setCurrentIndex(ia)
        if ib >= 0:
            self.lang_b_combo.setCurrentIndex(ib)
        if self.lang_a_combo.lineEdit():
            self.lang_a_combo.lineEdit().setCursorPosition(0)
        if self.lang_b_combo.lineEdit():
            self.lang_b_combo.lineEdit().setCursorPosition(0)
        self.lang_a_combo.blockSignals(False)
        self.lang_b_combo.blockSignals(False)
        self._on_language_pair_changed()

    def _on_direction_changed(self, direction: str) -> None:
        if direction not in ("a_to_b", "b_to_a"):
            return
        self.config.active_direction = direction  # type: ignore[assignment]
        self.config.save()
        self.usage.set_pair(self.config.source_language_code(), self.config.target_language_code())
        self._update_footer_info()
        if self._session_state in ("live", "connecting", "reconnecting"):
            self.audio.clear_output_buffer()
            self.worker.update_live_params(self._current_session_params())

    def _on_profile_combo_changed(self) -> None:
        pid = str(self.profile_combo.currentData() or "general")
        self.config.active_profile_id = pid
        prof = self.profiles.get_profile(pid)
        self.config.save()
        if prof.lang_a and prof.lang_b and prof.lang_a != prof.lang_b:
            self._apply_pair(prof.lang_a, prof.lang_b)
        self._sync_transcript_metadata()
        self._update_profile_badge()
        self._update_footer_info()
        if self._session_state in ("live", "connecting", "reconnecting"):
            self.worker.update_live_params(self._current_session_params())

    def _on_manage_profiles(self) -> None:
        dlg = ProfileManagerDialog(
            self.profiles,
            self.config.active_profile_id,
            theme=self.config.theme,
            is_live=self._session_state in ("live", "connecting", "reconnecting"),
            parent=self,
        )
        if dlg.exec() == ProfileManagerDialog.DialogCode.Accepted:
            self.config.active_profile_id = dlg.selected_profile_id
            self.config.save()
            self._populate_profiles_combo()
            prof = self.active_profile()
            if prof.lang_a and prof.lang_b and prof.lang_a != prof.lang_b:
                self._apply_pair(prof.lang_a, prof.lang_b)
            self._sync_transcript_metadata()
            self._update_profile_badge()
            self._update_footer_info()
            if self._session_state in ("live", "connecting", "reconnecting"):
                self.worker.update_live_params(self._current_session_params())

    def _sync_transcript_metadata(self) -> None:
        prof = self.active_profile()
        self.transcript.set_metadata(
            profile_name=prof.name,
            event_topic=prof.topic,
            key_references=prof.key_references,
            speaker_names=prof.proper_names,
        )

    def _update_profile_badge(self) -> None:
        prof = self.active_profile()
        self.profile_badge.setVisible(prof.has_active_context())

    def _on_refresh_devices(self) -> None:
        self._populate_audio_devices()
        self.audio.start_input_monitor()

    def _on_input_device_changed(self, _index: int) -> None:
        dev_id = str(self.input_combo.currentData() or "")
        self.config.input_device_id = dev_id
        self.config.save()
        self.audio.set_input_device(dev_id)

    def _on_output_device_changed(self, _index: int) -> None:
        dev_id = str(self.output_combo.currentData() or "")
        self.config.output_device_id = dev_id
        self.config.save()
        self.audio.set_output_device(dev_id)

    def _on_input_gain_changed(self, pct: int) -> None:
        self.in_gain_label.setText(t("lbl_gain", self.config.ui_language, pct=pct))
        self.config.input_gain = pct / 100.0
        self.audio.set_input_gain(self.config.input_gain)
        self.config.save()

    def _on_output_volume_changed(self, pct: int) -> None:
        self.out_vol_label.setText(t("lbl_vol", self.config.ui_language, pct=pct))
        self.config.output_volume = pct / 100.0
        self.audio.set_output_volume(self.config.output_volume)
        self.config.save()

    def _on_noise_toggled(self, checked: bool) -> None:
        self.config.noise_suppression = checked
        self.audio.set_noise_suppression(checked)
        self.config.save()

    def _on_test_transmitter(self) -> None:
        self._hide_error_banner()
        self.audio.play_test_tone()

    def _on_voice_mode_changed(self, mode: str) -> None:
        is_preset = mode == "preset"
        self.config.voice_mode = "preset" if is_preset else "replicate"
        self.preset_voice_combo.setEnabled(is_preset)
        self.browse_voices_btn.setEnabled(is_preset)
        self.config.save()
        self._update_footer_info()
        if self._session_state in ("live", "connecting", "reconnecting"):
            self.worker.update_live_params(self._current_session_params())

    def _on_preset_voice_changed(self, _index: int) -> None:
        voice_name = str(self.preset_voice_combo.currentData() or "").strip()
        if not voice_name:
            return
        self.config.preset_voice_name = voice_name
        self.config.save()
        self._update_footer_info()
        if self.config.voice_mode == "preset" and self._session_state in (
            "live",
            "connecting",
            "reconnecting",
        ):
            self.worker.update_live_params(self._current_session_params())

    def _on_browse_voices(self) -> None:
        api_key = self.config.effective_api_key(self.secrets)
        if not api_key:
            self._show_error_banner(
                t("err_no_key", self.config.ui_language), show_settings_cta=True
            )
            return
        dlg = VoiceBrowserDialog(
            api_key=api_key,
            current_voice=self.config.preset_voice_name,
            theme=self.config.theme,
            parent=self,
        )
        if dlg.exec() == VoiceBrowserDialog.DialogCode.Accepted and dlg.selected_voice:
            self.config.preset_voice_name = dlg.selected_voice
            self.config.voice_mode = "preset"
            self.config.save()
            self._populate_preset_voices()
            self._load_config_into_controls()
            if self._session_state in ("live", "connecting", "reconnecting"):
                self.worker.update_live_params(self._current_session_params())

    # ------------------------------------------------------------------
    # Pop-Out Captions, Usage, Settings & Update Banner
    # ------------------------------------------------------------------
    def _on_open_captions(self) -> None:
        if self._captions_window is None:
            self._captions_window = CaptionsWindow(self.config, self)
            if self.transcript.entries:
                self._captions_window.update_entry(self.transcript.entries[-1])
        self._captions_window.show()
        self._captions_window.raise_()
        self._captions_window.activateWindow()

    def _on_open_usage(self) -> None:
        if self._usage_dialog is None or not self._usage_dialog.isVisible():
            self._usage_dialog = UsageDialog(self.config, self.usage, self)
            self._usage_dialog.finished.connect(self._refresh_usage_button)
            self._usage_dialog.show()
        else:
            self._usage_dialog.refresh()
            self._usage_dialog.raise_()
            self._usage_dialog.activateWindow()

    def _on_open_settings(self) -> None:
        prev_theme = self.config.theme
        prev_echo = self.config.echo_target_language
        prev_lang = self.config.ui_language
        prev_key = self.config.effective_api_key(self.secrets)

        dlg = SettingsDialog(
            self.config,
            self.secrets,
            input_devices=[d.label for d in self.audio.list_input_devices()],
            output_devices=[d.label for d in self.audio.list_output_devices()],
            parent=self,
        )
        dlg.run_wizard_requested.connect(self.run_first_run_wizard)
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            dlg.apply_to_config(self.config)
            self.config.save()
            if self.config.theme != prev_theme:
                self._apply_theme()
            if self.config.ui_language != prev_lang:
                self._retranslate_ui()
            self._update_footer_info()
            if self.config.effective_api_key(self.secrets) != prev_key:
                self._hide_error_banner()
            if (
                self.config.echo_target_language != prev_echo
                and self._session_state in ("live", "connecting", "reconnecting")
            ):
                self.worker.update_live_params(self._current_session_params())

    def _on_update_found(self, latest: str, url: str) -> None:
        self._update_url = url
        self.update_label.setText(
            t("update_available", self.config.ui_language, latest=latest, current=__version__)
        )
        self.update_banner.setVisible(True)

    # ------------------------------------------------------------------
    # Audio, Usage & Transcript Events
    # ------------------------------------------------------------------
    def _on_audio_received(self, pcm_bytes: bytes) -> None:
        self.usage.record_output_audio_bytes(len(pcm_bytes))
        self.audio.play_output_pcm_24k(pcm_bytes)

    def _on_usage_received(self, payload: dict) -> None:
        self.usage.record_server_usage(payload)
        self._refresh_usage_button()

    def _refresh_usage_button(self) -> None:
        snap = self.usage.snapshot()
        pal = get_palette(self.config.theme)
        base_lbl = t("btn_usage", self.config.ui_language)
        if self.config.usage_plan_mode == "free":
            limit = max(1, self.config.free_daily_token_limit)
            ratio = snap.today_tokens / limit
            text = f"{base_lbl} · {format_tokens(snap.today_tokens)}" if snap.today_tokens > 0 else base_lbl
        else:
            budget = max(0.01, self.config.paid_credit_budget_usd)
            ratio = snap.month_cost_usd / budget
            text = f"{base_lbl} · ${snap.month_cost_usd:.2f}" if snap.month_cost_usd > 0 else base_lbl

        self.usage_btn.setText(text)
        if ratio >= 0.85:
            self.usage_btn.setIcon(sf_icon("usage", pal.danger, size=15))
            self.usage_btn.setStyleSheet(
                f"background-color: {pal.danger_bg}; color: {pal.danger}; "
                f"border: 1px solid {pal.danger_border}; border-radius: 7px;"
            )
        elif ratio >= 0.60:
            self.usage_btn.setIcon(sf_icon("usage", pal.paused, size=15))
            self.usage_btn.setStyleSheet(
                f"background-color: {pal.paused_bg}; color: {pal.paused}; "
                f"border: 1px solid {pal.paused_border}; border-radius: 7px;"
            )
        else:
            self.usage_btn.setIcon(sf_icon("usage", pal.text_secondary, size=15))
            self.usage_btn.setStyleSheet("")

    def _on_input_transcript(self, text: str, src_code: str, dst_code: str) -> None:
        entry, _ = self.transcript.add_input_fragment(text, src_code, dst_code)
        self.transcript_feed.upsert_entry(entry)
        if self._captions_window is not None and self._captions_window.isVisible():
            self._captions_window.update_entry(entry)
        self._maybe_auto_save()

    def _on_output_transcript(self, text: str, src_code: str, dst_code: str) -> None:
        entry, _ = self.transcript.add_output_fragment(text, src_code, dst_code)
        self.transcript_feed.upsert_entry(entry)
        if self._captions_window is not None and self._captions_window.isVisible():
            self._captions_window.update_entry(entry)
        self._maybe_auto_save()

    def _maybe_auto_save(self) -> None:
        if not self.config.auto_save_transcript:
            return
        if not self._auto_save_timer.isActive():
            self._auto_save_timer.start()

    def _flush_auto_save(self) -> None:
        self._auto_save_timer.stop()
        if not self.config.auto_save_transcript:
            return
        try:
            saved = self.transcript.auto_save(Path(self.config.transcript_save_dir))
            if saved is not None:
                self.footer_save_label.setText(f"Auto-saved · {saved.name}")
                self.footer_save_label.setToolTip(str(saved))
        except OSError as exc:
            log.warning("Auto-save failed: %s", exc)

    def _on_auto_save_toggled(self, checked: bool) -> None:
        self.config.auto_save_transcript = checked
        self.config.save()
        if checked:
            self._flush_auto_save()
        else:
            self._auto_save_timer.stop()
            self.footer_save_label.setText("")

    def _adjust_font_size(self, delta: int) -> None:
        new_size = max(11, min(28, self.config.transcript_font_size + delta))
        if new_size != self.config.transcript_font_size:
            self.config.transcript_font_size = new_size
            self.config.save()
            self.transcript_feed.set_font_size(new_size)

    def _on_save_transcript_as(self) -> None:
        if not self.transcript.entries:
            QMessageBox.information(self, "Nothing to Export", "The live transcript is currently empty.")
            return
        default_dir = Path(self.config.transcript_save_dir)
        default_dir.mkdir(parents=True, exist_ok=True)
        stamp = self.transcript.started_at.strftime("%Y-%m-%d_%H-%M")
        default_file = str(default_dir / f"livebridge_{stamp}.md")
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Export Transcript or Subtitles",
            default_file,
            "Markdown (*.md);;Plain Text (*.txt);;SubRip Subtitles (*.srt);;WebVTT Subtitles (*.vtt)",
        )
        if not path_str:
            return
        try:
            saved = self.transcript.save_to_file(Path(path_str))
            self.footer_save_label.setText(f"Exported · {saved.name}")
            self.footer_save_label.setToolTip(str(saved))
        except OSError as exc:
            QMessageBox.warning(self, "Export Failed", f"Could not export transcript:\n{exc}")

    def _on_clear_transcript(self) -> None:
        if not self.transcript.entries:
            return
        lang = self.config.ui_language
        reply = QMessageBox.question(
            self,
            t("confirm_clear_title", lang),
            t("confirm_clear_body", lang),
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Cancel,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.transcript.clear()
            self._sync_transcript_metadata()
            self.transcript_feed.clear_entries()
            if self._captions_window is not None:
                self._captions_window.clear_captions()
            self.footer_save_label.setText("")

    def _show_error_banner(self, message: str, show_settings_cta: bool = False) -> None:
        pal = get_palette(self.config.theme)
        self.error_label.setText(message)
        self.error_label.setStyleSheet(f"color: {pal.text_primary}; font-size: 12px;")
        self.error_settings_btn.setVisible(show_settings_cta)
        self.error_banner.setVisible(True)

    def _hide_error_banner(self) -> None:
        self.error_banner.setVisible(False)

    def _update_footer_info(self) -> None:
        src_b = get_language(self.config.source_language_code()).badge
        dst_b = get_language(self.config.target_language_code()).badge
        voice_txt = (
            "Match Speaker"
            if self.config.voice_mode == "replicate"
            else self.config.preset_voice_name
        )
        echo_txt = "Echo On" if self.config.echo_target_language else "Echo Off"
        buf_sec = self.audio.output_buffered_seconds()
        buf_txt = f"  ·  Queue {buf_sec:.1f}s" if self._session_state == "live" else ""
        self.footer_info_label.setText(
            f"{src_b} → {dst_b}  ·  {self.active_profile().name}  ·  {voice_txt}  ·  {echo_txt}{buf_txt}"
        )

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if self._is_session_active():
            lang = self.config.ui_language
            reply = QMessageBox.question(
                self,
                t("confirm_quit_title", lang),
                t("confirm_quit_body", lang),
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Cancel,
            )
            if reply != QMessageBox.StandardButton.Yes:
                event.ignore()
                return

        self._flush_auto_save()
        self.usage.end_session()
        if self._usage_dialog is not None:
            self._usage_dialog.close()
        if self._captions_window is not None:
            self._captions_window.close()
        self.audio.shutdown()
        self.worker.shutdown()
        event.accept()
