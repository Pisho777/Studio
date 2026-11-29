#!/usr/bin/env python3
"""
PISHO STUDIO — CENTRALIZED VERSIONING (Single Source of Truth)
Fonte oficial da versão instalada, metadados do repositório GitHub e comparação SemVer.

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Tuple

APP_NAME = "Pisho Studio"
APP_VERSION = "1.1.0"
APP_ID = "{A1B2C3D4-E5F6-7890-ABCD-EF1234567890}"
APP_PUBLISHER = "Pisho Studio"

GITHUB_OWNER = "Pisho777"
GITHUB_REPO = "Studio"
GITHUB_REPO_URL = f"https://github.com/{GITHUB_OWNER}/{GITHUB_REPO}"
GITHUB_LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_OWNER}/{GITHUB_REPO}/releases/latest"

INSTALLER_ASSET_NAME = "PishoStudio_Setup.exe"
CHECKSUM_ASSET_NAME = "PishoStudio_Setup.exe.sha256"

_SEMVER_RE = re.compile(r"^\s*[vV]?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.-]+))?(?:\+[0-9A-Za-z.-]+)?\s*$")


@dataclass(frozen=True, order=True)
class SemVer:
    """Versão semântica MAJOR.MINOR.PATCH (com suporte a identificação de prerelease)."""
    major: int
    minor: int
    patch: int
    prerelease: str = ""

    @property
    def is_prerelease(self) -> bool:
        return bool(self.prerelease)

    @property
    def core_tuple(self) -> Tuple[int, int, int]:
        return (self.major, self.minor, self.patch)

    def __str__(self) -> str:
        base = f"{self.major}.{self.minor}.{self.patch}"
        return f"{base}-{self.prerelease}" if self.prerelease else base


def parse_semver(version_str: str) -> SemVer:
    """Analisa uma string de versão (ex: '1.0.0', 'v1.2.3') em `SemVer`."""
    if not isinstance(version_str, str):
        raise ValueError(f"Versão inválida: {version_str!r}")
    m = _SEMVER_RE.match(version_str)
    if not m:
        raise ValueError(f"Formato SemVer inválido: {version_str!r}")
    return SemVer(
        major=int(m.group(1)),
        minor=int(m.group(2)),
        patch=int(m.group(3)),
        prerelease=m.group(4) or "",
    )


def compare_semver(a: str | SemVer, b: str | SemVer) -> int:
    """
    Compara duas versões semânticas.
    Retorna -1 se a < b, 0 se a == b, +1 se a > b.
    Versão estável é maior que prerelease de mesmo (major, minor, patch).
    """
    va = a if isinstance(a, SemVer) else parse_semver(a)
    vb = b if isinstance(b, SemVer) else parse_semver(b)
    if va.core_tuple != vb.core_tuple:
        return -1 if va.core_tuple < vb.core_tuple else 1
    if va.prerelease == vb.prerelease:
        return 0
    if not va.prerelease and vb.prerelease:
        return 1
    if va.prerelease and not vb.prerelease:
        return -1
    return -1 if va.prerelease < vb.prerelease else 1


def is_newer_version(candidate: str | SemVer, current: str | SemVer | None = None) -> bool:
    """Retorna True somente se `candidate` for estritamente maior que `current`."""
    cur = current if current is not None else get_installed_version()
    return compare_semver(candidate, cur) > 0


def get_installed_version() -> str:
    """Função centralizada oficial para consultar a versão instalada do Pisho Studio."""
    return APP_VERSION


def get_installed_semver() -> SemVer:
    """Retorna a versão instalada como `SemVer`."""
    return parse_semver(APP_VERSION)
