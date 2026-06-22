#!/usr/bin/env python3
"""AutoResearch — Multi-Agent Intelligent Collaboration Workflow Orchestration System."""

import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont

from gui.main_window import MainWindow
from utils.logger import setup_logger

logger = setup_logger("AutoResearch")


def main():
    logger.info("Starting AutoResearch Agent System...")
    app = QApplication(sys.argv)
    app.setApplicationName("AutoResearch")
    app.setFont(QFont("Segoe UI", 9))

    # Force import of all agent implementations to trigger @register decorators
    import core.agents.implementations  # noqa: F401

    window = MainWindow()
    window.show()

    logger.info("Application ready.")
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
