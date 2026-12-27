"""Apple Human Interface inspired Dark (macOS Sequoia Pro) and Light QSS themes for LiveBridge."""

from __future__ import annotations

from dataclasses import dataclass

from ..config import ThemeMode
from .icons import qss_glyph_url


@dataclass(frozen=True)
class ThemePalette:
    mode: ThemeMode
    bg_window: str
    bg_sidebar: str
    bg_panel: str
    bg_canvas: str
    bg_card: str
    bg_card_elevated: str
    bg_well: str
    bg_input: str
    bg_hover: str
    bg_pressed: str
    border: str
    border_subtle: str
    text_primary: str
    text_secondary: str
    text_muted: str
    accent: str
    accent_hover: str
    accent_soft: str
    accent_text: str
    live: str
    live_hover: str
    live_bg: str
    live_border: str
    paused: str
    paused_bg: str
    paused_border: str
    danger: str
    danger_hover: str
    danger_bg: str
    danger_border: str
    meter_bg: str
    meter_low: str
    meter_mid: str
    meter_high: str
    meter_clip: str
    segment_active_bg: str
    segment_active_border: str


DARK_PALETTE = ThemePalette(
    mode="dark",
    bg_window="#161618",
    bg_sidebar="#1C1C1E",
    bg_panel="#1C1C1E",
    bg_canvas="#141416",
    bg_card="#242426",
    bg_card_elevated="#1F1F22",
    bg_well="#141416",
    bg_input="#2C2C2E",
    bg_hover="#363638",
    bg_pressed="#424245",
    border="#38383A",
    border_subtle="#2A2A2D",
    text_primary="#F5F5F7",
    text_secondary="#AEAEB2",
    text_muted="#8E8E93",
    accent="#0A84FF",
    accent_hover="#2997FF",
    accent_soft="rgba(10, 132, 255, 0.16)",
    accent_text="#FFFFFF",
    live="#30D158",
    live_hover="#39DC61",
    live_bg="rgba(48, 209, 88, 0.14)",
    live_border="rgba(48, 209, 88, 0.34)",
    paused="#FF9F0A",
    paused_bg="rgba(255, 159, 10, 0.15)",
    paused_border="rgba(255, 159, 10, 0.35)",
    danger="#FF453A",
    danger_hover="#FF5E55",
    danger_bg="rgba(255, 69, 58, 0.14)",
    danger_border="rgba(255, 69, 58, 0.35)",
    meter_bg="#141416",
    meter_low="#30D158",
    meter_mid="#FFD60A",
    meter_high="#FF453A",
    meter_clip="#FF453A",
    segment_active_bg="#3A3A3D",
    segment_active_border="#4B4B4F",
)

LIGHT_PALETTE = ThemePalette(
    mode="light",
    bg_window="#F5F5F7",
    bg_sidebar="#F2F2F7",
    bg_panel="#FBFBFD",
    bg_canvas="#F9F9FB",
    bg_card="#FFFFFF",
    bg_card_elevated="#FFFFFF",
    bg_well="#E5E5EA",
    bg_input="#FFFFFF",
    bg_hover="#EBEBF0",
    bg_pressed="#DFDFE5",
    border="#D1D1D6",
    border_subtle="#E5E5EA",
    text_primary="#1D1D1F",
    text_secondary="#48484A",
    text_muted="#86868B",
    accent="#007AFF",
    accent_hover="#0066D6",
    accent_soft="rgba(0, 122, 255, 0.10)",
    accent_text="#FFFFFF",
    live="#28B44D",
    live_hover="#23A144",
    live_bg="rgba(52, 199, 89, 0.12)",
    live_border="rgba(40, 180, 77, 0.32)",
    paused="#D97706",
    paused_bg="rgba(255, 149, 0, 0.12)",
    paused_border="rgba(217, 119, 6, 0.32)",
    danger="#FF3B30",
    danger_hover="#E32F25",
    danger_bg="rgba(255, 59, 48, 0.10)",
    danger_border="rgba(255, 59, 48, 0.30)",
    meter_bg="#E5E5EA",
    meter_low="#34C759",
    meter_mid="#FFCC00",
    meter_high="#FF3B30",
    meter_clip="#FF3B30",
    segment_active_bg="#FFFFFF",
    segment_active_border="#D1D1D6",
)


def get_palette(theme: ThemeMode) -> ThemePalette:
    return LIGHT_PALETTE if theme == "light" else DARK_PALETTE


def build_stylesheet(theme: ThemeMode) -> str:
    p = get_palette(theme)
    chev_dual = qss_glyph_url("chevron_dual", p.text_muted)
    chev_up = qss_glyph_url("chevron_up", p.text_secondary)
    chev_down = qss_glyph_url("chevron_down", p.text_secondary)
    check_white = qss_glyph_url("checkmark", "#FFFFFF")

    card_border = p.border_subtle if theme == "dark" else "rgba(0, 0, 0, 0.07)"
    ctrl_border = p.border if theme == "dark" else "#D2D2D7"
    toolbar_bg = "#1D1D1F" if theme == "dark" else "#FAFAFC"
    toolbar_btn_hover = "rgba(255, 255, 255, 0.08)" if theme == "dark" else "rgba(0, 0, 0, 0.05)"
    toolbar_btn_pressed = "rgba(255, 255, 255, 0.13)" if theme == "dark" else "rgba(0, 0, 0, 0.09)"
    table_alt = "#202023" if theme == "dark" else "#F9F9FB"
    start_btn_bg = "#28B44D" if theme == "light" else "#2BC452"
    start_btn_hover = "#23A144" if theme == "light" else "#34D05C"

    return f"""
QMainWindow, QDialog, QWizard {{
    background-color: {p.bg_window};
    color: {p.text_primary};
    font-family: "SF Pro Text", "Adwaita Sans", "Inter", "Cantarell", "Segoe UI", "Noto Sans", sans-serif;
    font-size: 13px;
}}

QWidget {{
    color: {p.text_primary};
}}

/* --- Unified macOS Toolbar Header --- */
QFrame#HeaderBar {{
    background-color: {toolbar_bg};
    border-bottom: 1px solid {p.border_subtle};
}}

QFrame#InspectorPane {{
    background-color: {p.bg_sidebar};
    border-right: 1px solid {p.border_subtle};
}}

QFrame#TranscriptContainer {{
    background-color: {p.bg_canvas};
    border: none;
}}

QFrame#TranscriptToolbar {{
    background-color: {toolbar_bg};
    border-bottom: 1px solid {p.border_subtle};
}}

QFrame#TranscriptFooter {{
    background-color: {toolbar_bg};
    border-top: 1px solid {p.border_subtle};
}}

/* --- Inset Grouped Cards (macOS System Settings Style) --- */
QFrame#ControlCard, QFrame#SettingsGroup {{
    background-color: {p.bg_card};
    border: 1px solid {card_border};
    border-radius: 12px;
}}

QFrame#TranscriptCard {{
    background-color: {p.bg_card_elevated};
    border: 1px solid {card_border};
    border-radius: 12px;
}}

QFrame#ErrorBanner {{
    background-color: {p.danger_bg};
    border: 1px solid {p.danger_border};
    border-radius: 10px;
}}

QFrame#UpdateBanner {{
    background-color: {p.accent_soft};
    border: 1px solid {p.accent};
    border-radius: 10px;
}}

/* --- Typography --- */
QLabel#SectionTitle {{
    color: {p.text_muted};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.5px;
}}

QLabel#AppTitle {{
    color: {p.text_primary};
    font-size: 14px;
    font-weight: 600;
    letter-spacing: -0.2px;
}}

QLabel#TimerLabel {{
    color: {p.text_secondary};
    font-family: "SF Mono", "Ubuntu Sans Mono", "Noto Sans Mono", "DejaVu Sans Mono", monospace;
    font-size: 12px;
    font-weight: 500;
    padding: 0px 6px;
    background: transparent;
    border: none;
}}

QLabel#MutedLabel {{
    color: {p.text_muted};
    font-size: 12px;
}}

QLabel#SecondaryLabel {{
    color: {p.text_secondary};
    font-size: 12px;
    font-weight: 500;
}}

QLabel#BadgePill {{
    background-color: {p.accent_soft};
    color: {p.accent};
    font-size: 10px;
    font-weight: 600;
    border-radius: 9px;
    padding: 2px 8px;
}}

/* --- Buttons (Apple Quiet Chrome) --- */
QPushButton {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {ctrl_border};
    border-radius: 8px;
    padding: 5px 12px;
    font-weight: 500;
}}

QPushButton:hover {{
    background-color: {p.bg_hover};
}}

QPushButton:pressed {{
    background-color: {p.bg_pressed};
}}

QPushButton:disabled {{
    color: {p.text_muted};
    background-color: transparent;
    border-color: {p.border_subtle};
}}

/* Borderless macOS Toolbar Action Buttons */
QPushButton#ToolbarButton {{
    background-color: transparent;
    color: {p.text_primary};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 500;
}}

QPushButton#ToolbarButton:hover {{
    background-color: {toolbar_btn_hover};
}}

QPushButton#ToolbarButton:pressed {{
    background-color: {toolbar_btn_pressed};
}}

QPushButton#GhostButton {{
    background-color: transparent;
    color: {p.text_secondary};
    border: none;
    border-radius: 6px;
    padding: 3px 8px;
    font-size: 12px;
    font-weight: 500;
}}

QPushButton#GhostButton:hover {{
    background-color: {toolbar_btn_hover};
    color: {p.text_primary};
}}

QPushButton#GhostButton:pressed {{
    background-color: {toolbar_btn_pressed};
}}

QPushButton#GhostButton:disabled {{
    color: {p.text_muted};
    background-color: transparent;
}}

/* Primary Live Action Buttons */
QPushButton#StartButton {{
    background-color: {start_btn_bg};
    color: #FFFFFF;
    border: none;
    font-size: 13px;
    font-weight: 600;
    padding: 9px 14px;
    border-radius: 9px;
}}

QPushButton#StartButton:hover {{
    background-color: {start_btn_hover};
}}

QPushButton#StopButton {{
    background-color: {p.danger};
    color: #FFFFFF;
    border: none;
    font-size: 13px;
    font-weight: 600;
    padding: 9px 14px;
    border-radius: 9px;
}}

QPushButton#StopButton:hover {{
    background-color: {p.danger_hover};
}}

QPushButton#PauseButton {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {ctrl_border};
    font-size: 13px;
    font-weight: 500;
    padding: 8px 12px;
    border-radius: 9px;
}}

QPushButton#PauseButton:hover {{
    background-color: {p.bg_hover};
}}

QPushButton#PauseButton[paused="true"] {{
    background-color: {p.paused_bg};
    color: {p.paused};
    border: 1px solid {p.paused_border};
    font-weight: 600;
}}

QPushButton#PrimaryButton {{
    background-color: {p.accent};
    color: {p.accent_text};
    border: none;
    border-radius: 8px;
    padding: 7px 16px;
    font-weight: 600;
}}

QPushButton#PrimaryButton:hover {{
    background-color: {p.accent_hover};
}}

QPushButton#IconButton {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {ctrl_border};
    border-radius: 7px;
    padding: 4px 10px;
    font-size: 12px;
    font-weight: 500;
}}

QPushButton#IconButton:hover {{
    background-color: {p.bg_hover};
}}

QPushButton#IconButton:disabled {{
    color: {p.text_muted};
    background-color: transparent;
    border-color: {p.border_subtle};
}}

QPushButton#StepperLeft {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {ctrl_border};
    border-right: none;
    border-top-left-radius: 7px;
    border-bottom-left-radius: 7px;
    border-top-right-radius: 0px;
    border-bottom-right-radius: 0px;
    padding: 3px 9px;
    font-size: 12px;
    font-weight: 500;
}}

QPushButton#StepperRight {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {ctrl_border};
    border-top-left-radius: 0px;
    border-bottom-left-radius: 0px;
    border-top-right-radius: 7px;
    border-bottom-right-radius: 7px;
    padding: 3px 9px;
    font-size: 12px;
    font-weight: 500;
}}

QPushButton#StepperLeft:hover, QPushButton#StepperRight:hover {{
    background-color: {p.bg_hover};
}}

QPushButton#JumpLiveButton {{
    background-color: {p.accent};
    color: {p.accent_text};
    border: none;
    border-radius: 16px;
    padding: 7px 16px;
    font-size: 12px;
    font-weight: 600;
}}

QPushButton#JumpLiveButton:hover {{
    background-color: {p.accent_hover};
}}

/* --- Apple Segmented Controls & Bilingual Switch --- */
QFrame#DirectionSwitch, QFrame#SegmentedControl {{
    background-color: {p.bg_well};
    border: 1px solid {p.border_subtle};
    border-radius: 10px;
}}

QPushButton#DirectionOption {{
    background-color: transparent;
    color: {p.text_secondary};
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 6px 6px;
    font-size: 11px;
    font-weight: 500;
}}

QPushButton#DirectionOption:hover {{
    color: {p.text_primary};
}}

QPushButton#DirectionOption:checked {{
    background-color: {p.accent};
    color: {p.accent_text};
    border: 1px solid transparent;
    font-weight: 600;
}}

QPushButton#SegmentOption {{
    background-color: transparent;
    color: {p.text_secondary};
    border: 1px solid transparent;
    border-radius: 7px;
    padding: 4px 12px;
    min-height: 20px;
    font-size: 12px;
    font-weight: 500;
}}

QPushButton#SegmentOption:hover {{
    color: {p.text_primary};
}}

QPushButton#SegmentOption:checked {{
    background-color: {p.segment_active_bg};
    color: {p.text_primary};
    border: 1px solid {p.segment_active_border};
    font-weight: 600;
}}

/* --- Inputs, Pop-Up Buttons & SpinBoxes --- */
QComboBox, QLineEdit, QPlainTextEdit {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {ctrl_border};
    border-radius: 8px;
    padding: 5px 10px;
    selection-background-color: {p.accent};
    selection-color: {p.accent_text};
}}

QLineEdit {{
    min-height: 20px;
}}

QComboBox {{
    padding-right: 24px;
    min-height: 20px;
}}

QComboBox:hover, QLineEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
    border-color: {p.accent};
}}

QComboBox:disabled {{
    color: {p.text_muted};
    background-color: transparent;
    border-color: {p.border_subtle};
}}

QComboBox::drop-down {{
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 24px;
    border: none;
    background: transparent;
}}

QComboBox::down-arrow {{
    image: url("{chev_dual}");
    width: 11px;
    height: 13px;
}}

QSpinBox, QDoubleSpinBox {{
    background-color: {p.bg_input};
    color: {p.text_primary};
    border: 1px solid {ctrl_border};
    border-radius: 8px;
    padding: 4px 24px 4px 10px;
    min-height: 22px;
    selection-background-color: {p.accent};
}}

QSpinBox::up-button, QDoubleSpinBox::up-button {{
    subcontrol-origin: border;
    subcontrol-position: top right;
    width: 22px;
    border-left: 1px solid {p.border_subtle};
    border-top-right-radius: 8px;
    background: transparent;
}}

QSpinBox::down-button, QDoubleSpinBox::down-button {{
    subcontrol-origin: border;
    subcontrol-position: bottom right;
    width: 22px;
    border-left: 1px solid {p.border_subtle};
    border-bottom-right-radius: 8px;
    background: transparent;
}}

QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{
    background-color: {p.bg_hover};
}}

QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{
    image: url("{chev_up}");
    width: 9px;
    height: 7px;
}}

QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{
    image: url("{chev_down}");
    width: 9px;
    height: 7px;
}}

QComboBox QAbstractItemView {{
    background-color: {p.bg_card};
    color: {p.text_primary};
    border: 1px solid {ctrl_border};
    border-radius: 9px;
    padding: 4px;
    selection-background-color: {p.accent};
    selection-color: {p.accent_text};
    outline: none;
}}

QComboBox QAbstractItemView::item {{
    padding: 5px 8px;
    border-radius: 5px;
}}

/* macOS Sidebar List */
QListWidget {{
    background-color: {p.bg_sidebar};
    color: {p.text_primary};
    border: 1px solid {card_border};
    border-radius: 10px;
    padding: 6px;
    outline: none;
}}

QListWidget::item {{
    padding: 7px 10px;
    border-radius: 7px;
    margin-bottom: 2px;
}}

QListWidget::item:hover {{
    background-color: {toolbar_btn_hover};
}}

QListWidget::item:selected {{
    background-color: {p.accent};
    color: {p.accent_text};
    font-weight: 600;
}}

/* Menus */
QMenu {{
    background-color: {p.bg_card};
    color: {p.text_primary};
    border: 1px solid {ctrl_border};
    border-radius: 10px;
    padding: 5px;
}}

QMenu::item {{
    padding: 6px 14px;
    border-radius: 6px;
}}

QMenu::item:selected {{
    background-color: {p.accent};
    color: {p.accent_text};
}}

/* Standard Checkboxes (with crisp vector checkmark) */
QCheckBox {{
    spacing: 8px;
    color: {p.text_primary};
}}

QCheckBox::indicator {{
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid {ctrl_border};
    background-color: {p.bg_input};
}}

QCheckBox::indicator:checked {{
    border-color: {p.accent};
    background-color: {p.accent};
    image: url("{check_white}");
}}

QFrame#SubtleDivider {{
    background-color: {p.border_subtle};
    max-height: 1px;
    min-height: 1px;
    border: none;
}}

/* Progress Bar (Apple Pill) */
QProgressBar {{
    background-color: {p.bg_well};
    border: none;
    border-radius: 4px;
    text-align: center;
    height: 8px;
}}

QProgressBar::chunk {{
    border-radius: 4px;
    background-color: {p.accent};
}}

/* Tables (Clean Apple Inset Table — no harsh vertical gridlines) */
QTableWidget {{
    background-color: {p.bg_card};
    alternate-background-color: {table_alt};
    color: {p.text_primary};
    gridline-color: transparent;
    border: 1px solid {card_border};
    border-radius: 10px;
    selection-background-color: {p.accent};
    selection-color: {p.accent_text};
    outline: none;
}}

QTableWidget::item {{
    padding: 5px 8px;
    border-bottom: 1px solid {p.border_subtle};
}}

QHeaderView::section {{
    background-color: {toolbar_bg};
    color: {p.text_muted};
    padding: 7px 10px;
    border: none;
    border-bottom: 1px solid {p.border_subtle};
    font-weight: 600;
    font-size: 11px;
}}

QScrollArea {{
    background: transparent;
    border: none;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 7px;
    margin: 4px 2px 4px 0px;
}}

QScrollBar::handle:vertical {{
    background: rgba(142, 142, 147, 0.35);
    border-radius: 3px;
    min-height: 30px;
}}

QScrollBar::handle:vertical:hover {{
    background: rgba(142, 142, 147, 0.58);
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}
"""
