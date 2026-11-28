#!/usr/bin/env python3
"""
PISHO STUDIO — SECURE GITHUB RELEASE UPDATER SERVICE
Verifica novas versões estáveis em `Pisho777/Studio`, baixa o instalador oficial
mediante autorização explícita, valida origem HTTPS + tamanho + SHA-256 e inicia
o processo externo controlado de atualização após o encerramento do aplicativo.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import ssl
import subprocess
import tempfile
import threading
from typing import Callable, Optional, Tuple
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal

from engines.paths import get_logs_dir, get_temp_dir, is_frozen
from pishostudio_app.services.settings_service import AppPreferences
from pishostudio_app.version import (
    APP_NAME,
    CHECKSUM_ASSET_NAME,
    GITHUB_LATEST_RELEASE_API,
    INSTALLER_ASSET_NAME,
    compare_semver,
    get_installed_version,
    is_newer_version,
    parse_semver,
)

logger = logging.getLogger(__name__)

_ALLOWED_DOWNLOAD_HOSTS = {
    "github.com",
    "objects.githubusercontent.com",
    "release-assets.githubusercontent.com",
    "codeload.github.com",
}

_SHA256_HEX_RE = re.compile(r"\b([0-9a-fA-F]{64})\b")


@dataclass(frozen=True)
class ReleaseInfo:
    """Metadados validados de um GitHub Release estável."""
    version: str
    tag_name: str
    published_at: str
    body: str
    html_url: str
    installer_url: str
    installer_name: str
    installer_size: int
    checksum_url: str = ""
    sha256_expected: str = ""
    is_prerelease: bool = False
    is_draft: bool = False


@dataclass(frozen=True)
class UpdateCheckResult:
    """Resultado de uma verificação de atualização."""
    status: str  # "up_to_date" | "update_available" | "error" | "skipped"
    installed_version: str
    release: Optional[ReleaseInfo] = None
    error_message: str = ""


def is_valid_https_download_url(url: str, allow_localhost_for_tests: bool = False) -> bool:
    """Valida que a URL usa HTTPS e pertence a um host oficial do GitHub."""
    if not url or not isinstance(url, str):
        return False
    parsed = urlparse(url.strip())
    host = (parsed.hostname or "").lower()
    if allow_localhost_for_tests and host in ("127.0.0.1", "localhost") and parsed.scheme in ("http", "https"):
        return True
    if parsed.scheme != "https":
        return False
    return host in _ALLOWED_DOWNLOAD_HOSTS or host.endswith(".githubusercontent.com")


def parse_sha256_text(text: str) -> str:
    """Extrai o primeiro hash SHA-256 válido (64 dígitos hex) de um arquivo .sha256."""
    if not text:
        return ""
    m = _SHA256_HEX_RE.search(text.strip())
    return m.group(1).lower() if m else ""


def parse_github_release_payload(
    data: dict,
    installed_version: Optional[str] = None,
    allow_localhost_for_tests: bool = False,
) -> UpdateCheckResult:
    """
    Analisa o JSON de `/releases/latest` com validação estrita de canal estável,
    SemVer, URLs seguras e presença de asset oficial.
    """
    cur_ver = installed_version or get_installed_version()
    if not isinstance(data, dict):
        return UpdateCheckResult("error", cur_ver, error_message="Resposta da API em formato inválido.")

    if bool(data.get("draft")) or bool(data.get("prerelease")):
        return UpdateCheckResult("up_to_date", cur_ver, error_message="Apenas versões estáveis são aceitas.")

    tag_name = str(data.get("tag_name") or "").strip()
    if not tag_name:
        return UpdateCheckResult("error", cur_ver, error_message="Release sem tag de versão.")

    try:
        rel_sv = parse_semver(tag_name)
    except ValueError as exc:
        return UpdateCheckResult("error", cur_ver, error_message=f"Versão de release inválida: {exc}")

    if rel_sv.is_prerelease:
        return UpdateCheckResult("up_to_date", cur_ver)

    if not is_newer_version(rel_sv, cur_ver):
        return UpdateCheckResult("up_to_date", cur_ver)

    assets = data.get("assets") or []
    installer_asset = None
    checksum_asset = None
    for asset in assets:
        if not isinstance(asset, dict):
            continue
        name = str(asset.get("name") or "")
        if name == INSTALLER_ASSET_NAME:
            installer_asset = asset
        elif name == CHECKSUM_ASSET_NAME:
            checksum_asset = asset

    if installer_asset is None:
        return UpdateCheckResult(
            "error",
            cur_ver,
            error_message=f"Release {tag_name} não contém o instalador oficial {INSTALLER_ASSET_NAME}.",
        )

    inst_url = str(installer_asset.get("browser_download_url") or "").strip()
    if not is_valid_https_download_url(inst_url, allow_localhost_for_tests=allow_localhost_for_tests):
        return UpdateCheckResult(
            "error",
            cur_ver,
            error_message="URL do instalador rejeitada pela validação de segurança HTTPS.",
        )

    chk_url = str(checksum_asset.get("browser_download_url") or "").strip() if checksum_asset else ""
    if chk_url and not is_valid_https_download_url(chk_url, allow_localhost_for_tests=allow_localhost_for_tests):
        chk_url = ""

    body_text = str(data.get("body") or "")
    inline_sha = ""
    if not chk_url:
        m_body = re.search(r"sha256[:\s]+([0-9a-fA-F]{64})", body_text, re.IGNORECASE)
        if m_body:
            inline_sha = m_body.group(1).lower()

    rel = ReleaseInfo(
        version=str(rel_sv),
        tag_name=tag_name,
        published_at=str(data.get("published_at") or ""),
        body=body_text,
        html_url=str(data.get("html_url") or ""),
        installer_url=inst_url,
        installer_name=INSTALLER_ASSET_NAME,
        installer_size=int(installer_asset.get("size") or 0),
        checksum_url=chk_url,
        sha256_expected=inline_sha,
        is_prerelease=False,
        is_draft=False,
    )
    return UpdateCheckResult("update_available", cur_ver, release=rel)


def verify_authenticode_ready(installer_path: Path) -> Tuple[bool, str]:
    """
    Hook preparatório para verificação de assinatura Authenticode no Windows.
    Valida cabeçalho PE ('MZ') obrigatório e informa status da assinatura digital.
    """
    if not installer_path.exists() or installer_path.stat().st_size < 1024:
        return False, "Arquivo inexistente ou muito pequeno."
    if installer_path.read_bytes()[:2] != b"MZ":
        return False, "Arquivo não é um executável Windows válido (assinatura MZ ausente)."
    return True, "PE válido (assinatura Authenticode opcional não exigida nesta build)."


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1024 * 128)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest().lower()


def _http_get_bytes(url: str, timeout_s: float = 12.0, headers: Optional[dict] = None) -> bytes:
    req = Request(
        url,
        headers={
            "User-Agent": f"PishoStudio/{get_installed_version()}",
            "Accept": "application/vnd.github+json",
            **(headers or {}),
        },
    )
    ctx = ssl.create_default_context()
    with urlopen(req, timeout=timeout_s, context=ctx) as resp:
        status = getattr(resp, "status", 200)
        if status < 200 or status >= 300:
            raise HTTPError(url, status, f"HTTP {status}", resp.headers, None)
        return resp.read()


class _UpdaterSignals(QObject):
    check_finished = Signal(object)             # UpdateCheckResult
    download_progress = Signal(int, int)        # downloaded_bytes, total_bytes
    download_finished = Signal(str, str)        # installer_path, sha256
    download_failed = Signal(str)               # error_message


class _CheckUpdateTask(QRunnable):
    def __init__(
        self,
        api_url: str,
        installed_version: str,
        allow_localhost: bool,
        signals: _UpdaterSignals,
    ):
        super().__init__()
        self.setAutoDelete(True)
        self.api_url = api_url
        self.installed_version = installed_version
        self.allow_localhost = allow_localhost
        self.signals = signals

    def run(self) -> None:
        try:
            raw = _http_get_bytes(self.api_url, timeout_s=10.0)
            data = json.loads(raw.decode("utf-8"))
            res = parse_github_release_payload(
                data,
                installed_version=self.installed_version,
                allow_localhost_for_tests=self.allow_localhost,
            )
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
            res = UpdateCheckResult("error", self.installed_version, error_message=str(exc))
        except Exception as exc:
            logger.exception("Falha inesperada ao verificar atualizações")
            res = UpdateCheckResult("error", self.installed_version, error_message=str(exc))
        try:
            self.signals.check_finished.emit(res)
        except RuntimeError:
            pass


class _DownloadInstallerTask(QRunnable):
    def __init__(
        self,
        release: ReleaseInfo,
        target_dir: Path,
        cancel_event: threading.Event,
        allow_localhost: bool,
        signals: _UpdaterSignals,
        on_done_cb: Callable[[], None],
    ):
        super().__init__()
        self.setAutoDelete(True)
        self.release = release
        self.target_dir = target_dir
        self.cancel_event = cancel_event
        self.allow_localhost = allow_localhost
        self.signals = signals
        self.on_done_cb = on_done_cb

    def run(self) -> None:
        part_path = self.target_dir / f"{self.release.installer_name}.part"
        final_path = self.target_dir / f"{self.release.version}_{self.release.installer_name}"
        try:
            if not is_valid_https_download_url(self.release.installer_url, allow_localhost_for_tests=self.allow_localhost):
                raise ValueError("URL de download não autorizada.")

            expected_sha = self.release.sha256_expected
            if self.release.checksum_url:
                chk_raw = _http_get_bytes(self.release.checksum_url, timeout_s=15.0).decode("utf-8", errors="replace")
                parsed = parse_sha256_text(chk_raw)
                if parsed:
                    expected_sha = parsed

            if not expected_sha:
                raise ValueError("Checksum SHA-256 ausente no Release oficial; execução bloqueada por segurança.")

            self.target_dir.mkdir(parents=True, exist_ok=True)
            if part_path.exists():
                part_path.unlink()

            req = Request(
                self.release.installer_url,
                headers={"User-Agent": f"PishoStudio/{get_installed_version()}"},
            )
            ctx = ssl.create_default_context()
            with urlopen(req, timeout=30.0, context=ctx) as resp:
                total = int(resp.headers.get("Content-Length") or self.release.installer_size or 0)
                downloaded = 0
                hasher = hashlib.sha256()
                with open(part_path, "wb") as out:
                    while True:
                        if self.cancel_event.is_set():
                            raise InterruptedError("Download cancelado pelo usuário.")
                        chunk = resp.read(65536)
                        if not chunk:
                            break
                        out.write(chunk)
                        hasher.update(chunk)
                        downloaded += len(chunk)
                        try:
                            self.signals.download_progress.emit(downloaded, total)
                        except RuntimeError:
                            pass

            if self.release.installer_size > 0 and downloaded != self.release.installer_size:
                raise IOError(
                    f"Download incompleto: {downloaded} bytes recebidos, esperado {self.release.installer_size}."
                )

            actual_sha = hasher.hexdigest().lower()
            if actual_sha != expected_sha.lower():
                raise ValueError(
                    f"Checksum SHA-256 inválido (esperado {expected_sha[:12]}..., obtido {actual_sha[:12]}...)."
                )

            ok_pe, pe_msg = verify_authenticode_ready(part_path)
            if not ok_pe:
                raise ValueError(pe_msg)

            if final_path.exists():
                final_path.unlink()
            part_path.replace(final_path)
            try:
                self.signals.download_finished.emit(str(final_path), actual_sha)
            except RuntimeError:
                pass
        except Exception as exc:
            if part_path.exists():
                try:
                    part_path.unlink()
                except OSError:
                    pass
            try:
                self.signals.download_failed.emit(str(exc))
            except RuntimeError:
                pass
        finally:
            self.on_done_cb()


def build_controlled_updater_script(
    installer_path: Path,
    app_pid: int,
    relaunch_exe: Optional[Path] = None,
    use_current_user: bool = True,
    silent_progress: bool = True,
) -> str:
    """
    Gera script PowerShell externo que aguarda o encerramento efetivo do processo
    do Pisho Studio, executa o instalador oficial, preserva logs e trata falhas.
    """
    log_path = get_logs_dir() / "updater.log"
    inst_str = str(installer_path).replace("'", "''")
    log_str = str(log_path).replace("'", "''")
    relaunch_str = str(relaunch_exe).replace("'", "''") if relaunch_exe else ""

    args_list = ["'/SP-'"]
    if silent_progress:
        args_list.append("'/SILENT'")
    args_list.append("'/NORESTART'")
    if use_current_user:
        args_list.append("'/CURRENTUSER'")
    args_ps = ", ".join(args_list)

    return f"""$ErrorActionPreference = 'Continue'
$logFile = '{log_str}'
$installer = '{inst_str}'
$relaunch = '{relaunch_str}'
New-Item -ItemType Directory -Force -Path (Split-Path $logFile) | Out-Null
Add-Content -Path $logFile -Value "$(Get-Date -Format o) [INFO] Aguardando encerramento do PID {app_pid}..."
try {{
    $proc = Get-Process -Id {app_pid} -ErrorAction SilentlyContinue
    if ($proc) {{ $proc.WaitForExit(30000) | Out-Null }}
}} catch {{}}
Start-Sleep -Milliseconds 400
Add-Content -Path $logFile -Value "$(Get-Date -Format o) [INFO] Iniciando instalador: $installer"
$p = Start-Process -FilePath $installer -ArgumentList @({args_ps}) -Wait -PassThru
Add-Content -Path $logFile -Value "$(Get-Date -Format o) [INFO] Codigo de saida do instalador: $($p.ExitCode)"
if ($p.ExitCode -eq 0) {{
    if ($relaunch -and (Test-Path $relaunch)) {{
        Start-Process -FilePath $relaunch
    }}
}} else {{
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show("A atualizacao falhou (codigo $($p.ExitCode)). O instalador foi mantido em:`n$installer`n`nLog: $logFile", "Pisho Studio - Atualizacao", 'OK', 'Error') | Out-Null
}}
"""


def launch_controlled_installer(
    installer_path: Path,
    app_pid: Optional[int] = None,
    relaunch_exe: Optional[Path] = None,
    install_dir: Optional[Path] = None,
    silent_progress: bool = True,
) -> Path:
    """
    Inicia o atualizador externo controlado em processo destacado e retorna
    o caminho do script gerado.
    """
    pid = os.getpid() if app_pid is None else int(app_pid)
    resolved_dir = install_dir or (Path(os.sys.executable).resolve().parent if is_frozen() else None)
    use_current_user = True
    if resolved_dir is not None:
        s_dir = str(resolved_dir).lower()
        if "\\program files\\" in s_dir or "\\program files (x86)\\" in s_dir:
            use_current_user = False

    script_text = build_controlled_updater_script(
        installer_path=installer_path,
        app_pid=pid,
        relaunch_exe=relaunch_exe,
        use_current_user=use_current_user,
        silent_progress=silent_progress,
    )
    script_path = Path(tempfile.gettempdir()) / f"pisho_updater_{pid}.ps1"
    script_path.write_text(script_text, encoding="utf-8")

    creation_flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-WindowStyle",
            "Hidden",
            "-File",
            str(script_path),
        ],
        creationflags=creation_flags,
        close_fds=True,
    )
    return script_path


class UpdaterService(QObject):
    """Serviço Qt para verificação e download seguro de atualizações do Pisho Studio."""

    check_finished = Signal(object)             # UpdateCheckResult
    download_progress = Signal(int, int)
    download_finished = Signal(str, str)        # path, sha256
    download_failed = Signal(str)

    def __init__(
        self,
        api_url: str = GITHUB_LATEST_RELEASE_API,
        allow_localhost_for_tests: bool = False,
        parent: Optional[QObject] = None,
    ):
        super().__init__(parent)
        self.api_url = api_url
        self.allow_localhost_for_tests = allow_localhost_for_tests
        self.pool = QThreadPool.globalInstance()
        self._lock = threading.Lock()
        self._update_in_progress = False
        self._cancel_event = threading.Event()

        self._signals = _UpdaterSignals()
        self._signals.check_finished.connect(self.check_finished)
        self._signals.download_progress.connect(self.download_progress)
        self._signals.download_finished.connect(self.download_finished)
        self._signals.download_failed.connect(self.download_failed)

    @property
    def is_update_in_progress(self) -> bool:
        with self._lock:
            return self._update_in_progress

    def should_auto_check(self, prefs: AppPreferences) -> bool:
        if not prefs.auto_check_updates:
            return False
        if not prefs.last_update_check_iso:
            return True
        try:
            last_dt = datetime.fromisoformat(prefs.last_update_check_iso)
            if last_dt.tzinfo is None:
                last_dt = last_dt.replace(tzinfo=timezone.utc)
            elapsed_h = (datetime.now(timezone.utc) - last_dt).total_seconds() / 3600.0
            return elapsed_h >= max(1, int(prefs.update_check_interval_hours))
        except Exception:
            return True

    def check_for_updates(self, installed_version: Optional[str] = None) -> None:
        cur_ver = installed_version or get_installed_version()
        task = _CheckUpdateTask(
            api_url=self.api_url,
            installed_version=cur_ver,
            allow_localhost=self.allow_localhost_for_tests,
            signals=self._signals,
        )
        self.pool.start(task)

    def start_download(self, release: ReleaseInfo, target_dir: Optional[Path] = None) -> bool:
        with self._lock:
            if self._update_in_progress:
                return False
            self._update_in_progress = True
            self._cancel_event.clear()

        dest = Path(target_dir) if target_dir else (get_temp_dir() / "updates")

        def _clear_flag() -> None:
            with self._lock:
                self._update_in_progress = False

        task = _DownloadInstallerTask(
            release=release,
            target_dir=dest,
            cancel_event=self._cancel_event,
            allow_localhost=self.allow_localhost_for_tests,
            signals=self._signals,
            on_done_cb=_clear_flag,
        )
        self.pool.start(task)
        return True

    def cancel_download(self) -> None:
        self._cancel_event.set()
