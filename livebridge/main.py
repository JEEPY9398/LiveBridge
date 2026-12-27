"""Application entry point for LiveBridge."""

from __future__ import annotations

import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from . import APP_ID, APP_NAME
from .config import AppConfig
from .diagnostics import configure_logging
from .profiles import ProfileStore
from .secrets import SecretStore
from .ui.main_window import MainWindow


def main() -> int:
    configure_logging()
    app = QApplication(sys.argv)
    app.setStyle("Fusion")
    app.setApplicationName(APP_NAME)
    app.setOrganizationName("LiveBridge")
    app.setDesktopFileName(APP_ID)

    secrets = SecretStore()
    profiles = ProfileStore()
    config = AppConfig.load(secrets=secrets, profiles=profiles)

    window = MainWindow(config=config, secrets=secrets, profiles=profiles)
    window.show()

    if not config.first_run_completed:
        QTimer.singleShot(200, window.run_first_run_wizard)
    else:
        QTimer.singleShot(1200, window.start_background_update_check)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
