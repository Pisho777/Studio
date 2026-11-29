#!/usr/bin/env python3
"""
PISHO STUDIO — MAIN WINDOW
Interface principal profissional lado a lado:
Painel esquerdo (Editor familiar) + Painel direito (Preview manuscrito em tempo real).
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
import os
import sys
from pathlib import Path
from typing import Optional

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QCloseEvent, QIcon, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QProgressDialog,
    QPushButton,
    QSpinBox,
    QSplitter,
    QStatusBar,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from engines.exporters import ExportResult
from engines.glyph_store import GlyphStore
from engines.page_pipeline import PageRenderPipeline
from engines.paper_naturalization import PaperNaturalizationEngine
from engines.paths import get_bundle_root, get_project_root
from engines.raster_composer import CompositionStats, RasterComposer
from pishostudio_app.domain import (
    Document,
    DocumentPlan,
    DocumentPlanner,
    LogicalPosition,
    analyze_selection_for_conversion,
    detect_table_from_text,
)
from pishostudio_app.services import (
    DOCUMENT_TEMPLATES,
    DocumentService,
    LibraryWatcherService,
    PreviewRenderService,
    SettingsService,
    UpdateCheckResult,
    UpdaterService,
    launch_controlled_installer,
)
from pishostudio_app.ui.editor_panel import COLUMN_BREAK_TOKEN, COLUMNS_END_TOKEN, EditorPanel
from pishostudio_app.ui.format_dialogs import ColumnsRegionDialog, ConvertExpressionDialog
from pishostudio_app.ui.library_dialog import LibraryDialog
from pishostudio_app.ui.math_dialogs import MathInsertDialog
from pishostudio_app.ui.preview_panel import PreviewPanel
from pishostudio_app.ui.settings_dialog import SettingsDialog
from pishostudio_app.ui.theme import get_stylesheet
from pishostudio_app.ui.update_dialog import AboutDialog, UpdateDialog

logger = logging.getLogger(__name__)


def _resolve_app_icon() -> Optional[QIcon]:
    for cand in (
        get_bundle_root() / "_internal" / "assets" / "icons" / "icon.ico",
        get_bundle_root() / "assets" / "icons" / "icon.ico",
        get_project_root() / "assets" / "icon.ico",
    ):
        if cand.exists():
            return QIcon(str(cand))
    return None


class MainWindow(QMainWindow):
    """Janela principal do Pisho Studio."""

    def __init__(
        self,
        document_service: Optional[DocumentService] = None,
        settings_service: Optional[SettingsService] = None,
        glyph_store: Optional[GlyphStore] = None,
        paper_engine: Optional[PaperNaturalizationEngine] = None,
        updater_service: Optional[UpdaterService] = None,
        check_recovery: bool = True,
        check_updates_on_startup: bool = True,
        parent=None,
    ):
        super().__init__(parent)
        self.doc_service = document_service or DocumentService()
        self.settings_service = settings_service or SettingsService()
        self.prefs = self.settings_service.load()

        # Núcleo compartilhado
        self.glyph_store = glyph_store or GlyphStore()
        self.paper_engine = paper_engine or PaperNaturalizationEngine()
        self.planner = DocumentPlanner(glyph_store=self.glyph_store)
        self.composer = RasterComposer(glyph_store=self.glyph_store)
        self.pipeline = PageRenderPipeline(
            glyph_store=self.glyph_store,
            paper_engine=self.paper_engine,
            planner=self.planner,
            composer=self.composer,
        )

        # Serviços Qt
        self.library_watcher = LibraryWatcherService(self.glyph_store, self)
        self.render_service = PreviewRenderService(self.pipeline, self)
        self.updater_service = updater_service or UpdaterService(parent=self)
        self._is_saving_or_exporting = False
        self._auto_check_active = False

        # Estado do documento
        self.document: Document = self.doc_service.create_from_template("blank")
        self.current_file_path: Optional[Path] = None
        self.current_plan: DocumentPlan = self.planner.plan_document(self.document)
        self._page_stats: dict[int, CompositionStats] = {}
        self._export_progress_dlg: Optional[QProgressDialog] = None
        self._syncing_controls = False

        # Timers (debounce de preview + autosave)
        self._preview_timer = QTimer(self)
        self._preview_timer.setSingleShot(True)
        self._preview_timer.setInterval(120)
        self._preview_timer.timeout.connect(self._replan_and_render_preview)

        self._autosave_timer = QTimer(self)
        self._autosave_timer.setInterval(20000)
        self._autosave_timer.timeout.connect(self._on_autosave)
        self._autosave_timer.start()

        self._build_ui()
        self._connect_signals()
        self._apply_theme(self.prefs.theme)

        icon = _resolve_app_icon()
        if icon:
            self.setWindowIcon(icon)

        self.resize(self.prefs.window_width, self.prefs.window_height)
        self._load_document_into_ui(self.document, None)

        if check_recovery and self.doc_service.has_recovery_snapshot():
            QTimer.singleShot(150, self._prompt_recovery)
        if check_updates_on_startup and os.environ.get("QT_QPA_PLATFORM") != "offscreen":
            QTimer.singleShot(2000, self._maybe_auto_check_updates)

    # ─── Construção da Interface ───

    def _build_ui(self) -> None:
        self._create_menus()
        self._create_toolbar()

        central = QWidget()
        root_lay = QVBoxLayout(central)
        root_lay.setContentsMargins(8, 6, 8, 6)
        root_lay.setSpacing(6)

        self.splitter = QSplitter(Qt.Orientation.Horizontal)
        self.editor_panel = EditorPanel()
        self.preview_panel = PreviewPanel()
        self.splitter.addWidget(self.editor_panel)
        self.splitter.addWidget(self.preview_panel)
        self.splitter.setSizes(self.prefs.splitter_sizes)
        self.splitter.setStretchFactor(0, 4)
        self.splitter.setStretchFactor(1, 5)
        root_lay.addWidget(self.splitter, 1)
        self.setCentralWidget(central)

        # Barra inferior
        sb = QStatusBar()
        self.setStatusBar(sb)
        self.status_pages = QLabel("Página 1 de 1")
        self.status_counts = QLabel("0 palavras • 0 caracteres")
        self.status_glyphs = QLabel("Glifos: biblioteca real")
        self.status_processing = QLabel("Atualizado")
        self.status_saved = QLabel("Salvo")

        sb.addWidget(self.status_pages)
        sb.addWidget(QLabel("  |  "))
        sb.addWidget(self.status_counts)
        sb.addWidget(QLabel("  |  "))
        sb.addWidget(self.status_glyphs)
        sb.addPermanentWidget(self.status_processing)
        sb.addPermanentWidget(QLabel("  |  "))
        sb.addPermanentWidget(self.status_saved)

    def _create_menus(self) -> None:
        mb = self.menuBar()

        # Arquivo
        m_file = mb.addMenu("&Arquivo")
        act_new = QAction("Novo Documento", self)
        act_new.setShortcut(QKeySequence.StandardKey.New)
        act_new.triggered.connect(lambda: self.new_document("blank"))
        m_file.addAction(act_new)

        m_tpl = m_file.addMenu("Novo a partir de Modelo")
        for tid, tlabel in DOCUMENT_TEMPLATES.items():
            a = QAction(tlabel, self)
            a.triggered.connect(lambda _=False, k=tid: self.new_document(k))
            m_tpl.addAction(a)

        act_open = QAction("Abrir...", self)
        act_open.setShortcut(QKeySequence.StandardKey.Open)
        act_open.triggered.connect(self.open_document_dialog)
        m_file.addAction(act_open)

        self.recent_menu = m_file.addMenu("Documentos Recentes")
        self._rebuild_recent_menu()

        m_file.addSeparator()
        act_save = QAction("Salvar", self)
        act_save.setShortcut(QKeySequence.StandardKey.Save)
        act_save.triggered.connect(self.save_document)
        m_file.addAction(act_save)

        act_save_as = QAction("Salvar Como...", self)
        act_save_as.setShortcut(QKeySequence("Ctrl+Shift+S"))
        act_save_as.triggered.connect(self.save_document_as)
        m_file.addAction(act_save_as)

        m_file.addSeparator()
        act_exp_png_cur = QAction("Exportar Página Atual (PNG)...", self)
        act_exp_png_cur.triggered.connect(lambda: self.export_png_dialog(current_only=True))
        m_file.addAction(act_exp_png_cur)

        act_exp_png_all = QAction("Exportar Todas as Páginas (PNG)...", self)
        act_exp_png_all.triggered.connect(lambda: self.export_png_dialog(current_only=False))
        m_file.addAction(act_exp_png_all)

        act_exp_pdf = QAction("Exportar Documento (PDF)...", self)
        act_exp_pdf.setShortcut(QKeySequence("Ctrl+E"))
        act_exp_pdf.triggered.connect(self.export_pdf_dialog)
        m_file.addAction(act_exp_pdf)

        m_file.addSeparator()
        act_exit = QAction("Sair", self)
        act_exit.setShortcut(QKeySequence.StandardKey.Quit)
        act_exit.triggered.connect(self.close)
        m_file.addAction(act_exit)

        # Editar
        m_edit = mb.addMenu("&Editar")
        act_undo = QAction("Desfazer", self)
        act_undo.setShortcut(QKeySequence.StandardKey.Undo)
        act_undo.triggered.connect(lambda: self.editor_panel.text_edit.undo())
        m_edit.addAction(act_undo)

        act_redo = QAction("Refazer", self)
        act_redo.setShortcut(QKeySequence.StandardKey.Redo)
        act_redo.triggered.connect(lambda: self.editor_panel.text_edit.redo())
        m_edit.addAction(act_redo)

        m_edit.addSeparator()
        for label, shortcut, slot_name in (
            ("Recortar", QKeySequence.StandardKey.Cut, "cut"),
            ("Copiar", QKeySequence.StandardKey.Copy, "copy"),
            ("Colar", QKeySequence.StandardKey.Paste, "paste"),
            ("Selecionar Tudo", QKeySequence.StandardKey.SelectAll, "selectAll"),
        ):
            a = QAction(label, self)
            a.setShortcut(shortcut)
            a.triggered.connect(lambda _=False, s=slot_name: getattr(self.editor_panel.text_edit, s)())
            m_edit.addAction(a)

        # Inserir
        m_ins = mb.addMenu("&Inserir")
        for label, mode, sc in (
            ("Fração Vertical...", "fraction", "Ctrl+Shift+F"),
            ("Potência / Expoente...", "power", "Ctrl+Shift+P"),
            ("Raiz...", "root", "Ctrl+Shift+R"),
            ("Expressão Matemática...", "expression", "Ctrl+Shift+M"),
        ):
            a = QAction(label, self)
            a.setShortcut(QKeySequence(sc))
            a.triggered.connect(lambda _=False, m=mode: self._open_math_dialog(m))
            m_ins.addAction(a)

        m_ins.addSeparator()
        act_conv = QAction("Converter Seleção para Equação...", self)
        act_conv.setShortcut(QKeySequence("Ctrl+Shift+C"))
        act_conv.triggered.connect(self._open_convert_selection_dialog)
        m_ins.addAction(act_conv)

        act_tbl = QAction("Formatar Seleção como Tabela", self)
        act_tbl.setShortcut(QKeySequence("Ctrl+Shift+T"))
        act_tbl.triggered.connect(self._format_selection_as_table)
        m_ins.addAction(act_tbl)

        act_cols = QAction("Colocar em Colunas / Parte da Página...", self)
        act_cols.triggered.connect(self._open_columns_region_dialog)
        m_ins.addAction(act_cols)

        act_cb = QAction("Quebra de Coluna", self)
        act_cb.triggered.connect(lambda: self.editor_panel.insert_column_break())
        m_ins.addAction(act_cb)

        m_ins.addSeparator()
        act_pb = QAction("Quebra de Página Manual", self)
        act_pb.setShortcut(QKeySequence("Ctrl+Return"))
        act_pb.triggered.connect(lambda: self.editor_panel.insert_page_break())
        m_ins.addAction(act_pb)

        # Visualizar
        m_view = mb.addMenu("&Visualizar")
        act_split = QAction("Editor + Preview Lado a Lado", self)
        act_split.triggered.connect(lambda: self._set_layout_mode("split"))
        m_view.addAction(act_split)

        act_ed_only = QAction("Somente Editor", self)
        act_ed_only.triggered.connect(lambda: self._set_layout_mode("editor"))
        m_view.addAction(act_ed_only)

        act_prev_only = QAction("Somente Preview", self)
        act_prev_only.triggered.connect(lambda: self._set_layout_mode("preview"))
        m_view.addAction(act_prev_only)

        m_view.addSeparator()
        act_theme = QAction("Alternar Tema Claro / Escuro", self)
        act_theme.triggered.connect(self._toggle_theme)
        m_view.addAction(act_theme)

        act_lib = QAction("Biblioteca Unicode de Glifos...", self)
        act_lib.triggered.connect(self._open_library_dialog)
        m_view.addAction(act_lib)

        # Configurações
        m_cfg = mb.addMenu("&Configurações")
        act_prefs = QAction("Configurações do Documento e Sistema...", self)
        act_prefs.triggered.connect(self._open_settings_dialog)
        m_cfg.addAction(act_prefs)

        # Ajuda
        m_help = mb.addMenu("A&juda")
        act_updates = QAction("Verificar atualizações...", self)
        act_updates.triggered.connect(lambda: self._open_update_dialog())
        m_help.addAction(act_updates)
        m_help.addSeparator()
        act_about = QAction("Sobre o Pisho Studio", self)
        act_about.triggered.connect(self._open_about_dialog)
        m_help.addAction(act_about)

    def _create_toolbar(self) -> None:
        tb = QToolBar("Barra Principal")
        tb.setMovable(False)
        self.addToolBar(tb)

        for label, tip, cb in (
            ("Novo", "Novo documento em branco", lambda: self.new_document("blank")),
            ("Abrir", "Abrir documento (.pisho / .txt)", self.open_document_dialog),
            ("Salvar", "Salvar documento", self.save_document),
        ):
            b = QPushButton(label)
            b.setToolTip(tip)
            b.clicked.connect(cb)
            tb.addWidget(b)

        tb.addSeparator()
        b_undo = QPushButton("Desfazer")
        b_undo.clicked.connect(lambda: self.editor_panel.text_edit.undo())
        tb.addWidget(b_undo)
        b_redo = QPushButton("Refazer")
        b_redo.clicked.connect(lambda: self.editor_panel.text_edit.redo())
        tb.addWidget(b_redo)

        tb.addSeparator()
        tb.addWidget(QLabel(" Escala:"))
        self.tb_scale = QSpinBox()
        self.tb_scale.setRange(50, 200)
        self.tb_scale.setSuffix("%")
        self.tb_scale.setValue(110)
        self.tb_scale.valueChanged.connect(self._on_toolbar_writing_changed)
        tb.addWidget(self.tb_scale)

        tb.addWidget(QLabel(" Letras:"))
        self.tb_letter = QSpinBox()
        self.tb_letter.setRange(0, 30)
        self.tb_letter.setSuffix("px")
        self.tb_letter.setValue(8)
        self.tb_letter.valueChanged.connect(self._on_toolbar_writing_changed)
        tb.addWidget(self.tb_letter)

        tb.addWidget(QLabel(" Palavras:"))
        self.tb_word = QSpinBox()
        self.tb_word.setRange(10, 120)
        self.tb_word.setSuffix("px")
        self.tb_word.setValue(40)
        self.tb_word.valueChanged.connect(self._on_toolbar_writing_changed)
        tb.addWidget(self.tb_word)

        tb.addSeparator()
        for label, tip, mode in (
            ("a/b", "Inserir fração vertical", "fraction"),
            ("x²", "Inserir potência", "power"),
            ("√x", "Inserir raiz", "root"),
            ("f(x)", "Inserir expressão combinada", "expression"),
        ):
            b = QPushButton(label)
            b.setToolTip(tip)
            b.clicked.connect(lambda _=False, m=mode: self._open_math_dialog(m))
            tb.addWidget(b)

        for sym in ("×", "÷", "±", "≠", "≤", "≥"):
            b = QPushButton(sym)
            b.setFixedWidth(30)
            b.setToolTip(f"Inserir {sym}")
            b.clicked.connect(lambda _=False, s=sym: self.editor_panel.insert_text_at_cursor(s))
            tb.addWidget(b)

        tb.addSeparator()
        tb.addWidget(QLabel(" Folha:"))
        self.tb_model = QComboBox()
        self.tb_model.addItem("Agenda", "agenda")
        self.tb_model.addItem("Caderno", "caderno_universitario")
        self.tb_model.setToolTip("Selecionar modelo de folha (Agenda ou Caderno Universitário)")
        self.tb_model.currentIndexChanged.connect(self._on_toolbar_render_changed)
        tb.addWidget(self.tb_model)

        tb.addWidget(QLabel(" Papel:"))
        self.tb_paper = QComboBox()
        self.tb_paper.addItem("Original", "A_original")
        self.tb_paper.addItem("Sutil", "B_subtle")
        self.tb_paper.addItem("Natural", "C_natural")
        self.tb_paper.addItem("Intenso", "D_intense")
        self.tb_paper.setCurrentIndex(2)
        self.tb_paper.currentIndexChanged.connect(self._on_toolbar_render_changed)
        tb.addWidget(self.tb_paper)

        self.tb_fisheye = QCheckBox("Fisheye")
        self.tb_fisheye.toggled.connect(self._on_toolbar_render_changed)
        tb.addWidget(self.tb_fisheye)

        tb.addSeparator()
        b_lib = QPushButton("Glifos")
        b_lib.setToolTip("Consultar biblioteca Unicode real")
        b_lib.clicked.connect(self._open_library_dialog)
        tb.addWidget(b_lib)

        b_png = QPushButton("PNG")
        b_png.setToolTip("Exportar páginas em PNG 300 DPI")
        b_png.clicked.connect(lambda: self.export_png_dialog(current_only=False))
        tb.addWidget(b_png)

        b_pdf = QPushButton("Exportar PDF")
        b_pdf.setObjectName("primaryBtn")
        b_pdf.setToolTip("Exportar documento completo em PDF A4")
        b_pdf.clicked.connect(self.export_pdf_dialog)
        tb.addWidget(b_pdf)

    def _connect_signals(self) -> None:
        self.editor_panel.document_edited.connect(self._on_editor_changed)
        self.editor_panel.cursor_moved.connect(self._on_editor_cursor_moved)
        self.editor_panel.selection_changed_logical.connect(self._on_editor_selection_changed)
        self.editor_panel.context_menu_requested.connect(self._on_editor_context_menu)

        self.preview_panel.preview_clicked.connect(self._on_preview_clicked)
        self.preview_panel.preview_selection_changed.connect(self._on_preview_selection_changed)
        self.preview_panel.preview_key_pressed.connect(self._on_preview_key_pressed)
        self.preview_panel.preview_context_menu_requested.connect(self._on_preview_context_menu)
        self.preview_panel.math_double_clicked.connect(self._on_math_double_clicked)
        self.preview_panel.current_page_changed.connect(self._on_preview_page_changed)
        self.preview_panel.zoom_changed.connect(self._on_preview_zoom_changed)

        self.render_service.page_ready.connect(self._on_preview_page_ready)
        self.render_service.page_failed.connect(self._on_preview_page_failed)
        self.render_service.processing_changed.connect(self._on_processing_changed)
        self.render_service.export_progress.connect(self._on_export_progress)
        self.render_service.export_finished.connect(self._on_export_finished)
        self.render_service.export_failed.connect(self._on_export_failed)

        self.library_watcher.library_reloaded.connect(self._on_library_reloaded)

    # ─── Ciclo de Documento ───

    def _load_document_into_ui(self, doc: Document, path: Optional[Path]) -> None:
        self.document = doc
        self.current_file_path = path
        self._page_stats.clear()

        self._syncing_controls = True
        try:
            self.tb_scale.setValue(int(round(doc.writing.global_scale * 100)))
            self.tb_letter.setValue(doc.writing.letter_spacing_px)
            self.tb_word.setValue(doc.writing.word_spacing_px)
            idx_m = self.tb_model.findData(doc.render.paper_model)
            if idx_m >= 0:
                self.tb_model.setCurrentIndex(idx_m)
            idx_p = self.tb_paper.findData(doc.render.paper_profile)
            if idx_p >= 0:
                self.tb_paper.setCurrentIndex(idx_p)
            self.tb_fisheye.setChecked(doc.render.fisheye_enabled)
        finally:
            self._syncing_controls = False

        self.editor_panel.set_document(doc)
        self._update_window_title()
        self._replan_and_render_preview(sync_from_editor=False)

    def _update_window_title(self) -> None:
        name = self.current_file_path.name if self.current_file_path else self.document.name
        star = " *" if self.document.modified else ""
        self.setWindowTitle(f"{name}{star} — Pisho Studio")
        self.status_saved.setText("Não salvo" if self.document.modified else "Salvo")

    def _confirm_discard_if_modified(self) -> bool:
        if not self.document.modified:
            return True
        ans = QMessageBox.question(
            self,
            "Alterações não salvas",
            f"O documento '{self.document.name}' possui alterações não salvas.\nDeseja salvar antes de continuar?",
            QMessageBox.StandardButton.Save
            | QMessageBox.StandardButton.Discard
            | QMessageBox.StandardButton.Cancel,
        )
        if ans == QMessageBox.StandardButton.Save:
            return self.save_document()
        return ans == QMessageBox.StandardButton.Discard

    def new_document(self, template_id: str = "blank") -> None:
        if not self._confirm_discard_if_modified():
            return
        doc = self.doc_service.create_from_template(template_id)
        self._load_document_into_ui(doc, None)

    def open_document_dialog(self) -> None:
        if not self._confirm_discard_if_modified():
            return
        path_str, _ = QFileDialog.getOpenFileName(
            self,
            "Abrir Documento",
            self.prefs.last_directory,
            "Pisho Studio (*.pisho);;Texto (*.txt);;JSON (*.json)",
        )
        if path_str:
            self.open_document_path(Path(path_str))

    def open_document_path(self, path: Path) -> bool:
        try:
            doc = self.doc_service.load_document(path)
            self.prefs = self.settings_service.add_recent_file(self.prefs, path)
            self._rebuild_recent_menu()
            self._load_document_into_ui(doc, path)
            return True
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao abrir", f"Não foi possível abrir o arquivo:\n{exc}")
            return False

    def save_document(self) -> bool:
        if self.current_file_path is None:
            return self.save_document_as()
        return self._save_to_path(self.current_file_path)

    def save_document_as(self) -> bool:
        default_name = str(Path(self.prefs.last_directory) / f"{self.document.name}.pisho")
        path_str, _ = QFileDialog.getSaveFileName(
            self,
            "Salvar Documento",
            default_name,
            "Pisho Studio (*.pisho);;Texto (*.txt)",
        )
        if not path_str:
            return False
        return self._save_to_path(Path(path_str))

    def _save_to_path(self, path: Path) -> bool:
        self._is_saving_or_exporting = True
        try:
            self.editor_panel.sync_to_document()
            saved = self.doc_service.save_document(self.document, path)
            self.current_file_path = saved
            self.document.name = saved.stem
            self.prefs = self.settings_service.add_recent_file(self.prefs, saved)
            self._rebuild_recent_menu()
            self._update_window_title()
            return True
        except Exception as exc:
            QMessageBox.warning(self, "Erro ao salvar", f"Não foi possível salvar:\n{exc}")
            return False
        finally:
            self._is_saving_or_exporting = False

    def _rebuild_recent_menu(self) -> None:
        self.recent_menu.clear()
        existing = [p for p in self.prefs.recent_files if Path(p).exists()]
        if not existing:
            a = QAction("(Nenhum recente)", self)
            a.setEnabled(False)
            self.recent_menu.addAction(a)
            return
        for p in existing:
            a = QAction(p, self)
            a.triggered.connect(lambda _=False, path_s=p: self.open_document_path(Path(path_s)))
            self.recent_menu.addAction(a)

    # ─── Sincronização Editor <-> Preview ───

    def _on_editor_changed(self) -> None:
        self._update_window_title()
        self._update_text_counts()
        if self.prefs.auto_update_preview:
            self._preview_timer.start()

    def _on_editor_cursor_moved(self, block_index: int, _offset: int) -> None:
        anchor, focus = self.editor_panel.current_logical_cursor_and_selection()
        self.preview_panel.sync_cursor_and_selection(anchor, focus, auto_scroll=True)

    def _on_editor_selection_changed(self, anchor: LogicalPosition, focus: LogicalPosition) -> None:
        self.preview_panel.sync_cursor_and_selection(anchor, focus, auto_scroll=True)

    def _on_preview_clicked(self, pos: LogicalPosition) -> None:
        self.editor_panel.focus_logical_position(pos, focus_widget=False)

    def _on_preview_selection_changed(self, anchor: LogicalPosition, focus: LogicalPosition) -> None:
        self.editor_panel.select_logical_range(anchor, focus)

    def _on_preview_key_pressed(self, event) -> None:
        self.editor_panel.handle_preview_key_event(event)

    def _on_editor_context_menu(self, global_pos) -> None:
        self._show_shared_context_menu(global_pos)

    def _on_preview_context_menu(self, pos: LogicalPosition, global_pos) -> None:
        cur = self.editor_panel.text_edit.textCursor()
        if not cur.hasSelection():
            self.editor_panel.focus_logical_position(pos, focus_widget=False)
        self._show_shared_context_menu(global_pos)

    def _show_shared_context_menu(self, global_pos) -> None:
        selected_text, has_sel = self.editor_panel.get_selected_or_current_line_text()
        menu = QMenu(self)

        suggestions = analyze_selection_for_conversion(selected_text) if selected_text.strip() else []
        if suggestions and suggestions[0].expression != selected_text.strip():
            top = suggestions[0]
            act_quick = QAction(f"Converter rápido → {top.expression}", self)
            act_quick.triggered.connect(lambda _=False, expr=top.expression: self.editor_panel.replace_selection_or_current_line(expr))
            menu.addAction(act_quick)

        act_convert = QAction("Converter para Equação...", self)
        act_convert.setEnabled(bool(selected_text.strip()))
        act_convert.triggered.connect(self._open_convert_selection_dialog)
        menu.addAction(act_convert)

        tbl_cand = detect_table_from_text(selected_text) if has_sel else None
        act_table = QAction("Formatar como Tabela Manuscrita", self)
        act_table.setEnabled(tbl_cand is not None or (has_sel and "\n" in selected_text))
        act_table.triggered.connect(self._format_selection_as_table)
        menu.addAction(act_table)

        act_cols = QAction("Colocar em Colunas / Parte da Página...", self)
        act_cols.triggered.connect(self._open_columns_region_dialog)
        menu.addAction(act_cols)

        act_col_break = QAction("Inserir Quebra de Coluna", self)
        act_col_break.triggered.connect(lambda: self.editor_panel.insert_column_break())
        menu.addAction(act_col_break)

        menu.addSeparator()
        m_ins = menu.addMenu("Inserir Matemática")
        for label, mode in (
            ("Fração Vertical...", "fraction"),
            ("Potência / Expoente...", "power"),
            ("Raiz...", "root"),
            ("Expressão Combinada...", "expression"),
        ):
            a = QAction(label, self)
            a.triggered.connect(lambda _=False, m=mode: self._open_math_dialog(m))
            m_ins.addAction(a)

        menu.addSeparator()
        for label, slot_name in (
            ("Desfazer", "undo"),
            ("Refazer", "redo"),
            ("Recortar", "cut"),
            ("Copiar", "copy"),
            ("Colar", "paste"),
            ("Selecionar Tudo", "selectAll"),
        ):
            a = QAction(label, self)
            a.triggered.connect(lambda _=False, s=slot_name: getattr(self.editor_panel.text_edit, s)())
            menu.addAction(a)

        menu.exec(global_pos)

    def _open_convert_selection_dialog(self) -> None:
        selected_text, _ = self.editor_panel.get_selected_or_current_line_text()
        if not selected_text.strip():
            QMessageBox.information(self, "Converter", "Selecione uma expressão ou posicione o cursor em uma linha.")
            return
        dlg = ConvertExpressionDialog(selected_text, composer=self.composer, parent=self)
        if dlg.exec() == ConvertExpressionDialog.DialogCode.Accepted:
            self.editor_panel.replace_selection_or_current_line(dlg.result_expression())

    def _format_selection_as_table(self) -> None:
        selected_text = self.editor_panel.get_selected_text()
        if not selected_text.strip():
            QMessageBox.information(
                self,
                "Formatar como Tabela",
                "Selecione as linhas da tabela (separadas por TAB, '|' ou ';') e tente novamente.",
            )
            return
        cand = detect_table_from_text(selected_text)
        if cand is None:
            QMessageBox.warning(
                self,
                "Tabela não reconhecida",
                "Não foi possível identificar colunas uniformes na seleção.\n"
                "Use TAB, '|' ou ';' para separar as colunas em cada linha.",
            )
            return
        self.editor_panel.format_selection_as_table(cand)

    def _open_columns_region_dialog(self) -> None:
        dlg = ColumnsRegionDialog(parent=self)
        if dlg.exec() == ColumnsRegionDialog.DialogCode.Accepted:
            meta = dlg.result_meta()
            self.editor_panel.wrap_selection_with_lines(meta.to_editor_token(), COLUMNS_END_TOKEN)

    def _on_math_double_clicked(self, pos: LogicalPosition, expr: str) -> None:
        mode = "fraction" if "/" in expr else ("power" if "^" in expr else ("root" if "√" in expr else "expression"))
        dlg = MathInsertDialog(initial_mode=mode, initial_expr=expr, parent=self)
        if dlg.exec() == MathInsertDialog.DialogCode.Accepted:
            new_expr = dlg.result_expression()
            if 0 <= pos.block_index < len(self.document.blocks):
                old_line = self.document.blocks[pos.block_index].plain_text()
                updated = old_line.replace(expr, new_expr, 1) if expr in old_line else new_expr
                self.editor_panel.replace_block_text(pos.block_index, updated)

    def _on_toolbar_writing_changed(self) -> None:
        if self._syncing_controls:
            return
        self.document.writing.global_scale = self.tb_scale.value() / 100.0
        self.document.writing.letter_spacing_px = self.tb_letter.value()
        self.document.writing.word_spacing_px = self.tb_word.value()
        self.document.touch()
        self._update_window_title()
        self._preview_timer.start()

    def _on_toolbar_render_changed(self) -> None:
        if self._syncing_controls:
            return
        new_model = self.tb_model.currentData()
        model_changed = new_model != self.document.render.paper_model
        self.document.render.paper_model = new_model
        self.document.render.paper_profile = self.tb_paper.currentData()
        self.document.render.fisheye_enabled = self.tb_fisheye.isChecked()
        self.document.touch()
        self._update_window_title()
        if model_changed:
            self.render_service.clear_cache()
            self._replan_and_render_preview()
        else:
            self._preview_timer.start()

    def _replan_and_render_preview(self, sync_from_editor: bool = True) -> None:
        if sync_from_editor:
            self.editor_panel.sync_to_document()
        self.current_plan = self.planner.plan_document(self.document)
        self.preview_panel.set_plan(self.current_plan, self.planner)
        self._update_text_counts()

        anchor, focus = self.editor_panel.current_logical_cursor_and_selection()
        should_follow = self.editor_panel.text_edit.hasFocus() or self.preview_panel.has_preview_focus()
        self.preview_panel.sync_cursor_and_selection(anchor, focus, auto_scroll=should_follow)

        cur_page = self.preview_panel.current_page()
        self.status_pages.setText(f"Página {cur_page} de {self.current_plan.total_pages}")

        # Escala de preview coerente com zoom atual (limitada para fluidez)
        r_scale = max(0.32, min(0.65, self.preview_panel.zoom() * 1.15))
        self.render_service.request_preview(
            doc=self.document,
            plan=self.current_plan,
            visible_page=cur_page,
            render_scale=r_scale,
            high_quality=self.prefs.preview_high_quality,
        )

    def _on_preview_page_ready(self, page_number: int, qimg, stats: CompositionStats) -> None:
        self.preview_panel.update_page_image(page_number, qimg)
        self._page_stats[page_number] = stats
        self._update_glyph_status()

    def _on_preview_page_failed(self, page_number: int, err: str) -> None:
        self.status_processing.setText(f"Erro pág. {page_number}: {err[:40]}")

    def _on_processing_changed(self, busy: bool) -> None:
        self.status_processing.setText("Compondo..." if busy else "Atualizado")

    def _on_preview_page_changed(self, page_num: int) -> None:
        self.status_pages.setText(f"Página {page_num} de {self.current_plan.total_pages}")
        r_scale = max(0.32, min(0.65, self.preview_panel.zoom() * 1.15))
        self.render_service.request_preview(
            doc=self.document,
            plan=self.current_plan,
            visible_page=page_num,
            render_scale=r_scale,
            high_quality=self.prefs.preview_high_quality,
        )

    def _on_preview_zoom_changed(self, zoom: float) -> None:
        self.prefs.preview_zoom = zoom

    def _update_text_counts(self) -> None:
        words, chars = self.editor_panel.stats()
        self.status_counts.setText(f"{words} palavras • {chars} caracteres")

    def _update_glyph_status(self) -> None:
        real = sum(s.real_glyphs for s in self._page_stats.values())
        fb = sum(s.fallback_glyphs for s in self._page_stats.values())
        fb_chars = sorted({c for s in self._page_stats.values() for c in s.fallback_chars})
        if fb > 0:
            self.status_glyphs.setText(f"Glifos: {real} reais • {fb} fallback TTF ({''.join(fb_chars[:6])})")
        else:
            self.status_glyphs.setText(f"Glifos: {real} reais (100% biblioteca)")

    def _on_library_reloaded(self, _report: dict) -> None:
        self.render_service.clear_cache()
        self._replan_and_render_preview()

    # ─── Diálogos e Ações ───

    def _open_math_dialog(self, mode: str) -> None:
        dlg = MathInsertDialog(initial_mode=mode, parent=self)
        if dlg.exec() == MathInsertDialog.DialogCode.Accepted:
            self.editor_panel.insert_text_at_cursor(dlg.result_expression())

    def _open_library_dialog(self) -> None:
        dlg = LibraryDialog(self.glyph_store, list(self.current_plan.missing_chars), parent=self)
        dlg.library_changed.connect(self._on_library_folder_changed)
        dlg.exec()

    def _on_library_folder_changed(self) -> None:
        self.library_watcher.update_watched_path()
        self.render_service.clear_cache()
        self._replan_and_render_preview()

    def _open_settings_dialog(self) -> None:
        dlg = SettingsDialog(self.document, self.prefs, parent=self)
        if dlg.exec() == SettingsDialog.DialogCode.Accepted:
            self.settings_service.save(self.prefs)
            self.render_service.clear_cache()
            self._load_document_into_ui(self.document, self.current_file_path)

    def _set_layout_mode(self, mode: str) -> None:
        if mode == "editor":
            self.editor_panel.show()
            self.preview_panel.hide()
        elif mode == "preview":
            self.editor_panel.hide()
            self.preview_panel.show()
        else:
            self.editor_panel.show()
            self.preview_panel.show()

    def _toggle_theme(self) -> None:
        self.prefs.theme = "dark" if self.prefs.theme == "light" else "light"
        self._apply_theme(self.prefs.theme)
        self.settings_service.save(self.prefs)

    def _apply_theme(self, theme: str) -> None:
        self.setStyleSheet(get_stylesheet(theme))

    # ─── Exportação PNG / PDF ───

    def export_png_dialog(self, current_only: bool = False) -> None:
        self.editor_panel.sync_to_document()
        self.current_plan = self.planner.plan_document(self.document)
        folder = QFileDialog.getExistingDirectory(self, "Selecionar Pasta para PNGs", self.prefs.last_directory)
        if not folder:
            return
        self.prefs.last_directory = folder
        self.settings_service.save(self.prefs)

        pages = [self.preview_panel.current_page()] if current_only else None
        self._start_export_ui("png", Path(folder), pages)

    def export_pdf_dialog(self) -> None:
        self.editor_panel.sync_to_document()
        self.current_plan = self.planner.plan_document(self.document)
        default_pdf = str(Path(self.prefs.last_directory) / f"{self.document.name}.pdf")
        pdf_str, _ = QFileDialog.getSaveFileName(self, "Exportar PDF", default_pdf, "PDF (*.pdf)")
        if not pdf_str:
            return
        pdf_path = Path(pdf_str)
        self.prefs.last_directory = str(pdf_path.parent)
        self.settings_service.save(self.prefs)
        self._start_export_ui("pdf", pdf_path, None)

    def _start_export_ui(self, fmt: str, target_path: Path, page_numbers: Optional[list[int]]) -> None:
        self._is_saving_or_exporting = True
        total = len(page_numbers) if page_numbers else self.current_plan.total_pages
        dlg = QProgressDialog(f"Exportando {fmt.upper()}...", "Cancelar", 0, max(1, total), self)
        dlg.setWindowTitle("Exportação — Pisho Studio")
        dlg.setWindowModality(Qt.WindowModality.WindowModal)
        dlg.canceled.connect(self.render_service.cancel_export)
        dlg.show()
        self._export_progress_dlg = dlg
        self.render_service.start_export(fmt, self.document, self.current_plan, target_path, page_numbers)

    def _on_export_progress(self, current: int, total: int, stage: str) -> None:
        dlg = self._export_progress_dlg
        if dlg is not None:
            dlg.setMaximum(max(1, total))
            dlg.setLabelText(stage)
            if self._export_progress_dlg is dlg:
                dlg.setValue(current)

    def _on_export_finished(self, result: ExportResult) -> None:
        self._is_saving_or_exporting = False
        if self._export_progress_dlg:
            self._export_progress_dlg.close()
            self._export_progress_dlg = None
        if not result.success:
            QMessageBox.warning(self, "Exportação", result.error or "Exportação cancelada.")
            return
        fb_info = (
            f"\nFallback TTF utilizado em: {', '.join(result.fallback_chars)}"
            if result.fallback_chars
            else ""
        )
        files_preview = "\n".join(result.files[:5])
        QMessageBox.information(
            self,
            "Exportação Concluída",
            f"Formato: {result.format.upper()}\n"
            f"Páginas exportadas: {result.pages_exported}\n"
            f"Glifos manuscritos reais: {result.total_real_glyphs}{fb_info}\n\n"
            f"Arquivos:\n{files_preview}",
        )

    def _on_export_failed(self, err: str) -> None:
        self._is_saving_or_exporting = False
        if self._export_progress_dlg:
            self._export_progress_dlg.close()
            self._export_progress_dlg = None
        QMessageBox.critical(self, "Erro na Exportação", f"Falha ao exportar:\n{err}")

    # ─── Atualizações e Sobre ───

    def _open_about_dialog(self) -> None:
        AboutDialog(parent=self).exec()

    def _open_update_dialog(self, initial_result: Optional[UpdateCheckResult] = None) -> None:
        dlg = UpdateDialog(
            updater_service=self.updater_service,
            initial_result=initial_result,
            is_busy_fn=lambda: self._is_saving_or_exporting,
            parent=self,
        )
        dlg.install_authorized.connect(self._on_install_authorized)
        dlg.exec()

    def _maybe_auto_check_updates(self) -> None:
        if not self.updater_service.should_auto_check(self.prefs):
            return
        self._auto_check_active = True
        self.updater_service.check_finished.connect(self._on_auto_check_finished)
        self.updater_service.check_for_updates()

    def _on_auto_check_finished(self, res: UpdateCheckResult) -> None:
        if not self._auto_check_active:
            return
        self._auto_check_active = False
        try:
            self.updater_service.check_finished.disconnect(self._on_auto_check_finished)
        except RuntimeError:
            pass
        self.prefs.last_update_check_iso = datetime.now(timezone.utc).isoformat()
        if res.status == "update_available" and res.release is not None:
            self.prefs.last_known_latest_version = res.release.version
            self.settings_service.save(self.prefs)
            ans = QMessageBox.information(
                self,
                "Atualização Disponível — Pisho Studio",
                f"Uma nova versão do Pisho Studio ({res.release.version}) está disponível.\n\n"
                "Deseja visualizar as novidades e decidir se deseja atualizar?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            if ans == QMessageBox.StandardButton.Yes:
                self._open_update_dialog(initial_result=res)
        else:
            self.settings_service.save(self.prefs)

    def _on_install_authorized(self, installer_path_str: str) -> None:
        if self._is_saving_or_exporting:
            QMessageBox.warning(
                self,
                "Operação em Andamento",
                "Aguarde o salvamento ou exportação concluir antes de atualizar.",
            )
            return
        if not self._confirm_discard_if_modified():
            return
        relaunch_exe = Path(sys.executable) if getattr(sys, "frozen", False) else None
        launch_controlled_installer(
            installer_path=Path(installer_path_str),
            app_pid=os.getpid(),
            relaunch_exe=relaunch_exe,
        )
        self.document.modified = False
        self.close()

    # ─── Autosave / Recuperação / Fechamento ───

    def _on_autosave(self) -> None:
        if self.document.modified:
            self.editor_panel.sync_to_document()
            self.doc_service.save_recovery_snapshot(self.document, self.current_file_path)

    def _prompt_recovery(self) -> None:
        snap = self.doc_service.load_recovery_snapshot()
        if not snap:
            return
        rec_doc, rec_path = snap
        ans = QMessageBox.question(
            self,
            "Recuperação de Documento",
            f"Foi encontrado um rascunho não salvo ('{rec_doc.name}').\nDeseja recuperá-lo agora?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if ans == QMessageBox.StandardButton.Yes:
            self._load_document_into_ui(rec_doc, rec_path)
        else:
            self.doc_service.clear_recovery()

    def closeEvent(self, event: QCloseEvent) -> None:
        if not self._confirm_discard_if_modified():
            event.ignore()
            return
        self.doc_service.clear_recovery()
        self.prefs.window_width = self.width()
        self.prefs.window_height = self.height()
        self.prefs.splitter_sizes = self.splitter.sizes()
        self.settings_service.save(self.prefs)
        event.accept()
