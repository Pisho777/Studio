#!/usr/bin/env python3
"""
PISHO STUDIO — CENTRAL PATH RESOLUTION
Resolução centralizada e portátil de caminhos para desenvolvimento,
PyInstaller (_MEIPASS), registro do Windows e dados do usuário.

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict, Optional

try:
    import winreg
    HAS_WINREG = True
except ImportError:
    HAS_WINREG = False

# ─── Constantes oficiais imutáveis ───
PAGE_W_PX = 2480
PAGE_H_PX = 3507
DPI = 300
MARGIN_LEFT_PX = 295
MARGIN_RIGHT_PX = 177
WRITING_AREA_LEFT = MARGIN_LEFT_PX
WRITING_AREA_RIGHT = PAGE_W_PX - MARGIN_RIGHT_PX
SPEC_WIDTH = 100
SPEC_HEIGHT = 180
SPEC_BASELINE_Y = 119
INK_COLOR = (23, 63, 115)  # #173F73
OPACITY_LEVELS = (0.98, 0.99, 1.00)
DEFAULT_SEED = 42


def is_frozen() -> bool:
    """Retorna True quando executando empacotado pelo PyInstaller."""
    return bool(getattr(sys, "frozen", False))


def get_project_root() -> Path:
    """Retorna a raiz do repositório em desenvolvimento ou pasta do app se frozen."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    # engines/paths.py -> pai de engines/
    return Path(__file__).resolve().parent.parent


def get_bundle_root() -> Path:
    """Retorna o diretório raiz do bundle PyInstaller (_MEIPASS) ou raiz do projeto."""
    if is_frozen() and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return get_project_root()


def get_user_data_dir() -> Path:
    """Retorna o diretório de dados graváveis do usuário."""
    if os.name == "nt":
        base = os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / "PishoStudio"
    return Path.home() / ".config" / "PishoStudio"


def _first_existing(candidates: list[Path]) -> Path:
    """Retorna o primeiro caminho existente da lista ou o último fallback."""
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return candidates[-1]


def get_paper_path() -> Path:
    """Resolve o caminho do papel oficial D_recycled_fibers.png."""
    bundle = get_bundle_root()
    project = get_project_root()
    return _first_existing([
        bundle / "_internal" / "assets" / "paper" / "D_recycled_fibers.png",
        bundle / "assets" / "paper" / "D_recycled_fibers.png",
        project / "assets" / "paper" / "D_recycled_fibers.png",
        project / "assets" / "D_recycled_fibers.png",
        project / "output" / "phase3_3_paper_variants" / "D_recycled_fibers.png",
    ])


def get_baseline_path() -> Path:
    """Resolve o caminho de baseline_positions.json (23 coordenadas reais)."""
    bundle = get_bundle_root()
    project = get_project_root()
    return _first_existing([
        bundle / "_internal" / "assets" / "baselines" / "baseline_positions.json",
        bundle / "assets" / "baselines" / "baseline_positions.json",
        project / "assets" / "baselines" / "baseline_positions.json",
        project / "output" / "phase3_5_2_baseline_calibration" / "baseline_positions.json",
    ])


def get_font_ttf_path() -> Path:
    """Resolve o caminho da fonte oficial de fallback Pisho_Merged.ttf."""
    bundle = get_bundle_root()
    project = get_project_root()
    return _first_existing([
        bundle / "_internal" / "assets" / "fonts" / "Pisho_Merged.ttf",
        bundle / "assets" / "fonts" / "Pisho_Merged.ttf",
        project / "assets" / "fonts" / "Pisho_Merged.ttf",
        project / "Usable" / "Pisho_Merged.ttf",
        project.parent / "Usable" / "Pisho_Merged.ttf",
    ])


def get_table_strokes_dir() -> Path:
    """Resolve o diretório de traços manuscritos para bordas de tabela."""
    bundle = get_bundle_root()
    project = get_project_root()
    return _first_existing([
        bundle / "_internal" / "assets" / "table_strokes",
        bundle / "assets" / "table_strokes",
        project / "assets" / "table_strokes",
    ])


def _is_valid_glyph_override(p: Path) -> bool:
    """Confirma que o caminho possui glifos U+*.png diretamente ou em input/Organizados."""
    if not p.exists() or not p.is_dir():
        return False
    org = p / "input" / "Organizados"
    target = org if org.is_dir() else p
    try:
        return any(target.glob("U+*.png"))
    except OSError:
        return False


def _get_registry_glyph_path() -> Optional[Path]:
    """Lê caminho externo válido da biblioteca configurado no registro."""
    if not HAS_WINREG:
        return None
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\PishoStudio") as key:
            value, _ = winreg.QueryValueEx(key, "GlyphLibraryPath")
            if value:
                p = Path(value)
                if _is_valid_glyph_override(p):
                    return p
    except OSError:
        return None
    return None


def set_registry_glyph_path(path: Optional[Path]) -> None:
    """Grava ou remove o caminho externo da biblioteca no Registro do Windows (HKCU)."""
    if not HAS_WINREG:
        return
    if path is None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\PishoStudio", 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, "GlyphLibraryPath")
        except OSError:
            pass
        return
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\PishoStudio") as key:
        winreg.SetValueEx(key, "GlyphLibraryPath", 0, winreg.REG_SZ, str(Path(path)))


def _get_env_glyph_path() -> Optional[Path]:
    """Lê override explícito de caminho da biblioteca via variável de ambiente."""
    env_val = os.environ.get("PISHO_GLYPH_LIBRARY_PATH")
    if env_val:
        p = Path(env_val)
        if _is_valid_glyph_override(p):
            return p
    return None


def get_glyph_library_dir() -> Path:
    """Retorna o diretório raiz da biblioteca Unicode externa ou empacotada."""
    override = _get_env_glyph_path() or _get_registry_glyph_path()
    if override is not None:
        if override.name.lower() == "organizados" and override.parent.name.lower() == "input":
            return override.parent.parent
        return override

    project_lib = get_project_root() / "glyph_library"
    if project_lib.exists():
        return project_lib
    bundle_lib = get_bundle_root() / "glyph_library"
    if bundle_lib.exists():
        return bundle_lib
    return get_user_data_dir() / "glyph_library"


def get_glyph_organized_dir() -> Path:
    """Retorna a pasta Organizados/ com os PNGs RGBA 100x180."""
    override = _get_env_glyph_path() or _get_registry_glyph_path()
    if override is not None:
        if override.name.lower() == "organizados":
            return override
        candidate = override / "input" / "Organizados"
        if candidate.exists():
            return candidate
        return override
    return get_glyph_library_dir() / "input" / "Organizados"


def get_glyph_manifest_path() -> Path:
    return get_glyph_library_dir() / "manifest.json"


def get_glyph_index_path() -> Path:
    return get_glyph_library_dir() / "index.json"


def get_output_dir() -> Path:
    return get_user_data_dir() / "output"


def get_config_dir() -> Path:
    return get_user_data_dir() / "config"


def get_logs_dir() -> Path:
    return get_user_data_dir() / "logs"


def get_temp_dir() -> Path:
    return get_user_data_dir() / "temp"


def ensure_user_dirs() -> None:
    """Garante que os diretórios de dados do usuário existam."""
    for d in (get_output_dir(), get_config_dir(), get_logs_dir(), get_temp_dir()):
        d.mkdir(parents=True, exist_ok=True)


def validate_critical_paths() -> Dict[str, Dict[str, object]]:
    """Verifica a existência de todos os recursos essenciais do projeto."""
    targets = {
        "paper": get_paper_path(),
        "baselines": get_baseline_path(),
        "font_ttf": get_font_ttf_path(),
        "glyph_organized": get_glyph_organized_dir(),
        "glyph_manifest": get_glyph_manifest_path(),
        "glyph_index": get_glyph_index_path(),
    }
    report: Dict[str, Dict[str, object]] = {}
    for name, path in targets.items():
        exists = path.exists()
        report[name] = {
            "path": str(path),
            "exists": exists,
            "is_file": path.is_file() if exists else False,
            "is_dir": path.is_dir() if exists else False,
        }
    return report
