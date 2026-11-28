#!/usr/bin/env python3
"""
PISHO STUDIO — SETTINGS & DIAGNOSTICS DIALOG
Configurações organizadas por categoria (Página, Papel, Escrita, Matemática,
Visualização e Avançado/Diagnóstico).
"""

from __future__ import annotations

import platform

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QLabel,
    QSpinBox,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from engines.paper_models import get_paper_model, list_paper_models
from engines.paths import validate_critical_paths
from pishostudio_app.domain import Document, MissingGlyphBehavior
from pishostudio_app.services.settings_service import AppPreferences


class SettingsDialog(QDialog):
    """Configurações avançadas do documento e do aplicativo."""

    def __init__(self, doc: Document, prefs: AppPreferences, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configurações — Pisho Studio")
        self.resize(560, 500)
        self.doc = doc
        self.prefs = prefs

        layout = QVBoxLayout(self)
        tabs = QTabWidget()
        layout.addWidget(tabs)

        # 1. Página
        page_tab = QWidget()
        pf = QFormLayout(page_tab)
        self.paper_model_combo = QComboBox()
        for m in list_paper_models():
            self.paper_model_combo.addItem(m.name, m.id)
        idx_pm = self.paper_model_combo.findData(doc.render.paper_model)
        if idx_pm >= 0:
            self.paper_model_combo.setCurrentIndex(idx_pm)
        self.lbl_phys = QLabel()
        self.lbl_res = QLabel()
        self.lbl_margins = QLabel()
        self.lbl_pautas = QLabel()
        self.paper_model_combo.currentIndexChanged.connect(self._refresh_page_info)
        self._refresh_page_info()
        pf.addRow("Modelo de folha:", self.paper_model_combo)
        pf.addRow("Formato físico:", self.lbl_phys)
        pf.addRow("Resolução:", self.lbl_res)
        pf.addRow("Margens:", self.lbl_margins)
        pf.addRow("Pautas:", self.lbl_pautas)
        tabs.addTab(page_tab, "Página")

        # 2. Papel
        paper_tab = QWidget()
        pap_f = QFormLayout(paper_tab)
        self.paper_profile = QComboBox()
        self.paper_profile.addItems(["A_original", "B_subtle", "C_natural", "D_intense"])
        self.paper_profile.setCurrentText(doc.render.paper_profile)
        self.paper_seed = QSpinBox()
        self.paper_seed.setRange(0, 2_000_000_000)
        self.paper_seed.setValue(doc.render.paper_seed)
        self.fisheye_chk = QCheckBox("Gerar versão derivada com lente Fisheye (OpenCV)")
        self.fisheye_chk.setChecked(doc.render.fisheye_enabled)
        self.fisheye_strength = QDoubleSpinBox()
        self.fisheye_strength.setRange(0.0, 0.5)
        self.fisheye_strength.setSingleStep(0.02)
        self.fisheye_strength.setValue(doc.render.fisheye_strength)
        self.fisheye_dir = QComboBox()
        self.fisheye_dir.addItems(["center", "top-left", "top-right", "bottom-left", "bottom-right"])
        self.fisheye_dir.setCurrentText(doc.render.fisheye_direction)
        pap_f.addRow("Perfil do papel:", self.paper_profile)
        pap_f.addRow("Seed do papel:", self.paper_seed)
        pap_f.addRow("", self.fisheye_chk)
        pap_f.addRow("Intensidade Fisheye:", self.fisheye_strength)
        pap_f.addRow("Direção Fisheye:", self.fisheye_dir)
        tabs.addTab(paper_tab, "Papel")

        # 3. Escrita
        wr_tab = QWidget()
        wf = QFormLayout(wr_tab)
        self.scale_spin = QDoubleSpinBox()
        self.scale_spin.setRange(0.5, 2.0)
        self.scale_spin.setSingleStep(0.05)
        self.scale_spin.setValue(doc.writing.global_scale)
        self.letter_sp = QSpinBox()
        self.letter_sp.setRange(0, 30)
        self.letter_sp.setValue(doc.writing.letter_spacing_px)
        self.word_sp = QSpinBox()
        self.word_sp.setRange(10, 120)
        self.word_sp.setValue(doc.writing.word_spacing_px)
        self.pos_jit = QSpinBox()
        self.pos_jit.setRange(0, 10)
        self.pos_jit.setValue(doc.writing.char_pos_jitter_px)
        self.base_jit = QSpinBox()
        self.base_jit.setRange(0, 10)
        self.base_jit.setValue(doc.writing.baseline_jitter_px)
        self.scale_jit = QDoubleSpinBox()
        self.scale_jit.setRange(0.0, 0.1)
        self.scale_jit.setSingleStep(0.005)
        self.scale_jit.setDecimals(3)
        self.scale_jit.setValue(doc.writing.scale_jitter)
        self.rot_jit = QDoubleSpinBox()
        self.rot_jit.setRange(0.0, 2.0)
        self.rot_jit.setSingleStep(0.1)
        self.rot_jit.setValue(doc.writing.rotation_jitter_deg)
        self.ink_mode = QComboBox()
        self.ink_mode.addItems(["A", "B", "C", "D"])
        self.ink_mode.setCurrentText(doc.render.ink_mode)
        self.missing_mode = QComboBox()
        self.missing_mode.addItem("Usar fonte oficial Pisho_Merged.ttf (fallback)", MissingGlyphBehavior.TTF_FALLBACK.value)
        self.missing_mode.addItem("Sinalizar como ausente (não desenhar)", MissingGlyphBehavior.MARK_MISSING.value)
        idx_m = self.missing_mode.findData(doc.writing.missing_glyph_behavior.value)
        if idx_m >= 0:
            self.missing_mode.setCurrentIndex(idx_m)

        wf.addRow("Escala global:", self.scale_spin)
        wf.addRow("Espaço entre letras (px):", self.letter_sp)
        wf.addRow("Espaço entre palavras (px):", self.word_sp)
        wf.addRow("Variação posição X (px):", self.pos_jit)
        wf.addRow("Variação baseline (px):", self.base_jit)
        wf.addRow("Variação escala:", self.scale_jit)
        wf.addRow("Rotação jitter (°):", self.rot_jit)
        wf.addRow("Pigmentação da tinta:", self.ink_mode)
        wf.addRow("Caractere sem glifo real:", self.missing_mode)
        self.hyphen_chk = QCheckBox("Hifenização silábica automática (pt-BR)")
        self.hyphen_chk.setChecked(doc.writing.hyphenation_enabled)
        wf.addRow("", self.hyphen_chk)
        tabs.addTab(wr_tab, "Escrita")

        # 4. Matemática & Visualização
        mv_tab = QWidget()
        mvf = QFormLayout(mv_tab)
        self.auto_frac_chk = QCheckBox("Detectar frações automaticamente (ex: 1/2)")
        self.auto_frac_chk.setChecked(doc.math.auto_fraction)
        self.pow_chk = QCheckBox("Habilitar potências estruturadas (x^2)")
        self.pow_chk.setChecked(doc.math.power_enabled)
        self.root_chk = QCheckBox("Habilitar raízes estruturadas (√49)")
        self.root_chk.setChecked(doc.math.root_enabled)
        self.auto_preview_chk = QCheckBox("Atualizar preview automaticamente ao digitar")
        self.auto_preview_chk.setChecked(prefs.auto_update_preview)
        self.hq_preview_chk = QCheckBox("Preview com naturalização completa do papel (mais lento)")
        self.hq_preview_chk.setChecked(prefs.preview_high_quality)
        self.auto_update_chk = QCheckBox("Verificar atualizações automaticamente ao iniciar")
        self.auto_update_chk.setChecked(prefs.auto_check_updates)
        mvf.addRow("", self.auto_frac_chk)
        mvf.addRow("", self.pow_chk)
        mvf.addRow("", self.root_chk)
        mvf.addRow("", self.auto_preview_chk)
        mvf.addRow("", self.hq_preview_chk)
        mvf.addRow("", self.auto_update_chk)
        tabs.addTab(mv_tab, "Matemática e Preview")

        # 5. Avançado / Diagnóstico
        adv_tab = QWidget()
        al = QVBoxLayout(adv_tab)
        diag = QTextEdit()
        diag.setReadOnly(True)
        lines = [
            f"Python: {platform.python_version()} | SO: {platform.platform()}",
            "Caminhos críticos:",
        ]
        for k, info in validate_critical_paths().items():
            mark = "OK" if info["exists"] else "AUSENTE"
            lines.append(f"  [{mark}] {k}: {info['path']}")
        diag.setPlainText("\n".join(lines))
        al.addWidget(diag)
        tabs.addTab(adv_tab, "Avançado")

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.apply_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _refresh_page_info(self) -> None:
        m = get_paper_model(self.paper_model_combo.currentData() or "agenda")
        self.lbl_phys.setText(f"{m.width_mm:.0f} × {m.height_mm:.0f} mm ({m.name})")
        self.lbl_res.setText(f"{m.width_px} × {m.height_px} px @ {m.dpi} DPI")
        self.lbl_margins.setText(f"Esquerda {m.margin_left_px} px / Direita {m.margin_right_px} px")
        self.lbl_pautas.setText(f"{m.num_pautas} pautas ({len(m.usable_baselines)} úteis)")

    def apply_and_accept(self) -> None:
        self.doc.render.paper_model = self.paper_model_combo.currentData() or "agenda"
        self.doc.render.paper_profile = self.paper_profile.currentText()
        self.doc.render.paper_seed = self.paper_seed.value()
        self.doc.render.fisheye_enabled = self.fisheye_chk.isChecked()
        self.doc.render.fisheye_strength = self.fisheye_strength.value()
        self.doc.render.fisheye_direction = self.fisheye_dir.currentText()
        self.doc.render.ink_mode = self.ink_mode.currentText()

        self.doc.writing.global_scale = self.scale_spin.value()
        self.doc.writing.letter_spacing_px = self.letter_sp.value()
        self.doc.writing.word_spacing_px = self.word_sp.value()
        self.doc.writing.char_pos_jitter_px = self.pos_jit.value()
        self.doc.writing.baseline_jitter_px = self.base_jit.value()
        self.doc.writing.scale_jitter = self.scale_jit.value()
        self.doc.writing.rotation_jitter_deg = self.rot_jit.value()
        self.doc.writing.missing_glyph_behavior = MissingGlyphBehavior(self.missing_mode.currentData())
        self.doc.writing.hyphenation_enabled = self.hyphen_chk.isChecked()

        self.doc.math.auto_fraction = self.auto_frac_chk.isChecked()
        self.doc.math.power_enabled = self.pow_chk.isChecked()
        self.doc.math.root_enabled = self.root_chk.isChecked()

        self.prefs.auto_update_preview = self.auto_preview_chk.isChecked()
        self.prefs.preview_high_quality = self.hq_preview_chk.isChecked()
        self.prefs.auto_check_updates = self.auto_update_chk.isChecked()
        self.doc.touch()
        self.accept()
