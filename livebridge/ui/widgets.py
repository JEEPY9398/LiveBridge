"""Apple-inspired custom UI controls: sliders, pill toggles, segmented controls, VU meter, status pill, and transcript feed."""

from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QFontMetrics,
    QLinearGradient,
    QMouseEvent,
    QPainter,
    QPainterPath,
    QPaintEvent,
    QPen,
    QResizeEvent,
)
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from ..config import ActiveDirection, ThemeMode
from ..i18n import t
from ..languages import get_language
from ..transcript import TranscriptEntry, pair_badge
from .icons import render_svg_pixmap, sf_icon
from .theme import ThemePalette, get_palette


class AppleSlider(QSlider):
    """macOS-style horizontal slider with 4px pill track and circular elevated white knob."""

    def __init__(
        self,
        orientation: Qt.Orientation = Qt.Orientation.Horizontal,
        theme: ThemeMode = "dark",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(orientation, parent)
        self._palette: ThemePalette = get_palette(theme)
        self._hovered = False
        self._pressed = False
        self.setFixedHeight(22)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)

    def set_theme(self, theme: ThemeMode) -> None:
        self._palette = get_palette(theme)
        self.update()

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._pressed = True
            self._set_value_from_x(event.position().x())
            self.update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._pressed:
            self._set_value_from_x(event.position().x())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:  # noqa: N802
        if self._pressed:
            self._pressed = False
            self.update()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _set_value_from_x(self, x: float) -> None:
        margin = 9.0
        usable = max(1.0, self.width() - 2 * margin)
        ratio = max(0.0, min(1.0, (x - margin) / usable))
        val = int(round(self.minimum() + ratio * (self.maximum() - self.minimum())))
        self.setValue(val)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = float(self.width())
        h = float(self.height())
        cy = h / 2.0
        margin = 9.0
        track_h = 4.0
        usable = max(1.0, w - 2 * margin)

        span = max(1, self.maximum() - self.minimum())
        ratio = max(0.0, min(1.0, (self.value() - self.minimum()) / span))
        thumb_x = margin + ratio * usable

        # Recessed track
        track_bg = QColor("#3A3A3D") if self._palette.mode == "dark" else QColor("#DCDCE2")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_bg)
        p.drawRoundedRect(QRectF(margin, cy - track_h / 2.0, usable, track_h), track_h / 2.0, track_h / 2.0)

        # Active Apple Blue fill
        fill_w = max(0.0, thumb_x - margin)
        if fill_w > 0.5:
            p.setBrush(QColor(self._palette.accent if self.isEnabled() else self._palette.text_muted))
            p.drawRoundedRect(QRectF(margin, cy - track_h / 2.0, fill_w, track_h), track_h / 2.0, track_h / 2.0)

        # Circular elevated white thumb with subtle macOS shadow
        radius = 7.5 if (self._hovered or self._pressed) else 7.0
        shadow_alpha = 70 if self._palette.mode == "dark" else 42
        p.setBrush(QColor(0, 0, 0, shadow_alpha))
        p.drawEllipse(QPointF(thumb_x, cy + 1.2), radius + 0.4, radius + 0.4)

        ring_color = QColor(0, 0, 0, 80) if self._palette.mode == "dark" else QColor(0, 0, 0, 38)
        p.setPen(QPen(ring_color, 0.8))
        p.setBrush(QColor("#FFFFFF") if self.isEnabled() else QColor("#AEAEB2"))
        p.drawEllipse(QPointF(thumb_x, cy), radius, radius)


class AppleToggleSwitch(QCheckBox):
    """Authentic macOS/iOS pill toggle switch (drop-in QCheckBox subclass)."""

    def __init__(
        self,
        text: str = "",
        theme: ThemeMode = "dark",
        accent: str = "blue",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(text, parent)
        self._palette: ThemePalette = get_palette(theme)
        self._accent_kind = accent  # "blue" | "green"
        self._hovered = False
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

    def set_theme(self, theme: ThemeMode) -> None:
        self._palette = get_palette(theme)
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        fm = QFontMetrics(self.font())
        text_w = fm.horizontalAdvance(self.text()) + (7 if self.text() else 0)
        return QSize(33 + text_w, 22)

    def hitButton(self, pos) -> bool:  # noqa: N802
        return self.rect().contains(pos)

    def enterEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:  # noqa: N802
        self._hovered = False
        self.update()
        super().leaveEvent(event)

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        track_w = 32.0
        track_h = 18.0
        y = (self.height() - track_h) / 2.0

        checked = self.isChecked()
        if checked:
            active_hex = self._palette.live if self._accent_kind == "green" else self._palette.accent
            track_color = QColor(active_hex)
        else:
            if self._palette.mode == "dark":
                track_color = QColor("#454549" if self._hovered else "#3A3A3D")
            else:
                track_color = QColor("#C7C7CC" if self._hovered else "#D1D1D6")

        if not self.isEnabled():
            track_color.setAlpha(120)

        # Pill track
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track_color)
        p.drawRoundedRect(QRectF(0.0, y, track_w, track_h), track_h / 2.0, track_h / 2.0)

        # Circular white thumb with subtle elevation shadow
        knob_d = 14.0
        knob_x = (track_w - knob_d - 2.0) if checked else 2.0
        knob_y = y + 2.0
        p.setBrush(QColor(0, 0, 0, 48 if self._palette.mode == "dark" else 34))
        p.drawEllipse(QRectF(knob_x, knob_y + 0.8, knob_d, knob_d))
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(knob_x, knob_y, knob_d, knob_d))

        # Optional text label
        if self.text():
            text_color = QColor(self._palette.text_primary if self.isEnabled() else self._palette.text_muted)
            p.setPen(text_color)
            p.setFont(self.font())
            text_rect = QRectF(track_w + 7.0, 0.0, max(0.0, self.width() - track_w - 7.0), float(self.height()))
            p.drawText(text_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self.text())


class AppleSegmentedControl(QFrame):
    """Authentic macOS segmented control with recessed track and elevated active pill."""

    value_changed = Signal(str)

    def __init__(
        self,
        options: list[tuple[str, str]],
        initial: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("SegmentedControl")
        self.setFixedHeight(36)

        self._layout = QHBoxLayout(self)
        self._layout.setContentsMargins(3, 3, 3, 3)
        self._layout.setSpacing(2)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        self._id_to_val: dict[int, str] = {}

        for idx, (value, label) in enumerate(options):
            btn = QPushButton(label)
            btn.setObjectName("SegmentOption")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self._group.addButton(btn, idx)
            self._layout.addWidget(btn, 1)
            self._buttons[value] = btn
            self._id_to_val[idx] = value

        self._group.idClicked.connect(self._on_clicked)
        if initial and initial in self._buttons:
            self.set_value(initial, emit=False)
        elif options:
            self.set_value(options[0][0], emit=False)

    def _on_clicked(self, idx: int) -> None:
        val = self._id_to_val.get(idx, "")
        if val:
            self.value_changed.emit(val)

    def value(self) -> str:
        checked_id = self._group.checkedId()
        return self._id_to_val.get(checked_id, "")

    def set_value(self, value: str, emit: bool = False) -> None:
        btn = self._buttons.get(value)
        if btn is not None:
            btn.setChecked(True)
            if emit:
                self.value_changed.emit(value)

    def set_option_label(self, value: str, label: str) -> None:
        btn = self._buttons.get(value)
        if btn is not None:
            btn.setText(label)


class VUMeterBar(QWidget):
    """Refined Apple-style horizontal audio level meter with smooth gradient, peak hairline, and circular clip LED."""

    def __init__(self, theme: ThemeMode = "dark", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._palette: ThemePalette = get_palette(theme)
        self._rms: float = 0.0
        self._peak: float = 0.0
        self._peak_hold: float = 0.0
        self._peak_hold_ts: float = 0.0
        self._clipping: bool = False
        self._clip_ts: float = 0.0
        self.setFixedHeight(7)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_theme(self, theme: ThemeMode) -> None:
        self._palette = get_palette(theme)
        self.update()

    def set_level(self, rms: float, peak: float, clipping: bool = False) -> None:
        now = time.monotonic()
        self._rms = max(0.0, min(1.0, float(rms)))
        self._peak = max(0.0, min(1.0, float(peak)))

        if self._peak >= self._peak_hold:
            self._peak_hold = self._peak
            self._peak_hold_ts = now
        elif now - self._peak_hold_ts > 0.55:
            self._peak_hold = max(self._peak, self._peak_hold * 0.92)

        if clipping:
            self._clipping = True
            self._clip_ts = now
        elif self._clipping and (now - self._clip_ts > 1.2):
            self._clipping = False

        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        rect = self.rect()
        h = float(rect.height())
        clip_d = h
        gap = 5.0
        meter_w = max(10.0, float(rect.width()) - clip_d - gap)
        radius = h / 2.0

        # Recessed pill track
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self._palette.meter_bg))
        p.drawRoundedRect(QRectF(0.0, 0.0, meter_w, h), radius, radius)

        # Smooth clipped gradient bar
        fill_w = meter_w * self._rms
        if fill_w > 1.0:
            clip_path = QPainterPath()
            clip_path.addRoundedRect(QRectF(0.0, 0.0, meter_w, h), radius, radius)
            p.save()
            p.setClipPath(clip_path)
            grad = QLinearGradient(0.0, 0.0, meter_w, 0.0)
            grad.setColorAt(0.0, QColor(self._palette.meter_low))
            grad.setColorAt(0.70, QColor(self._palette.meter_low))
            grad.setColorAt(0.86, QColor(self._palette.meter_mid))
            grad.setColorAt(1.0, QColor(self._palette.meter_high))
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(0.0, 0.0, fill_w, h), radius, radius)
            p.restore()

        # Delicate peak-hold hairline
        if self._peak_hold > 0.02:
            px = min(meter_w - 2.0, max(1.0, meter_w * self._peak_hold))
            tick_color = QColor(255, 255, 255, 210) if self._palette.mode == "dark" else QColor(29, 29, 31, 165)
            p.setBrush(tick_color)
            p.drawRoundedRect(QRectF(px, 0.5, 1.8, h - 1.0), 0.9, 0.9)

        # Circular clip indicator LED
        led_color = (
            QColor(self._palette.meter_clip)
            if self._clipping
            else QColor(self._palette.meter_bg)
        )
        p.setBrush(led_color)
        p.drawEllipse(QRectF(meter_w + gap, 0.0, clip_d, clip_d))


class _StatusDot(QWidget):
    """Crisp antialiased vector dot for the Apple status capsule."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._color = QColor("#8E8E93")
        self._glow = False
        self.setFixedSize(10, 10)

    def set_color(self, color: str, glow: bool = False) -> None:
        self._color = QColor(color)
        self._glow = glow
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        cx, cy = self.width() / 2.0, self.height() / 2.0
        if self._glow:
            halo = QColor(self._color)
            halo.setAlpha(65)
            p.setBrush(halo)
            p.drawEllipse(QPointF(cx, cy), 4.8, 4.8)
        p.setBrush(self._color)
        p.drawEllipse(QPointF(cx, cy), 3.1, 3.1)


class StatusPill(QFrame):
    """Refined Apple-style status capsule with crisp vector indicator dot."""

    def __init__(
        self, theme: ThemeMode = "dark", ui_lang: str = "en", parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._theme: ThemeMode = theme
        self._ui_lang: str = ui_lang
        self._state: str = "ready"
        self.setFixedHeight(26)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 0, 11, 0)
        lay.setSpacing(6)
        self._dot = _StatusDot(self)
        self._label = QLabel("")
        lay.addWidget(self._dot)
        lay.addWidget(self._label)

        self.set_state("ready", "Ready")

    def set_theme(self, theme: ThemeMode) -> None:
        self._theme = theme
        self._apply_style()

    def set_ui_language(self, ui_lang: str) -> None:
        self._ui_lang = ui_lang
        self.set_state(self._state, self.toolTip())

    def text(self) -> str:
        return self._label.text()

    def set_state(self, state: str, tooltip: str = "") -> None:
        self._state = state
        raw = t(f"status_{state}", self._ui_lang)
        # Strip leading symbol glyphs so the crisp vector dot serves as the indicator
        cleaned = raw.lstrip("●◌❚▲↻■▶ ").strip()
        # Present in clean Apple sentence/title case instead of shouting all-caps
        pretty = cleaned.capitalize() if cleaned.isupper() else cleaned
        self._label.setText(pretty)
        self.setToolTip(tooltip)
        self._apply_style()

    def _apply_style(self) -> None:
        pal = get_palette(self._theme)
        glow = False
        if self._state == "live":
            fg, bg, border, dot = pal.live, pal.live_bg, pal.live_border, pal.live
            glow = True
        elif self._state in ("paused", "connecting", "reconnecting"):
            fg, bg, border, dot = pal.paused, pal.paused_bg, pal.paused_border, pal.paused
        elif self._state == "error":
            fg, bg, border, dot = pal.danger, pal.danger_bg, pal.danger_border, pal.danger
        else:
            fg, bg, border, dot = pal.text_secondary, pal.bg_input, pal.border_subtle, pal.text_muted

        self._dot.set_color(dot, glow=glow)
        self.setStyleSheet(
            f"StatusPill {{ background-color: {bg}; border: 1px solid {border}; border-radius: 13px; }}"
        )
        self._label.setStyleSheet(
            f"color: {fg}; background: transparent; border: none; "
            f"font-size: 11px; font-weight: 600; letter-spacing: 0.2px;"
        )


class BilingualSwitch(QFrame):
    """Apple segmented direction switcher for ANY Language A <-> Language B pair."""

    direction_changed = Signal(str)  # "a_to_b" | "b_to_a"

    def __init__(
        self,
        lang_a: str = "en",
        lang_b: str = "es",
        initial: ActiveDirection = "a_to_b",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("DirectionSwitch")

        layout = QHBoxLayout(self)
        layout.setContentsMargins(3, 3, 3, 3)
        layout.setSpacing(3)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)

        self.btn_a_to_b = QPushButton()
        self.btn_a_to_b.setObjectName("DirectionOption")
        self.btn_a_to_b.setCheckable(True)
        self.btn_a_to_b.setCursor(Qt.CursorShape.PointingHandCursor)

        self.btn_b_to_a = QPushButton()
        self.btn_b_to_a.setObjectName("DirectionOption")
        self.btn_b_to_a.setCheckable(True)
        self.btn_b_to_a.setCursor(Qt.CursorShape.PointingHandCursor)

        self._group.addButton(self.btn_a_to_b, 0)
        self._group.addButton(self.btn_b_to_a, 1)
        layout.addWidget(self.btn_a_to_b, 1)
        layout.addWidget(self.btn_b_to_a, 1)

        self.set_languages(lang_a, lang_b)
        self.set_direction(initial, emit=False)
        self._group.idClicked.connect(self._on_clicked)

    def set_languages(self, lang_a: str, lang_b: str) -> None:
        la = get_language(lang_a)
        lb = get_language(lang_b)
        self.btn_a_to_b.setText(f"{la.badge} → {lb.badge}\n{la.name} to {lb.name}")
        self.btn_b_to_a.setText(f"{lb.badge} → {la.badge}\n{lb.name} to {la.name}")

    def _on_clicked(self, idx: int) -> None:
        direction: ActiveDirection = "a_to_b" if idx == 0 else "b_to_a"
        self.direction_changed.emit(direction)

    def direction(self) -> ActiveDirection:
        return "a_to_b" if self.btn_a_to_b.isChecked() else "b_to_a"

    def set_direction(self, direction: ActiveDirection, emit: bool = False) -> None:
        self.btn_a_to_b.setChecked(direction == "a_to_b")
        self.btn_b_to_a.setChecked(direction == "b_to_a")
        if emit:
            self.direction_changed.emit(direction)


class TranscriptCard(QFrame):
    """Editorial Apple-style transcript card: quiet metadata, refined source quote, and calm legible translation."""

    def __init__(
        self,
        entry: TranscriptEntry,
        font_size: int,
        theme: ThemeMode,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("TranscriptCard")
        self.entry_id = entry.entry_id
        self._theme = theme
        self._font_size = font_size

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 13, 18, 15)
        layout.setSpacing(7)

        meta_row = QHBoxLayout()
        meta_row.setSpacing(8)
        self._badge_label = QLabel(pair_badge(entry.source_code, entry.target_code))
        self._time_label = QLabel(entry.time_str())
        meta_row.addWidget(self._badge_label)
        meta_row.addWidget(self._time_label)
        meta_row.addStretch(1)
        layout.addLayout(meta_row)

        self._source_label = QLabel()
        self._source_label.setWordWrap(True)
        self._source_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self._source_label)

        self._translated_label = QLabel()
        self._translated_label.setWordWrap(True)
        self._translated_label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self._translated_label)

        self.update_entry(entry)
        self.apply_visuals(font_size, theme)

    def update_entry(self, entry: TranscriptEntry) -> None:
        src_b = get_language(entry.source_code).badge
        dst_b = get_language(entry.target_code).badge

        if entry.source_text:
            self._source_label.setText(f"{src_b}  {entry.source_text}")
            self._source_label.setVisible(True)
        else:
            self._source_label.setVisible(False)

        if entry.translated_text:
            self._translated_label.setText(entry.translated_text)
        else:
            self._translated_label.setText("…")
        self._badge_label.setText(f"{src_b} → {dst_b}")

    def apply_visuals(self, font_size: int, theme: ThemeMode) -> None:
        self._font_size = font_size
        self._theme = theme
        pal = get_palette(theme)
        src_size = max(11, font_size - 3)
        self._time_label.setStyleSheet(
            f"color: {pal.text_muted}; "
            f"font-family: 'SF Mono', 'Ubuntu Sans Mono', 'Noto Sans Mono', monospace; "
            f"font-size: 11px; font-weight: 500; background: transparent;"
        )
        self._badge_label.setStyleSheet(
            f"background-color: {pal.accent_soft}; color: {pal.accent}; "
            f"border: none; border-radius: 6px; "
            f"padding: 2px 7px; font-size: 10px; font-weight: 600; letter-spacing: 0.3px;"
        )
        self._source_label.setStyleSheet(
            f"color: {pal.text_muted}; font-size: {src_size}px; font-weight: 400; "
            f"border-left: 2px solid {pal.border}; padding-left: 10px; background: transparent;"
        )
        self._translated_label.setStyleSheet(
            f"color: {pal.text_primary}; font-size: {font_size}px; "
            f"font-weight: 500; background: transparent;"
        )


class TranscriptFeed(QWidget):
    """Unified chronological transcript feed with serene Apple empty state and floating Jump-to-Live capsule."""

    def __init__(
        self,
        font_size: int = 15,
        theme: ThemeMode = "dark",
        ui_lang: str = "en",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._font_size = font_size
        self._theme: ThemeMode = theme
        self._ui_lang = ui_lang
        self._cards: dict[int, TranscriptCard] = {}
        self._auto_scroll = True

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        outer.addWidget(self._scroll)

        self._content = QWidget()
        self._content.setStyleSheet("background: transparent;")
        self._cards_layout = QVBoxLayout(self._content)
        self._cards_layout.setContentsMargins(20, 18, 20, 24)
        self._cards_layout.setSpacing(12)

        # Serene Apple Empty State
        self._empty_box = QWidget()
        self._empty_box.setStyleSheet("background: transparent;")
        eb_lay = QVBoxLayout(self._empty_box)
        eb_lay.setContentsMargins(36, 72, 36, 72)
        eb_lay.setSpacing(12)
        eb_lay.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self._empty_icon = QLabel()
        self._empty_icon.setFixedSize(48, 48)
        self._empty_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        eb_lay.addWidget(self._empty_icon, 0, Qt.AlignmentFlag.AlignCenter)

        self._empty_label = QLabel(t("empty_transcript", ui_lang))
        self._empty_label.setObjectName("MutedLabel")
        self._empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._empty_label.setWordWrap(True)
        self._empty_label.setMaximumWidth(420)
        eb_lay.addWidget(self._empty_label, 0, Qt.AlignmentFlag.AlignCenter)

        self._cards_layout.addWidget(self._empty_box)
        self._cards_layout.addStretch(1)

        self._scroll.setWidget(self._content)

        self._jump_btn = QPushButton(self)
        self._jump_btn.setObjectName("JumpLiveButton")
        self._jump_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self._jump_btn.setVisible(False)
        self._jump_btn.clicked.connect(self.scroll_to_bottom)
        self._apply_empty_and_jump_style()

        vbar = self._scroll.verticalScrollBar()
        vbar.valueChanged.connect(self._on_scroll_changed)
        vbar.rangeChanged.connect(self._on_range_changed)

    def _apply_empty_and_jump_style(self) -> None:
        pal = get_palette(self._theme)
        self._empty_icon.setPixmap(render_svg_pixmap("waveform", pal.accent, size=24))
        self._empty_icon.setStyleSheet(
            f"background-color: {pal.accent_soft}; border-radius: 14px;"
        )
        raw_jump = t("btn_jump_live", self._ui_lang).lstrip("↓ ").strip()
        self._jump_btn.setText(raw_jump)
        self._jump_btn.setIcon(sf_icon("arrow_down", "#FFFFFF", size=14))
        self._jump_btn.setIconSize(QSize(14, 14))
        self._reposition_jump_button()

    def set_ui_language(self, ui_lang: str) -> None:
        self._ui_lang = ui_lang
        self._empty_label.setText(t("empty_transcript", ui_lang))
        self._apply_empty_and_jump_style()

    def _on_scroll_changed(self, value: int) -> None:
        vbar = self._scroll.verticalScrollBar()
        at_bottom = (vbar.maximum() - value) <= 28
        self._auto_scroll = at_bottom
        self._jump_btn.setVisible((not at_bottom) and bool(self._cards))

    def _on_range_changed(self, _min: int, maximum: int) -> None:
        if self._auto_scroll:
            self._scroll.verticalScrollBar().setValue(maximum)

    def resizeEvent(self, event: QResizeEvent) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._reposition_jump_button()

    def _reposition_jump_button(self) -> None:
        self._jump_btn.adjustSize()
        x = self.width() - self._jump_btn.width() - 24
        y = self.height() - self._jump_btn.height() - 18
        self._jump_btn.move(max(12, x), max(12, y))

    def scroll_to_bottom(self) -> None:
        self._auto_scroll = True
        self._jump_btn.setVisible(False)
        vbar = self._scroll.verticalScrollBar()
        vbar.setValue(vbar.maximum())

    def upsert_entry(self, entry: TranscriptEntry) -> None:
        self._empty_box.setVisible(False)
        card = self._cards.get(entry.entry_id)
        if card is None:
            card = TranscriptCard(entry, self._font_size, self._theme, self._content)
            self._cards[entry.entry_id] = card
            insert_idx = max(0, self._cards_layout.count() - 1)
            self._cards_layout.insertWidget(insert_idx, card)
        else:
            card.update_entry(entry)

    def clear_entries(self) -> None:
        for card in self._cards.values():
            self._cards_layout.removeWidget(card)
            card.deleteLater()
        self._cards.clear()
        self._empty_box.setVisible(True)
        self._auto_scroll = True
        self._jump_btn.setVisible(False)

    def set_font_size(self, font_size: int) -> None:
        self._font_size = font_size
        for card in self._cards.values():
            card.apply_visuals(self._font_size, self._theme)

    def set_theme(self, theme: ThemeMode) -> None:
        self._theme = theme
        self._apply_empty_and_jump_style()
        for card in self._cards.values():
            card.apply_visuals(self._font_size, self._theme)
