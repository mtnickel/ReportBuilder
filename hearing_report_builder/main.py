import sys
import os
from pathlib import Path

from PyQt6.QtWidgets import QApplication, QMainWindow, QLabel
from PyQt6.QtCore import Qt

# Ensure the project root is on sys.path so `core.*` imports work
# regardless of how the script is launched.
_PROJECT_ROOT = Path(__file__).resolve().parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from core.config_manager import ConfigManager


class MainWindow(QMainWindow):
    def __init__(self, config: ConfigManager):
        super().__init__()
        clinic_name = config.get("clinic_name", "")
        self.setWindowTitle(f"Hearing Report Builder \u2014 {clinic_name}")
        self.resize(1100, 700)

        label = QLabel("Loading...")
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        label.setStyleSheet("font-size: 24px; color: #555;")
        self.setCentralWidget(label)


def main():
    app = QApplication(sys.argv)

    # Resolve app_data relative to this file, not the cwd.
    app_data_dir = _PROJECT_ROOT / "app_data"
    config = ConfigManager(str(app_data_dir))

    # Startup verification
    print(f"[startup] clinic_name = {config.get('clinic_name')}")

    window = MainWindow(config)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
