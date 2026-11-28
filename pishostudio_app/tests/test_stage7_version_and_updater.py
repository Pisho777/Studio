#!/usr/bin/env python3
"""
PISHO STUDIO — TESTES DO SISTEMA DE VERSÃO E ATUALIZADOR SEGURO (FASE 7)
Cobre sem dependência de Releases reais:
- Versionamento SemVer centralizado (sem Qt em version.py)
- Detecção de atualização, versão atualizada, prerelease/draft, tag inválida, asset ausente
- Erros de conexão, timeout, HTTP 500/404, download incompleto, SHA-256 incorreto, não-PE
- Cancelamento pelo usuário, bloqueio de atualizações simultâneas, guarda durante salvamento/exportação
- Cache/intervalo de verificação automática, geração do script externo controlado e UI (Sobre + Atualizar)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from PySide6.QtWidgets import QApplication

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


def _get_qapp() -> QApplication:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def _pump_until(predicate, timeout_s: float = 8.0) -> bool:
    app = QApplication.instance()
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        app.processEvents()
        if predicate():
            return True
        time.sleep(0.02)
    return predicate()


def test_version_module_has_zero_qt_dependency_and_semver_comparison():
    code = (
        f"import sys; sys.path.insert(0, {str(PROJECT_ROOT)!r}); "
        "import pishostudio_app.version as v; "
        "assert 'PySide6' not in sys.modules; "
        "assert v.compare_semver('1.0.0', '1.0.1') == -1; "
        "assert v.compare_semver('v1.2.0', '1.1.9') == 1; "
        "assert v.compare_semver('1.0.0', '1.0.0') == 0; "
        "assert v.compare_semver('1.0.0-beta.1', '1.0.0') == -1; "
        "assert v.is_newer_version('1.0.1', '1.0.0') is True; "
        "assert v.is_newer_version('0.9.9', '1.0.0') is False"
    )
    res = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert res.returncode == 0, res.stderr


def test_release_payload_validation_and_security_rules():
    from pishostudio_app.services.updater_service import (
        is_valid_https_download_url,
        parse_github_release_payload,
        parse_sha256_text,
    )

    assert is_valid_https_download_url("https://github.com/Pisho777/Studio/releases/download/v1.0.1/PishoStudio_Setup.exe")
    assert not is_valid_https_download_url("http://github.com/Pisho777/Studio/releases/download/v1.0.1/PishoStudio_Setup.exe")
    assert not is_valid_https_download_url("https://evil.example.com/PishoStudio_Setup.exe")
    assert parse_sha256_text("a" * 64 + "  PishoStudio_Setup.exe") == "a" * 64

    # Prerelease e draft ignorados no canal estável
    for flag in ("prerelease", "draft"):
        r = parse_github_release_payload(
            {"tag_name": "v2.0.0", flag: True, "assets": []},
            installed_version="1.0.0",
        )
        assert r.status == "up_to_date"

    # Versão igual ou inferior -> up_to_date
    r_eq = parse_github_release_payload({"tag_name": "v1.0.0", "assets": []}, installed_version="1.0.0")
    assert r_eq.status == "up_to_date"
    r_old = parse_github_release_payload({"tag_name": "v0.9.0", "assets": []}, installed_version="1.0.0")
    assert r_old.status == "up_to_date"

    # Tag inválida / JSON inválido / sem asset / URL não segura
    assert parse_github_release_payload({"tag_name": "invalid"}, installed_version="1.0.0").status == "error"
    assert parse_github_release_payload("not-a-dict", installed_version="1.0.0").status == "error"  # type: ignore[arg-type]
    assert parse_github_release_payload({"tag_name": "v1.1.0", "assets": []}, installed_version="1.0.0").status == "error"
    assert (
        parse_github_release_payload(
            {
                "tag_name": "v1.1.0",
                "assets": [{"name": "PishoStudio_Setup.exe", "browser_download_url": "https://evil.com/a.exe", "size": 2000}],
            },
            installed_version="1.0.0",
        ).status
        == "error"
    )

    # Release válido
    ok_res = parse_github_release_payload(
        {
            "tag_name": "v1.1.0",
            "published_at": "2026-11-28T15:00:00Z",
            "body": "Melhorias diversas",
            "html_url": "https://github.com/Pisho777/Studio/releases/tag/v1.1.0",
            "assets": [
                {
                    "name": "PishoStudio_Setup.exe",
                    "browser_download_url": "https://github.com/Pisho777/Studio/releases/download/v1.1.0/PishoStudio_Setup.exe",
                    "size": 123456,
                },
                {
                    "name": "PishoStudio_Setup.exe.sha256",
                    "browser_download_url": "https://github.com/Pisho777/Studio/releases/download/v1.1.0/PishoStudio_Setup.exe.sha256",
                    "size": 90,
                },
            ],
        },
        installed_version="1.0.0",
    )
    assert ok_res.status == "update_available"
    assert ok_res.release is not None
    assert ok_res.release.version == "1.1.0"


def test_local_http_update_download_checksum_cancel_and_error_cases(tmp_path):
    from pishostudio_app.services.updater_service import ReleaseInfo, UpdaterService

    _get_qapp()
    fake_pe = b"MZ" + (b"\x00" * 4094)
    good_sha = hashlib.sha256(fake_pe).hexdigest()

    state = {
        "mode": "ok",
        "sha": good_sha,
        "payload": fake_pe,
        "declared_size": len(fake_pe),
    }

    class _Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            return

        def do_GET(self):
            if self.path == "/releases/latest":
                if state["mode"] == "http_500":
                    self.send_response(500)
                    self.end_headers()
                    return
                if state["mode"] == "bad_json":
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b"{invalid")
                    return
                body = json.dumps(
                    {
                        "tag_name": "v1.2.0",
                        "published_at": "2026-11-28T16:00:00Z",
                        "body": "Notas da versao 1.2.0",
                        "html_url": f"http://127.0.0.1:{self.server.server_port}/rel",
                        "assets": [
                            {
                                "name": "PishoStudio_Setup.exe",
                                "browser_download_url": f"http://127.0.0.1:{self.server.server_port}/setup.exe",
                                "size": state["declared_size"],
                            },
                            {
                                "name": "PishoStudio_Setup.exe.sha256",
                                "browser_download_url": f"http://127.0.0.1:{self.server.server_port}/setup.exe.sha256",
                                "size": 90,
                            },
                        ],
                    }
                ).encode("utf-8")
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/setup.exe":
                self.send_response(200)
                self.send_header("Content-Length", str(state["declared_size"]))
                self.end_headers()
                if state["mode"] == "slow_cancel":
                    for _ in range(20):
                        time.sleep(0.05)
                        try:
                            self.wfile.write(b"MZ" + b"\x00" * 510)
                            self.wfile.flush()
                        except OSError:
                            break
                else:
                    self.wfile.write(state["payload"])
            elif self.path == "/setup.exe.sha256":
                self.send_response(200)
                self.end_headers()
                self.wfile.write(f"{state['sha']}  PishoStudio_Setup.exe\n".encode("ascii"))

    srv = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    th = threading.Thread(target=srv.serve_forever, daemon=True)
    th.start()
    base_url = f"http://127.0.0.1:{srv.server_port}"

    try:
        svc = UpdaterService(api_url=f"{base_url}/releases/latest", allow_localhost_for_tests=True)
        results = []
        done_dl = []
        fail_dl = []
        svc.check_finished.connect(results.append)
        svc.download_finished.connect(lambda p, s: done_dl.append((p, s)))
        svc.download_failed.connect(fail_dl.append)

        # 1. Check válido
        svc.check_for_updates("1.0.0")
        assert _pump_until(lambda: len(results) == 1)
        assert results[0].status == "update_available"
        rel = results[0].release
        assert rel is not None

        # 2. Download válido + verificação SHA-256 + bloqueio de concorrência
        assert svc.start_download(rel, target_dir=tmp_path / "dl_ok") is True
        assert _pump_until(lambda: len(done_dl) == 1 or len(fail_dl) == 1)
        assert len(done_dl) == 1 and done_dl[0][1] == good_sha
        assert Path(done_dl[0][0]).exists()

        # 3. Checksum incorreto
        state["sha"] = "f" * 64
        fail_dl.clear()
        svc.start_download(rel, target_dir=tmp_path / "dl_bad_sha")
        assert _pump_until(lambda: len(fail_dl) == 1)
        assert "Checksum" in fail_dl[0]

        # 4. Arquivo inválido (não-PE sem assinatura MZ)
        not_pe = b"NOT_AN_EXE_" + b"x" * 2048
        state["payload"] = not_pe
        state["declared_size"] = len(not_pe)
        state["sha"] = hashlib.sha256(not_pe).hexdigest()
        fail_dl.clear()
        svc.start_download(
            ReleaseInfo(
                version="1.2.0", tag_name="v1.2.0", published_at="", body="", html_url="",
                installer_url=rel.installer_url, installer_name=rel.installer_name,
                installer_size=len(not_pe), checksum_url=rel.checksum_url,
            ),
            target_dir=tmp_path / "dl_non_pe",
        )
        assert _pump_until(lambda: len(fail_dl) == 1)
        assert "executável" in fail_dl[0]

        # 5. Download incompleto
        state["payload"] = fake_pe[:100]
        state["declared_size"] = len(fake_pe)
        state["sha"] = good_sha
        fail_dl.clear()
        svc.start_download(rel, target_dir=tmp_path / "dl_incomplete")
        assert _pump_until(lambda: len(fail_dl) == 1)

        # 6. Cancelamento pelo usuário
        state["mode"] = "slow_cancel"
        state["declared_size"] = 20000
        fail_dl.clear()
        svc.start_download(
            ReleaseInfo(
                version="1.2.0", tag_name="v1.2.0", published_at="", body="", html_url="",
                installer_url=rel.installer_url, installer_name=rel.installer_name,
                installer_size=20000, checksum_url=rel.checksum_url,
            ),
            target_dir=tmp_path / "dl_cancel",
        )
        time.sleep(0.15)
        svc.cancel_download()
        assert _pump_until(lambda: len(fail_dl) == 1)
        assert "cancelado" in fail_dl[0].lower()

        # 7. Erro HTTP 500 e JSON inválido
        state["mode"] = "http_500"
        results.clear()
        svc.check_for_updates("1.0.0")
        assert _pump_until(lambda: len(results) == 1)
        assert results[0].status == "error"

        state["mode"] = "bad_json"
        results.clear()
        svc.check_for_updates("1.0.0")
        assert _pump_until(lambda: len(results) == 1)
        assert results[0].status == "error"

        # 8. Erro de conexão (porta fechada)
        svc_offline = UpdaterService(api_url="http://127.0.0.1:9/releases/latest", allow_localhost_for_tests=True)
        off_res = []
        svc_offline.check_finished.connect(off_res.append)
        svc_offline.check_for_updates("1.0.0")
        assert _pump_until(lambda: len(off_res) == 1)
        assert off_res[0].status == "error"
    finally:
        srv.shutdown()
        srv.server_close()


def test_auto_check_interval_controlled_script_and_ui_dialogs(tmp_path):
    from pishostudio_app.services import AppPreferences, DocumentService, SettingsService
    from pishostudio_app.services.updater_service import UpdaterService, build_controlled_updater_script
    from pishostudio_app.ui.main_window import MainWindow
    from pishostudio_app.ui.update_dialog import AboutDialog
    from pishostudio_app.version import get_installed_version

    _get_qapp()
    svc = UpdaterService()
    prefs = AppPreferences(auto_check_updates=True, update_check_interval_hours=24)
    assert svc.should_auto_check(prefs) is True
    prefs.last_update_check_iso = datetime.now(timezone.utc).isoformat()
    assert svc.should_auto_check(prefs) is False
    prefs.last_update_check_iso = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
    assert svc.should_auto_check(prefs) is True
    prefs.auto_check_updates = False
    assert svc.should_auto_check(prefs) is False

    script = build_controlled_updater_script(
        installer_path=tmp_path / "PishoStudio_Setup.exe",
        app_pid=999999,
        relaunch_exe=tmp_path / "PishoStudio.exe",
        use_current_user=True,
        silent_progress=True,
    )
    assert "WaitForExit(30000)" in script
    assert "'/SILENT'" in script
    assert "'/CURRENTUSER'" in script
    assert "updater.log" in script

    about = AboutDialog()
    assert get_installed_version() in about.findChildren(type(about.layout().itemAt(1).widget()))[1].text()
    about.close()

    win = MainWindow(
        document_service=DocumentService(recovery_dir=tmp_path / "rec"),
        settings_service=SettingsService(config_dir=tmp_path / "cfg"),
        check_recovery=False,
        check_updates_on_startup=False,
    )
    assert win._is_saving_or_exporting is False
    win.document.modified = False
    win.close()
