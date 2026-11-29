#!/usr/bin/env python3
"""
PISHO STUDIO — FORMAT & CONVERSION DIALOGS
Diálogos para:
1. Analisar seleção de texto e sugerir conversão para equação manuscrita estruturada (com preview visual).
2. Configurar colunas modulares e parte da página para qualquer seleção.
"""

from __future__ import annotations

from typing import List, Optional

from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QSpinBox,
    QVBoxLayout,
)

from engines.ink_compositor_fixed import FixedInkCompositor
from engines.paths import INK_COLOR
from engines.raster_composer import RasterComposer
from pishostudio_app.domain import (
    ColumnSectionMeta,
    ConversionSuggestion,
    Document,
    PAGE_REGION_PRESETS,
    ParagraphBlock,
    analyze_selection_for_conversion,
    parse_mixed_line_to_inlines,
)
from pishostudio_app.services.preview_render_service import pil_to_qimage


class ConvertExpressionDialog(QDialog):
    """Analisa o texto selecionado, sugere equações e exibe prévia manuscrita em tempo real."""

    def __init__(
        self,
        selected_text: str,
        composer: Optional[RasterComposer] = None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Converter Seleção para Equação — Pisho Studio")
        self.setMinimumWidth(520)
        self._composer = composer
        self._result_expression = ""
        self._suggestions: List[ConversionSuggestion] = analyze_selection_for_conversion(selected_text)

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        orig_lbl = QLabel(f"Texto selecionado: <b>{selected_text.strip()}</b>")
        orig_lbl.setWordWrap(True)
        layout.addWidget(orig_lbl)

        layout.addWidget(QLabel("Sugestões analisadas:"))
        self.sugg_list = QListWidget()
        self.sugg_list.setMaximumHeight(140)
        for sug in self._suggestions:
            item = QListWidgetItem(f"{sug.title}:  {sug.expression}\n  {sug.description}")
            item.setData(Qt.ItemDataRole.UserRole, sug.expression)
            self.sugg_list.addItem(item)
        if not self._suggestions:
            item = QListWidgetItem("Nenhuma sugestão automática detectada — edite abaixo manualmente.")
            item.setData(Qt.ItemDataRole.UserRole, selected_text.strip())
            self.sugg_list.addItem(item)
        layout.addWidget(self.sugg_list)

        form = QFormLayout()
        self.expr_edit = QLineEdit()
        self.expr_edit.setText(self._suggestions[0].expression if self._suggestions else selected_text.strip())
        form.addRow("Expressão final:", self.expr_edit)
        layout.addLayout(form)

        layout.addWidget(QLabel("Prévia manuscrita:"))
        self.preview_label = QLabel()
        self.preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_label.setMinimumHeight(110)
        self.preview_label.setStyleSheet(
            "background: #FAF7F0; border: 1px solid #D4CEC2; border-radius: 4px; padding: 6px;"
        )
        layout.addWidget(self.preview_label)

        self.sugg_list.currentItemChanged.connect(self._on_suggestion_selected)
        self.expr_edit.textChanged.connect(self._update_preview)
        if self.sugg_list.count() > 0:
            self.sugg_list.setCurrentRow(0)
        self._update_preview()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_suggestion_selected(self, cur: Optional[QListWidgetItem], _prev) -> None:
        if cur is None:
            return
        expr = cur.data(Qt.ItemDataRole.UserRole)
        if isinstance(expr, str) and expr:
            self.expr_edit.setText(expr)

    def _update_preview(self) -> None:
        txt = self.expr_edit.text().strip()
        if not txt or self._composer is None:
            self.preview_label.setText(txt or "(vazio)")
            return
        try:
            inls = parse_mixed_line_to_inlines(txt)
            doc = Document()
            doc.blocks = [ParagraphBlock(inlines=inls)]
            scale = 0.55
            seq = self._composer.metrics.measure_inlines(
                inls, scale, doc.writing.letter_spacing_px, doc.writing.word_spacing_px
            )
            w = max(240, seq.width_px + 40)
            h = max(90, seq.ascent_px + seq.descent_px + 30)
            canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            base_y = max(55, seq.ascent_px + 14)

            import random
            rng = random.Random(42)
            prev_v = {}
            from engines.raster_composer import CompositionStats
            st = CompositionStats()

            def _rseq(c, nodes, s_m, ox, oy, sc):
                for idx_n, (nd, mn) in enumerate(zip(nodes, s_m.items)):
                    self._composer._render_single_node(
                        c, nd, mn, ox + mn.rel_x_px, oy + mn.rel_baseline_y_px, sc,
                        doc, rng, prev_v, idx_n, False, st, _rseq,
                    )

            _rseq(canvas, inls, seq, 20, base_y, scale)
            pig = FixedInkCompositor.apply_pigment_to_writing_layer(canvas, ink_color=INK_COLOR, intensity="media", seed=42)
            bg = Image.new("RGBA", (w, h), (250, 247, 240, 255))
            comp = Image.alpha_composite(bg, pig)
            qimg: QImage = pil_to_qimage(comp)
            pm = QPixmap.fromImage(qimg)
            if pm.width() > 470:
                pm = pm.scaledToWidth(470, Qt.TransformationMode.SmoothTransformation)
            self.preview_label.setPixmap(pm)
        except Exception:
            self.preview_label.setText(txt)

    def _on_accept(self) -> None:
        expr = self.expr_edit.text().strip()
        if expr:
            self._result_expression = expr
            self.accept()

    def result_expression(self) -> str:
        return self._result_expression


class ColumnsRegionDialog(QDialog):
    """Configuração modular de colunas e parte da página para um bloco ou seleção."""

    def __init__(self, initial_meta: Optional[ColumnSectionMeta] = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Colunas e Parte da Página — Pisho Studio")
        self.setMinimumWidth(420)
        meta = initial_meta or ColumnSectionMeta()

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.cols_spin = QSpinBox()
        self.cols_spin.setRange(1, 4)
        self.cols_spin.setValue(meta.columns)
        form.addRow("Número de colunas:", self.cols_spin)

        self.region_combo = QComboBox()
        for key, (label, s_r, e_r) in PAGE_REGION_PRESETS.items():
            self.region_combo.addItem(f"{label} ({int(s_r * 100)}%–{int(e_r * 100)}%)", key)
        self.region_combo.addItem("Personalizada (%)", "custom")
        idx_r = self.region_combo.findData(meta.page_region)
        if idx_r >= 0:
            self.region_combo.setCurrentIndex(idx_r)
        form.addRow("Parte da página:", self.region_combo)

        custom_row = QHBoxLayout()
        self.start_pct = QDoubleSpinBox()
        self.start_pct.setRange(0.0, 80.0)
        self.start_pct.setDecimals(0)
        self.start_pct.setSuffix("%")
        self.start_pct.setValue(round(meta.x_start_ratio * 100))

        self.end_pct = QDoubleSpinBox()
        self.end_pct.setRange(20.0, 100.0)
        self.end_pct.setDecimals(0)
        self.end_pct.setSuffix("%")
        self.end_pct.setValue(round(meta.x_end_ratio * 100))

        custom_row.addWidget(QLabel("De:"))
        custom_row.addWidget(self.start_pct)
        custom_row.addWidget(QLabel("Até:"))
        custom_row.addWidget(self.end_pct)
        form.addRow("Faixa horizontal:", custom_row)

        self.gap_spin = QSpinBox()
        self.gap_spin.setRange(16, 160)
        self.gap_spin.setSuffix(" px")
        self.gap_spin.setValue(meta.column_gap_px)
        form.addRow("Espaço entre colunas:", self.gap_spin)

        self.auto_balance_chk = QCheckBox("Distribuir exercícios automaticamente entre colunas")
        self.auto_balance_chk.setChecked(meta.auto_balance)
        form.addRow("", self.auto_balance_chk)

        self.divider_chk = QCheckBox("Desenhar linha divisória manuscrita entre colunas")
        self.divider_chk.setChecked(meta.show_divider)
        form.addRow("", self.divider_chk)

        layout.addLayout(form)

        self.region_combo.currentIndexChanged.connect(self._on_region_changed)
        self._on_region_changed()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_region_changed(self) -> None:
        key = self.region_combo.currentData()
        is_custom = key == "custom"
        self.start_pct.setEnabled(is_custom)
        self.end_pct.setEnabled(is_custom)
        if not is_custom and key in PAGE_REGION_PRESETS:
            _, s_r, e_r = PAGE_REGION_PRESETS[key]
            self.start_pct.setValue(round(s_r * 100))
            self.end_pct.setValue(round(e_r * 100))

    def result_meta(self) -> ColumnSectionMeta:
        key = self.region_combo.currentData()
        s_r = self.start_pct.value() / 100.0
        e_r = max(s_r + 0.2, self.end_pct.value() / 100.0)
        return ColumnSectionMeta(
            columns=self.cols_spin.value(),
            page_region=key,
            x_start_ratio=s_r,
            x_end_ratio=e_r,
            column_gap_px=self.gap_spin.value(),
            show_divider=self.divider_chk.isChecked(),
            auto_balance=self.auto_balance_chk.isChecked(),
        )
