#!/usr/bin/env python3
"""
PISHO STUDIO — UPDATE & ABOUT DIALOGS
Diálogos de Ajuda -> Sobre o Pisho Studio e Ajuda -> Verificar atualizações.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
)

from pishostudio_app.services.updater_service import ReleaseInfo, UpdateCheckResult, UpdaterService
from pishostudio_app.version import APP_NAME, GITHUB_REPO_URL, get_installed_version


class AboutDialog(QDialog):
    """Exibe informações oficiais do aplicativo e a versão instalada (SSOT)."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Sobre o {APP_NAME}")
        self.resize(440, 250)

        lay = QVBoxLayout(self)
        title = QLabel(f"<h2>{APP_NAME}</h2>")
        ver = QLabel(f"<b>Versão instalada:</b> {get_installed_version()}")
        desc = QLabel(
            "Editor de documentos manuscritos com composição raster por glifos reais, "
            "matemática recursiva, modelos Agenda e Caderno Universitário e quebra silábica pt-BR."
        )
        desc.setWordWrap(True)
        repo = QLabel(f'Repositório oficial: <a href="{GITHUB_REPO_URL}">{GITHUB_REPO_URL}</a>')
        repo.setOpenExternalLinks(True)

        lay.addWidget(title)
        lay.addWidget(ver)
        lay.addWidget(desc)
        lay.addWidget(repo)
        lay.addStretch()

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
        btns.accepted.connect(self.accept)
        lay.addWidget(btns)


class UpdateDialog(QDialog):
    """Diálogo interativo de verificação, autorização e download seguro de atualizações."""

    install_authorized = Signal(str)  # caminho do instalador baixado e validado

    def __init__(
        self,
        updater_service: UpdaterService,
        initial_result: Optional[UpdateCheckResult] = None,
        is_busy_fn: Optional[Callable[[], bool]] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle(f"Atualizações — {APP_NAME}")
        self.resize(540, 420)
        self.updater = updater_service
        self._is_busy_fn = is_busy_fn or (lambda: False)
        self._current_release: Optional[ReleaseInfo] = None
        self._downloaded_path: Optional[Path] = None

        lay = QVBoxLayout(self)

        self.lbl_installed = QLabel(f"<b>Versão instalada:</b> {get_installed_version()}")
        self.lbl_status = QLabel("Consultando GitHub Releases...")
        self.lbl_status.setWordWrap(True)
        self.lbl_meta = QLabel("")
        self.lbl_meta.setOpenExternalLinks(True)
        self.lbl_meta.setWordWrap(True)

        self.notes_box = QTextBrowser()
        self.notes_box.setOpenExternalLinks(True)
        self.notes_box.setVisible(False)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setVisible(False)

        lay.addWidget(self.lbl_installed)
        lay.addWidget(self.lbl_status)
        lay.addWidget(self.lbl_meta)
        lay.addWidget(self.notes_box, 1)
        lay.addWidget(self.progress)

        btn_row = QHBoxLayout()
        self.btn_recheck = QPushButton("Verificar novamente")
        self.btn_recheck.clicked.connect(self._start_check)
        self.btn_install = QPushButton("Baixar e Instalar Atualização")
        self.btn_install.setObjectName("primaryBtn")
        self.btn_install.setVisible(False)
        self.btn_install.clicked.connect(self._on_authorize_clicked)
        self.btn_cancel = QPushButton("Fechar")
        self.btn_cancel.clicked.connect(self._on_close_or_cancel)

        btn_row.addWidget(self.btn_recheck)
        btn_row.addStretch()
        btn_row.addWidget(self.btn_install)
        btn_row.addWidget(self.btn_cancel)
        lay.addLayout(btn_row)

        self.updater.check_finished.connect(self._on_check_finished)
        self.updater.download_progress.connect(self._on_download_progress)
        self.updater.download_finished.connect(self._on_download_finished)
        self.updater.download_failed.connect(self._on_download_failed)

        if initial_result is not None:
            self._on_check_finished(initial_result)
        else:
            self._start_check()

    def _start_check(self) -> None:
        self.lbl_status.setText("Verificando novas versões em Pisho777/Studio...")
        self.lbl_meta.setText("")
        self.notes_box.setVisible(False)
        self.btn_install.setVisible(False)
        self.btn_recheck.setEnabled(False)
        self.updater.check_for_updates()

    def _on_check_finished(self, res: UpdateCheckResult) -> None:
        self.btn_recheck.setEnabled(True)
        if res.status == "update_available" and res.release is not None:
            rel = res.release
            self._current_release = rel
            size_mb = f"{rel.installer_size / (1024 * 1024):.1f} MB" if rel.installer_size > 0 else "Tamanho não informado"
            pub = rel.published_at[:10] if rel.published_at else "-"
            self.lbl_status.setText(f"<b>Uma nova versão do {APP_NAME} está disponível: {rel.version}</b>")
            self.lbl_meta.setText(
                f"Publicação: {pub} • Instalador: {size_mb} • "
                f'<a href="{rel.html_url}">Ver Release no GitHub</a>'
            )
            self.notes_box.setMarkdown(rel.body or "_Sem notas adicionais de versão._")
            self.notes_box.setVisible(True)
            self.btn_install.setVisible(True)
            self.btn_install.setEnabled(True)
        elif res.status == "up_to_date":
            self._current_release = None
            self.lbl_status.setText(f"Você já está utilizando a versão mais recente do {APP_NAME}.")
            self.lbl_meta.setText("")
            self.notes_box.setVisible(False)
            self.btn_install.setVisible(False)
        else:
            self._current_release = None
            self.lbl_status.setText(
                f"Não foi possível verificar atualizações no momento.\n({res.error_message})"
            )
            self.btn_install.setVisible(False)

    def _on_authorize_clicked(self) -> None:
        if self._current_release is None:
            return
        if self._is_busy_fn():
            QMessageBox.warning(
                self,
                "Operação em Andamento",
                "Aguarde a conclusão do salvamento ou exportação atual antes de atualizar.",
            )
            return
        self.btn_install.setEnabled(False)
        self.btn_recheck.setEnabled(False)
        self.btn_cancel.setText("Cancelar Download")
        self.progress.setValue(0)
        self.progress.setVisible(True)
        self.lbl_status.setText(f"Baixando {self._current_release.installer_name} e validando SHA-256...")
        if not self.updater.start_download(self._current_release):
            QMessageBox.information(self, "Atualização", "Já existe um download de atualização em andamento.")

    def _on_download_progress(self, received: int, total: int) -> None:
        if total > 0:
            self.progress.setRange(0, 100)
            self.progress.setValue(int(min(100, (received * 100) // total)))
        else:
            self.progress.setRange(0, 0)

    def _on_download_finished(self, path_str: str, sha256: str) -> None:
        self._downloaded_path = Path(path_str)
        self.progress.setRange(0, 100)
        self.progress.setValue(100)
        self.btn_cancel.setText("Fechar")
        self.lbl_status.setText(f"Instalador validado com sucesso (SHA-256: {sha256[:16]}...).")

        ans = QMessageBox.question(
            self,
            "Pronto para Instalar",
            f"O instalador da versão {self._current_release.version if self._current_release else ''} "
            f"foi baixado e verificado com SHA-256.\n\n"
            "O Pisho Studio será fechado agora para aplicar a atualização preservando seus documentos e configurações.\n"
            "Deseja continuar?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self.install_authorized.emit(path_str)
            self.accept()
        else:
            self.btn_install.setEnabled(True)
            self.btn_recheck.setEnabled(True)

    def _on_download_failed(self, err: str) -> None:
        self.progress.setVisible(False)
        self.btn_cancel.setText("Fechar")
        self.btn_recheck.setEnabled(True)
        self.btn_install.setEnabled(self._current_release is not None)
        self.lbl_status.setText(f"Falha na atualização: {err}")
        QMessageBox.warning(self, "Erro na Atualização", f"Não foi possível concluir o download/validação:\n{err}")

    def _on_close_or_cancel(self) -> None:
        if self.updater.is_update_in_progress:
            self.updater.cancel_download()
        self.reject()
