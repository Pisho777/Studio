#!/usr/bin/env python3
"""
PISHO STUDIO — MATH DIALOGS
Diálogos intuitivos para inserir e editar frações, potências, raízes e expressões combinadas.
"""

from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from pishostudio_app.domain import MathParseError, parse_math_expression


class MathInsertDialog(QDialog):
    """Diálogo unificado para inserção e edição de expressões matemáticas."""

    def __init__(self, initial_mode: str = "fraction", initial_expr: str = "", parent=None):
        super().__init__(parent)
        self.setWindowTitle("Inserir / Editar Expressão Matemática")
        self.setMinimumWidth(440)
        self._result_expression = ""

        layout = QVBoxLayout(self)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        # Aba 1: Fração
        frac_tab = QWidget()
        frac_form = QFormLayout(frac_tab)
        self.frac_num = QLineEdit()
        self.frac_num.setPlaceholderText("Ex: 1, a+b, 1/2")
        self.frac_den = QLineEdit()
        self.frac_den.setPlaceholderText("Ex: 2, c+d, 3/4")
        frac_form.addRow("Numerador:", self.frac_num)
        frac_form.addRow("Denominador:", self.frac_den)
        self.tabs.addTab(frac_tab, "Fração (a/b)")

        # Aba 2: Potência
        pow_tab = QWidget()
        pow_form = QFormLayout(pow_tab)
        self.pow_base = QLineEdit()
        self.pow_base.setPlaceholderText("Ex: x, (a-b), 2")
        self.pow_exp = QLineEdit()
        self.pow_exp.setPlaceholderText("Ex: 2, n+1, 3")
        pow_form.addRow("Base:", self.pow_base)
        pow_form.addRow("Expoente:", self.pow_exp)
        self.tabs.addTab(pow_tab, "Potência (x^n)")

        # Aba 3: Raiz
        root_tab = QWidget()
        root_form = QFormLayout(root_tab)
        self.root_idx = QLineEdit()
        self.root_idx.setPlaceholderText("Vazio para raiz quadrada, ou 3, 4...")
        self.root_rad = QLineEdit()
        self.root_rad.setPlaceholderText("Ex: 49, x^2 + 1/4")
        root_form.addRow("Índice:", self.root_idx)
        root_form.addRow("Radicando:", self.root_rad)
        self.tabs.addTab(root_tab, "Raiz (√)")

        # Aba 4: Expressão Livre / Combinada
        expr_tab = QWidget()
        expr_layout = QVBoxLayout(expr_tab)
        expr_layout.addWidget(QLabel("Digite qualquer expressão combinada:"))
        self.expr_edit = QLineEdit()
        self.expr_edit.setPlaceholderText("Ex: (a+b)/(c+d) = x^2 + √49")
        expr_layout.addWidget(self.expr_edit)

        quick_row = QHBoxLayout()
        for sym in ("√", "∛", "×", "÷", "±", "≠", "≤", "≥", "^", "/"):
            b = QPushButton(sym)
            b.setFixedWidth(34)
            b.clicked.connect(lambda _=False, s=sym: self.expr_edit.insert(s))
            quick_row.addWidget(b)
        quick_row.addStretch()
        expr_layout.addLayout(quick_row)

        self.expr_status = QLabel("")
        self.expr_status.setWordWrap(True)
        expr_layout.addWidget(self.expr_status)
        self.tabs.addTab(expr_tab, "Expressão Combinada")

        # Pré-preenchimento se edição
        mode_map = {"fraction": 0, "power": 1, "root": 2, "expression": 3}
        self.tabs.setCurrentIndex(mode_map.get(initial_mode, 0))
        if initial_expr:
            self._prefill(initial_mode, initial_expr)

        self.expr_edit.textChanged.connect(self._validate_free_expr)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._on_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _prefill(self, mode: str, expr: str) -> None:
        if mode == "fraction" and "/" in expr:
            parts = expr.split("/", 1)
            self.frac_num.setText(parts[0].strip())
            self.frac_den.setText(parts[1].strip())
        elif mode == "power" and "^" in expr:
            parts = expr.split("^", 1)
            self.pow_base.setText(parts[0].strip())
            self.pow_exp.setText(parts[1].strip())
        elif mode == "root" and "√" in expr:
            parts = expr.split("√", 1)
            self.root_idx.setText(parts[0].strip())
            self.root_rad.setText(parts[1].strip())
        else:
            self.tabs.setCurrentIndex(3)
            self.expr_edit.setText(expr)

    def _validate_free_expr(self, text: str) -> None:
        if not text.strip():
            self.expr_status.setText("")
            return
        try:
            parse_math_expression(text)
            self.expr_status.setStyleSheet("color: #1E7E34;")
            self.expr_status.setText("Expressão matemática válida.")
        except MathParseError as exc:
            self.expr_status.setStyleSheet("color: #B02A37;")
            self.expr_status.setText(f"Aviso de sintaxe: {exc.message}")

    def _compose_expression(self) -> Optional[str]:
        idx = self.tabs.currentIndex()
        if idx == 0:
            num = self.frac_num.text().strip()
            den = self.frac_den.text().strip()
            if not num or not den:
                return None
            n_str = f"({num})" if any(op in num for op in "+-×÷/ ") else num
            d_str = f"({den})" if any(op in den for op in "+-×÷/ ") else den
            return f"{n_str}/{d_str}"
        if idx == 1:
            base = self.pow_base.text().strip()
            exp = self.pow_exp.text().strip()
            if not base or not exp:
                return None
            b_str = f"({base})" if any(op in base for op in "+-×÷/ ") and not (base.startswith("(") and base.endswith(")")) else base
            e_str = f"({exp})" if any(op in exp for op in "+-×÷/ ") else exp
            return f"{b_str}^{e_str}"
        if idx == 2:
            r_idx = self.root_idx.text().strip()
            rad = self.root_rad.text().strip()
            if not rad:
                return None
            sym = "∛" if r_idx == "3" else ("∜" if r_idx == "4" else "√")
            r_str = f"({rad})" if any(op in rad for op in "+-×÷/^ ") else rad
            return f"{sym}{r_str}"
        txt = self.expr_edit.text().strip()
        return txt or None

    def _on_accept(self) -> None:
        expr = self._compose_expression()
        if expr:
            self._result_expression = expr
            self.accept()

    def result_expression(self) -> str:
        return self._result_expression
