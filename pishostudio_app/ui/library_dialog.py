#!/usr/bin/env python3
"""
PISHO STUDIO — UNICODE GLYPH LIBRARY DIALOG
Consulta visual da biblioteca real de glifos (Organizados/), categorias,
variantes, métricas e caracteres ausentes no documento atual.
"""

from __future__ import annotations

import os
import subprocess
from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSplitter,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from engines.glyph_store import GlyphCategory, GlyphStore


class LibraryDialog(QDialog):
    """Diálogo complementar para consultar a biblioteca real de caligrafia."""

    def __init__(self, glyph_store: GlyphStore, missing_in_doc: Optional[list[str]] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Biblioteca de Glifos Reais — Pisho Studio")
        self.resize(860, 580)
        self.glyph_store = glyph_store
        self.missing_in_doc = missing_in_doc or []

        layout = QVBoxLayout(self)

        # Barra superior
        top = QHBoxLayout()
        self.stats_lbl = QLabel("")
        top.addWidget(self.stats_lbl)
        top.addStretch()
        top.addWidget(QLabel("Categoria:"))
        self.cat_combo = QComboBox()
        self.cat_combo.addItem("Todas", None)
        for cat in GlyphCategory:
            self.cat_combo.addItem(cat.value, cat)
        self.cat_combo.currentIndexChanged.connect(self._populate_tree)
        top.addWidget(self.cat_combo)

        self.search_edit = QLineEdit()
        self.search_edit.setPlaceholderText("Filtrar caractere ou U+...")
        self.search_edit.setMaximumWidth(180)
        self.search_edit.textChanged.connect(self._populate_tree)
        top.addWidget(self.search_edit)

        reload_btn = QPushButton("Recarregar")
        reload_btn.clicked.connect(self._reload_store)
        top.addWidget(reload_btn)

        open_btn = QPushButton("Abrir Pasta")
        open_btn.clicked.connect(self._open_folder)
        top.addWidget(open_btn)
        layout.addLayout(top)

        if self.missing_in_doc:
            miss_lbl = QLabel(
                f"Caracteres do documento atual sem glifo real (usando fallback TTF): {' '.join(self.missing_in_doc)}"
            )
            miss_lbl.setStyleSheet("color: #995400; padding: 4px;")
            miss_lbl.setWordWrap(True)
            layout.addWidget(miss_lbl)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter, 1)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Char", "Unicode", "Categoria", "Variantes", "Avanço"])
        self.tree.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        self.tree.itemSelectionChanged.connect(self._on_selected)
        splitter.addWidget(self.tree)

        detail = QWidget()
        dlay = QVBoxLayout(detail)
        self.preview_lbl = QLabel("Selecione um caractere")
        self.preview_lbl.setFixedSize(160, 220)
        self.preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_lbl.setStyleSheet("background: #FFFFFF; border: 1px solid #CCC;")
        dlay.addWidget(self.preview_lbl, 0, Qt.AlignmentFlag.AlignHCenter)

        info_box = QGroupBox("Métricas Reais")
        form = QFormLayout(info_box)
        self.lbl_unicode = QLabel("-")
        self.lbl_bbox = QLabel("-")
        self.lbl_bearings = QLabel("-")
        self.lbl_advance = QLabel("-")
        self.lbl_variants = QLabel("-")
        form.addRow("Unicode:", self.lbl_unicode)
        form.addRow("Bounding Box:", self.lbl_bbox)
        form.addRow("Bearings (L/T/R):", self.lbl_bearings)
        form.addRow("Avanço canônico:", self.lbl_advance)
        form.addRow("Variantes:", self.lbl_variants)
        dlay.addWidget(info_box)
        dlay.addStretch()
        splitter.addWidget(detail)
        splitter.setSizes([470, 350])

        self._populate_tree()

    def _populate_tree(self) -> None:
        self.tree.clear()
        cat_filter = self.cat_combo.currentData()
        query = self.search_edit.text().strip().lower()
        rep = self.glyph_store.get_coverage_report()
        self.stats_lbl.setText(
            f"{rep['unique_chars']} caracteres únicos • {rep['total_valid_pngs']} PNGs válidos • "
            f"{rep['chars_with_variants']} com variantes"
        )

        for ch in self.glyph_store.get_all_chars():
            entry = self.glyph_store.get_entry(ch)
            if not entry:
                continue
            if cat_filter is not None and entry.category != cat_filter:
                continue
            if query and query not in ch.lower() and query not in entry.unicode_code.lower():
                continue
            item = QTreeWidgetItem([
                ch,
                entry.unicode_code,
                entry.category.value,
                str(entry.variant_count),
                f"{entry.canonical_metrics.advance_width_px} px",
            ])
            item.setData(0, Qt.ItemDataRole.UserRole, ch)
            self.tree.addTopLevelItem(item)

    def _on_selected(self) -> None:
        items = self.tree.selectedItems()
        if not items:
            return
        ch = items[0].data(0, Qt.ItemDataRole.UserRole)
        entry = self.glyph_store.get_entry(ch)
        if not entry or not entry.primary_variant:
            return
        v0 = entry.primary_variant
        pix = QPixmap(str(v0.file_path))
        if not pix.isNull():
            self.preview_lbl.setPixmap(pix.scaled(140, 210, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        self.lbl_unicode.setText(f"{v0.unicode_code} ({v0.file_name})")
        self.lbl_bbox.setText(f"({v0.bbox_left}, {v0.bbox_top}) — {v0.bbox_width}×{v0.bbox_height} px")
        self.lbl_bearings.setText(f"L={v0.left_bearing} / T={v0.top_bearing} / R={v0.right_bearing} px")
        self.lbl_advance.setText(f"{entry.canonical_metrics.advance_width_px} px (baseline Y={v0.baseline_y})")
        self.lbl_variants.setText(", ".join(v.file_name for v in entry.variants))

    def _reload_store(self) -> None:
        self.glyph_store.reload()
        self._populate_tree()

    def _open_folder(self) -> None:
        path = str(self.glyph_store.organized_dir)
        if os.name == "nt":
            subprocess.Popen(["explorer", path])
