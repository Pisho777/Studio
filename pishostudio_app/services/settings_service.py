#!/usr/bin/env python3
"""
PISHO STUDIO — SETTINGS & LOGGING SERVICE
Preferências gerais do aplicativo (QSettings + fallback JSON) e logging rotativo.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import json
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import List, Optional

from PySide6.QtCore import QSettings

from engines.paths import get_config_dir, get_logs_dir


def configure_logging(log_dir: Optional[Path] = None) -> Path:
    target_dir = Path(log_dir) if log_dir else get_logs_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    log_file = target_dir / "pishostudio.log"

    root_logger = logging.getLogger()
    if not any(isinstance(h, RotatingFileHandler) for h in root_logger.handlers):
        root_logger.setLevel(logging.INFO)
        formatter = logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        file_handler = RotatingFileHandler(
            log_file, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
        )
        file_handler.setFormatter(formatter)
        root_logger.addHandler(file_handler)
    return log_file


@dataclass
class AppPreferences:
    theme: str = "light"  # "light" | "dark"
    preview_zoom: float = 0.35
    preview_fit_width: bool = True
    preview_high_quality: bool = False  # False = rápido (tinta leve), True = tinta + naturalização completa
    auto_update_preview: bool = True
    last_directory: str = str(Path.home())
    recent_files: List[str] = field(default_factory=list)
    splitter_sizes: List[int] = field(default_factory=lambda: [560, 740])
    window_width: int = 1380
    window_height: int = 860
    auto_check_updates: bool = True
    update_check_interval_hours: int = 24
    last_update_check_iso: str = ""
    last_known_latest_version: str = ""


class SettingsService:
    """Persistência segura de preferências gerais do usuário."""

    MAX_RECENT = 10

    def __init__(self, config_dir: Optional[Path] = None):
        self.config_dir = Path(config_dir) if config_dir else get_config_dir()
        self.config_dir.mkdir(parents=True, exist_ok=True)
        self.json_path = self.config_dir / "app_preferences.json"
        self._qt = QSettings("PishoStudio", "PishoStudioV2")

    def load(self) -> AppPreferences:
        if self.json_path.exists():
            try:
                data = json.loads(self.json_path.read_text(encoding="utf-8"))
                filtered = {k: v for k, v in data.items() if k in AppPreferences.__dataclass_fields__}
                return AppPreferences(**filtered)
            except Exception:
                pass
        return AppPreferences()

    def save(self, prefs: AppPreferences) -> None:
        data = asdict(prefs)
        self.json_path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        self._qt.setValue("theme", prefs.theme)
        self._qt.setValue("last_directory", prefs.last_directory)
        self._qt.sync()

    def add_recent_file(self, prefs: AppPreferences, path: Path) -> AppPreferences:
        resolved = str(Path(path))
        recents = [p for p in prefs.recent_files if p != resolved]
        recents.insert(0, resolved)
        prefs.recent_files = recents[: self.MAX_RECENT]
        prefs.last_directory = str(Path(path).parent)
        self.save(prefs)
        return prefs
