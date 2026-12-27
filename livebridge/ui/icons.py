"""Crisp SF-Symbols-inspired vector icons and QSS control glyph helpers for LiveBridge."""

from __future__ import annotations

import tempfile
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

# Minimalist SF-Symbols-inspired stroke/fill SVG paths on a 20x20 viewBox.
_ICON_PATHS: dict[str, str] = {
    "play": (
        '<path d="M6.2 4.6c0-.8.86-1.3 1.56-.9l8.2 4.85c.68.4.68 1.38 0 1.78l-8.2 4.85'
        'c-.7.4-1.56-.1-1.56-.9V4.6z" fill="{color}"/>'
    ),
    "stop": (
        '<rect x="5" y="5" width="10" height="10" rx="2.3" fill="{color}"/>'
    ),
    "pause": (
        '<rect x="5.5" y="4.5" width="3.2" height="11" rx="1.4" fill="{color}"/>'
        '<rect x="11.3" y="4.5" width="3.2" height="11" rx="1.4" fill="{color}"/>'
    ),
    "captions": (
        '<rect x="2.5" y="4" width="15" height="12" rx="3" fill="none" stroke="{color}" stroke-width="1.6"/>'
        '<line x1="5.8" y1="8.8" x2="11.2" y2="8.8" stroke="{color}" stroke-width="1.6" stroke-linecap="round"/>'
        '<line x1="13.2" y1="8.8" x2="14.2" y2="8.8" stroke="{color}" stroke-width="1.6" stroke-linecap="round"/>'
        '<line x1="5.8" y1="12" x2="8.2" y2="12" stroke="{color}" stroke-width="1.6" stroke-linecap="round"/>'
        '<line x1="10.2" y1="12" x2="14.2" y2="12" stroke="{color}" stroke-width="1.6" stroke-linecap="round"/>'
    ),
    "usage": (
        '<line x1="5.5" y1="15.5" x2="5.5" y2="10.8" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="10" y1="15.5" x2="10" y2="5.2" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="14.5" y1="15.5" x2="14.5" y2="8.2" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
    ),
    "settings": (
        '<line x1="3.5" y1="6.5" x2="16.5" y2="6.5" stroke="{color}" stroke-width="1.5" stroke-linecap="round"/>'
        '<circle cx="7.5" cy="6.5" r="2.1" fill="{bg}" stroke="{color}" stroke-width="1.6"/>'
        '<line x1="3.5" y1="13.5" x2="16.5" y2="13.5" stroke="{color}" stroke-width="1.5" stroke-linecap="round"/>'
        '<circle cx="12.5" cy="13.5" r="2.1" fill="{bg}" stroke="{color}" stroke-width="1.6"/>'
    ),
    "star": (
        '<path d="M10 3.2l1.95 4.08 4.48.62-3.26 3.14.79 4.46L10 13.38 6.04 15.5l.79-4.46'
        '-3.26-3.14 4.48-.62L10 3.2z" fill="none" stroke="{color}" stroke-width="1.55" stroke-linejoin="round"/>'
    ),
    "swap": (
        '<path d="M4.2 7.4h11.2m-2.8-2.8 2.8 2.8-2.8 2.8" fill="none" stroke="{color}" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M15.8 12.6H4.6m2.8-2.8-2.8 2.8 2.8 2.8" fill="none" stroke="{color}" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "refresh": (
        '<path d="M15.6 10a5.6 5.6 0 1 1-1.45-3.77" fill="none" stroke="{color}" '
        'stroke-width="1.6" stroke-linecap="round"/>'
        '<path d="M15.8 4.2v2.9h-2.9" fill="none" stroke="{color}" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "sound": (
        '<path d="M4 8.2h2.7l3.5-2.9v9.4L6.7 11.8H4a1 1 0 0 1-1-1V9.2a1 1 0 0 1 1-1z" '
        'fill="none" stroke="{color}" stroke-width="1.55" stroke-linejoin="round"/>'
        '<path d="M13 7.6a3.4 3.4 0 0 1 0 4.8" fill="none" stroke="{color}" stroke-width="1.55" stroke-linecap="round"/>'
        '<path d="M15.3 5.7a6.1 6.1 0 0 1 0 8.6" fill="none" stroke="{color}" stroke-width="1.55" stroke-linecap="round"/>'
    ),
    "export": (
        '<path d="M10 12.2V3.8m0 0L7.2 6.6M10 3.8l2.8 2.8" fill="none" stroke="{color}" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M4.5 9.8v4.7a2 2 0 0 0 2 2h7a2 2 0 0 0 2-2V9.8" fill="none" stroke="{color}" '
        'stroke-width="1.6" stroke-linecap="round"/>'
    ),
    "clear": (
        '<path d="M4.5 6.2h11M8 6.2V4.7a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1v1.5" fill="none" '
        'stroke="{color}" stroke-width="1.55" stroke-linecap="round"/>'
        '<path d="M6 6.2l.7 9.1a1.5 1.5 0 0 0 1.5 1.4h3.6a1.5 1.5 0 0 0 1.5-1.4l.7-9.1" '
        'fill="none" stroke="{color}" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "waveform": (
        '<line x1="3.5" y1="8.2" x2="3.5" y2="11.8" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="6.8" y1="5.4" x2="6.8" y2="14.6" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="10" y1="3.4" x2="10" y2="16.6" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="13.2" y1="6.2" x2="13.2" y2="13.8" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
        '<line x1="16.5" y1="8.4" x2="16.5" y2="11.6" stroke="{color}" stroke-width="1.8" stroke-linecap="round"/>'
    ),
    "fullscreen": (
        '<path d="M4 8V4h4M12 4h4v4M16 12v4h-4M8 16H4v-4" fill="none" stroke="{color}" '
        'stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "close": (
        '<path d="M6 6l8 8M14 6l-8 8" fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round"/>'
    ),
    "arrow_down": (
        '<path d="M10 4.5v11m0 0-3.8-3.8M10 15.5l3.8-3.8" fill="none" stroke="{color}" '
        'stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/>'
    ),
    "external": (
        '<path d="M11.5 4.5h4v4M15.5 4.5l-6.5 6.5" fill="none" stroke="{color}" '
        'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/>'
        '<path d="M14 11.2v3.3a1.5 1.5 0 0 1-1.5 1.5h-7A1.5 1.5 0 0 1 4 14.5v-7A1.5 1.5 0 0 1 5.5 6h3.3" '
        'fill="none" stroke="{color}" stroke-width="1.6" stroke-linecap="round"/>'
    ),
}


@lru_cache(maxsize=256)
def render_svg_pixmap(name: str, color: str, size: int = 16, bg: str = "none") -> QPixmap:
    """Render a crisp 2x-DPI vector icon pixmap in memory."""
    body = _ICON_PATHS.get(name, "")
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
        f'{body.format(color=color, bg=bg)}'
        f'</svg>'
    )
    scale = 2
    px = QPixmap(size * scale, size * scale)
    px.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size * scale, size * scale))
    painter.end()
    px.setDevicePixelRatio(float(scale))
    return px


def sf_icon(name: str, color: str, size: int = 16, bg: str = "none") -> QIcon:
    """Return a crisp SF-Symbols-inspired QIcon tinted to `color`."""
    return QIcon(render_svg_pixmap(name, color, size=size, bg=bg))


def load_app_icon_pixmap(size: int = 24) -> QPixmap | None:
    """Render the LiveBridge vector app icon cleanly at 2x DPI."""
    icon_path = Path(__file__).resolve().parents[2] / "assets" / "icon.svg"
    if not icon_path.exists():
        return None
    scale = 2
    px = QPixmap(size * scale, size * scale)
    px.fill(Qt.GlobalColor.transparent)
    renderer = QSvgRenderer(str(icon_path))
    painter = QPainter(px)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size * scale, size * scale))
    painter.end()
    px.setDevicePixelRatio(float(scale))
    return px


def _qss_icon_dir() -> Path:
    d = Path(tempfile.gettempdir()) / "livebridge_qss_icons_v2"
    d.mkdir(parents=True, exist_ok=True)
    return d


@lru_cache(maxsize=32)
def qss_glyph_url(kind: str, color: str) -> str:
    """Materialize a tiny cached SVG glyph for QSS subcontrols (combo chevrons, spin arrows, checkmarks)."""
    safe_color = color.lstrip("#")
    path = _qss_icon_dir() / f"{kind}_{safe_color}.svg"
    if not path.exists():
        if kind == "chevron_dual":
            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="14" viewBox="0 0 12 14">'
                f'<path d="M3.2 5.2 6 2.5l2.8 2.7" fill="none" stroke="{color}" '
                f'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
                f'<path d="M3.2 8.8 6 11.5l2.8-2.7" fill="none" stroke="{color}" '
                f'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
                f'</svg>'
            )
        elif kind == "chevron_up":
            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="8" viewBox="0 0 10 8">'
                f'<path d="M2.2 5.6 5 2.6l2.8 3" fill="none" stroke="{color}" '
                f'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
                f'</svg>'
            )
        elif kind == "chevron_down":
            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="10" height="8" viewBox="0 0 10 8">'
                f'<path d="M2.2 2.4 5 5.4l2.8-3" fill="none" stroke="{color}" '
                f'stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'
                f'</svg>'
            )
        else:  # checkmark
            svg = (
                f'<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
                f'<path d="M2.5 6.3 4.9 8.7 9.5 3.5" fill="none" stroke="{color}" '
                f'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/>'
                f'</svg>'
            )
        path.write_text(svg, encoding="utf-8")
    return path.as_posix()
