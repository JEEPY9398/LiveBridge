"""Pop-out Live Captions window for projectors, stage displays, TVs, and OBS chroma-key overlays."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..config import AppConfig, CaptionBgMode
from ..i18n import t
from ..languages import get_language
from ..transcript import TranscriptEntry
from .icons import sf_icon
from .theme import get_palette
from .widgets import AppleToggleSwitch


class CaptionsWindow(QWidget):
    """Standalone Apple-styled live subtitle window supporting full-screen and OBS chroma-key backgrounds."""

    def __init__(self, config: AppConfig, parent: QWidget | None = None) -> None:
        super().__init__(parent, Qt.WindowType.Window)
        self._config = config
        self._latest_entry: TranscriptEntry | None = None

        self.resize(960, 320)
        self.setMinimumSize(540, 220)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Sleek top control toolbar (can be toggled hidden with H for clean OBS/projector output)
        self._toolbar = QFrame()
        self._toolbar.setObjectName("HeaderBar")
        self._toolbar.setFixedHeight(48)
        tb = QHBoxLayout(self._toolbar)
        tb.setContentsMargins(16, 0, 16, 0)
        tb.setSpacing(10)

        stepper_row = QHBoxLayout()
        stepper_row.setContentsMargins(0, 0, 0, 0)
        stepper_row.setSpacing(0)
        self._font_down = QPushButton("A−")
        self._font_down.setObjectName("StepperLeft")
        self._font_down.setFixedSize(36, 28)
        self._font_down.setCursor(Qt.CursorShape.PointingHandCursor)
        self._font_up = QPushButton("A+")
        self._font_up.setObjectName("StepperRight")
        self._font_up.setFixedSize(36, 28)
        self._font_up.setCursor(Qt.CursorShape.PointingHandCursor)
        stepper_row.addWidget(self._font_down)
        stepper_row.addWidget(self._font_up)

        self._show_source_cb = AppleToggleSwitch("", config.theme, accent="blue")
        self._show_source_cb.setChecked(config.captions_show_source)

        self._bg_label = QLabel()
        self._bg_label.setObjectName("MutedLabel")
        self._bg_combo = QComboBox()
        self._bg_combo.setMinimumWidth(160)
        self._bg_combo.addItem("Dark Stage", "dark")
        self._bg_combo.addItem("Light Stage", "light")
        self._bg_combo.addItem("Chroma Green (OBS)", "chroma_green")
        self._bg_combo.addItem("Chroma Blue (OBS)", "chroma_blue")
        idx = self._bg_combo.findData(config.captions_bg_mode)
        self._bg_combo.setCurrentIndex(max(0, idx))

        self._hide_bar_btn = QPushButton("Hide Bar (H)")
        self._hide_bar_btn.setObjectName("ToolbarButton")
        self._hide_bar_btn.setFixedHeight(28)
        self._hide_bar_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        self._fs_btn = QPushButton()
        self._fs_btn.setObjectName("ToolbarButton")
        self._fs_btn.setFixedHeight(28)
        self._fs_btn.setIconSize(QSize(14, 14))
        self._fs_btn.setCursor(Qt.CursorShape.PointingHandCursor)

        tb.addLayout(stepper_row)
        tb.addSpacing(4)
        tb.addWidget(self._show_source_cb)
        tb.addSpacing(8)
        tb.addWidget(self._bg_label)
        tb.addWidget(self._bg_combo)
        tb.addStretch(1)
        tb.addWidget(self._hide_bar_btn)
        tb.addWidget(self._fs_btn)
        root.addWidget(self._toolbar)

        # Main caption canvas
        self._stage = QFrame()
        stage_lay = QVBoxLayout(self._stage)
        stage_lay.setContentsMargins(48, 28, 48, 32)
        stage_lay.setSpacing(14)
        stage_lay.addStretch(1)

        self._source_label = QLabel("")
        self._source_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._source_label.setWordWrap(True)
        stage_lay.addWidget(self._source_label)

        self._translated_label = QLabel("")
        self._translated_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._translated_label.setWordWrap(True)
        stage_lay.addWidget(self._translated_label)

        stage_lay.addStretch(1)
        root.addWidget(self._stage, 1)

        self._font_down.clicked.connect(lambda: self._adjust_font(-4))
        self._font_up.clicked.connect(lambda: self._adjust_font(+4))
        self._show_source_cb.toggled.connect(self._on_show_source_toggled)
        self._bg_combo.currentIndexChanged.connect(self._on_bg_changed)
        self._fs_btn.clicked.connect(self.toggle_fullscreen)
        self._hide_bar_btn.clicked.connect(self._toggle_toolbar)

        self.retranslate()
        self._apply_stage_style()
        self._render_entry()

    def sync_theme(self) -> None:
        self._show_source_cb.set_theme(self._config.theme)
        self._apply_stage_style()

    def retranslate(self) -> None:
        lang = self._config.ui_language
        self.setWindowTitle(t("captions_title", lang))
        self._show_source_cb.setText(t("captions_show_source", lang))
        self._bg_label.setText(t("captions_bg", lang))
        self._fs_btn.setText(t("captions_fullscreen", lang))
        if self._latest_entry is None:
            self._translated_label.setText(t("captions_waiting", lang))

    def update_entry(self, entry: TranscriptEntry) -> None:
        self._latest_entry = entry
        self._render_entry()

    def clear_captions(self) -> None:
        self._latest_entry = None
        self._render_entry()

    def _render_entry(self) -> None:
        if self._latest_entry is None:
            self._source_label.setVisible(False)
            self._translated_label.setText(t("captions_waiting", self._config.ui_language))
            return

        e = self._latest_entry
        show_src = self._config.captions_show_source and bool(e.source_text.strip())
        self._source_label.setVisible(show_src)
        if show_src:
            src_b = get_language(e.source_code).badge
            self._source_label.setText(f"{src_b}  {e.source_text.strip()}")

        text = e.translated_text.strip() or "…"
        self._translated_label.setText(text)

    def _adjust_font(self, delta: int) -> None:
        self._config.captions_font_size = max(18, min(72, self._config.captions_font_size + delta))
        self._config.save()
        self._apply_stage_style()

    def _on_show_source_toggled(self, checked: bool) -> None:
        self._config.captions_show_source = checked
        self._config.save()
        self._render_entry()

    def _on_bg_changed(self) -> None:
        val = str(self._bg_combo.currentData() or "dark")
        if val in ("dark", "light", "chroma_green", "chroma_blue"):
            self._config.captions_bg_mode = val  # type: ignore[assignment]
            self._config.save()
            self._apply_stage_style()

    def toggle_fullscreen(self) -> None:
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    def _toggle_toolbar(self) -> None:
        self._toolbar.setVisible(not self._toolbar.isVisible())

    def keyPressEvent(self, event: QKeyEvent) -> None:  # noqa: N802
        if event.key() == Qt.Key.Key_F11:
            self.toggle_fullscreen()
        elif event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.showNormal()
        elif event.key() == Qt.Key.Key_H:
            self._toggle_toolbar()
        else:
            super().keyPressEvent(event)

    def _apply_stage_style(self) -> None:
        pal = get_palette(self._config.theme)
        self._fs_btn.setIcon(sf_icon("fullscreen", pal.text_secondary, size=14))

        mode: CaptionBgMode = self._config.captions_bg_mode
        size = self._config.captions_font_size
        src_size = max(14, int(round(size * 0.54)))
        font_stack = '"SF Pro Display", "Adwaita Sans", "Inter", "Cantarell", sans-serif'

        if mode == "light":
            bg, fg, src_fg = "#FFFFFF", "#1D1D1F", "#6E6E73"
            pill = "background: transparent;"
        elif mode == "chroma_green":
            bg, fg, src_fg = "#00B140", "#FFFFFF", "#E5E5EA"
            pill = "background-color: rgba(18, 18, 20, 0.78); border-radius: 14px; padding: 12px 24px;"
        elif mode == "chroma_blue":
            bg, fg, src_fg = "#0047BB", "#FFFFFF", "#E5E5EA"
            pill = "background-color: rgba(18, 18, 20, 0.78); border-radius: 14px; padding: 12px 24px;"
        else:
            bg, fg, src_fg = "#0A0A0C", "#F5F5F7", "#8E8E93"
            pill = "background: transparent;"

        self._stage.setStyleSheet(f"background-color: {bg};")
        self._source_label.setStyleSheet(
            f"font-family: {font_stack}; color: {src_fg}; font-size: {src_size}px; "
            f"font-weight: 400; letter-spacing: -0.1px; {pill}"
        )
        self._translated_label.setStyleSheet(
            f"font-family: {font_stack}; color: {fg}; font-size: {size}px; "
            f"font-weight: 600; letter-spacing: -0.4px; {pill}"
        )
