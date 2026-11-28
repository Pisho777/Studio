"""
PISHO STUDIO — APPLICATION SERVICES
Camada de serviços e integração com Qt (persistência, watcher, cache e threads).
"""

from .document_service import (
    DocumentService,
    DOCUMENT_TEMPLATES,
)
from .library_watcher import LibraryWatcherService
from .preview_render_service import PreviewRenderService
from .settings_service import AppPreferences, SettingsService, configure_logging
from .updater_service import (
    ReleaseInfo,
    UpdateCheckResult,
    UpdaterService,
    launch_controlled_installer,
)

__all__ = [
    "AppPreferences",
    "DOCUMENT_TEMPLATES",
    "DocumentService",
    "LibraryWatcherService",
    "PreviewRenderService",
    "ReleaseInfo",
    "SettingsService",
    "UpdateCheckResult",
    "UpdaterService",
    "configure_logging",
    "launch_controlled_installer",
]
