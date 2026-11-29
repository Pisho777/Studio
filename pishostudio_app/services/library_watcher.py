#!/usr/bin/env python3
"""
PISHO STUDIO — LIBRARY WATCHER SERVICE
Monitora glyph_library/input/Organizados/ via QFileSystemWatcher com debounce
e atualiza o GlyphStore sem duplicar arquivos.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer, Signal

from engines.glyph_store import GlyphStore


class LibraryWatcherService(QObject):
    """Ponte Qt sobre o GlyphStore puro para hot-reload da biblioteca Unicode."""

    library_reloaded = Signal(dict)  # coverage report

    def __init__(self, glyph_store: Optional[GlyphStore] = None, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.glyph_store = glyph_store or GlyphStore()
        self._watcher = QFileSystemWatcher(self)
        self._debounce = QTimer(self)
        self._debounce.setSingleShot(True)
        self._debounce.setInterval(450)
        self._debounce.timeout.connect(self.reload_now)

        org_dir = self.glyph_store.organized_dir
        if org_dir.exists():
            self._watcher.addPath(str(org_dir))
        self._watcher.directoryChanged.connect(self._on_dir_changed)

    def update_watched_path(self) -> None:
        existing = self._watcher.directories()
        if existing:
            self._watcher.removePaths(existing)
        org_dir = self.glyph_store.organized_dir
        if org_dir.exists():
            self._watcher.addPath(str(org_dir))

    def _on_dir_changed(self, _path: str) -> None:
        self._debounce.start()

    def reload_now(self) -> dict:
        self.glyph_store.reload()
        report = self.glyph_store.get_coverage_report()
        self.library_reloaded.emit(report)
        return report
