#!/usr/bin/env python3
"""
PISHO STUDIO — EDITOR PANEL (Painel Esquerdo)
Editor de texto familiar estilo Word/WordPad sincronizado 1:1 com o Document (SSOT).
"""

from __future__ import annotations

import re
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor,
    QFont,
    QSyntaxHighlighter,
    QTextCharFormat,
    QTextCursor,
    QTextDocument,
)
from PySide6.QtWidgets import (
    QLabel,
    QPlainTextEdit,
    QVBoxLayout,
    QWidget,
)

from pishostudio_app.domain import (
    BlockType,
    Document,
    LogicalPosition,
    ParagraphBlock,
    TextRun,
    parse_mixed_line_to_inlines,
)

PAGE_BREAK_TOKEN = "=== QUEBRA DE PÁGINA ==="


class _MathHighlighter(QSyntaxHighlighter):
    """Realce visual discreto para expressões matemáticas e quebra de página."""

    def __init__(self, doc: QTextDocument):
        super().__init__(doc)
        self._rules = [
            (
                re.compile(r"\(\s*[^()\n]+\s*\)\s*/\s*\(\s*[^()\n]+\s*\)|(?<![A-Za-z0-9_/])\d+\s*/\s*\d+(?![/\d])"),
                QColor("#B02A37"),
                True,
            ),
            (
                re.compile(r"(?:\([^()\n]+\)|[A-Za-z0-9]+)\^(?:\([^()\n]+\)|[A-Za-z0-9]+)|[A-Za-z0-9]+[⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ]+"),
                QColor("#6F42C1"),
                True,
            ),
            (
                re.compile(r"[√∛∜]\s*(?:\([^()\n]+\)|\d+)|sqrt\s*\([^()\n]+\)"),
                QColor("#198754"),
                True,
            ),
            (
                re.compile(r"[×÷±≠≤≥≈≡]"),
                QColor("#173F73"),
                True,
            ),
        ]
        self._break_fmt = QTextCharFormat()
        self._break_fmt.setForeground(QColor("#6C757D"))
        self._break_fmt.setFontItalic(True)

    def highlightBlock(self, text: str) -> None:
        if text.strip() == PAGE_BREAK_TOKEN:
            self.setFormat(0, len(text), self._break_fmt)
            return
        for pattern, color, bold in self._rules:
            fmt = QTextCharFormat()
            fmt.setForeground(color)
            if bold:
                fmt.setFontWeight(QFont.Weight.DemiBold)
            for m in pattern.finditer(text):
                start, end = m.span()
                self.setFormat(start, end - start, fmt)


class EditorPanel(QWidget):
    """Painel esquerdo: edição confortável e sincronizada com o Document."""

    document_edited = Signal()          # Emitido após alterações no conteúdo
    cursor_moved = Signal(int, int)     # block_index, char_offset_in_block

    def __init__(self, parent=None):
        super().__init__(parent)
        self._document: Optional[Document] = None
        self._syncing_from_model = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        header = QLabel("  Documento")
        header.setStyleSheet("font-weight: 600; font-size: 10pt; padding: 4px 2px;")
        layout.addWidget(header)

        self.text_edit = QPlainTextEdit()
        self.text_edit.setObjectName("documentEditor")
        self.text_edit.setFont(QFont("Segoe UI", 12))
        self.text_edit.setPlaceholderText(
            "Comece a digitar ou cole seu texto aqui...\n\n"
            "Dica: digite frações como 1/2 ou (a+b)/(c+d), potências como x^2 e raízes como √49, "
            "ou use os botões da barra matemática acima."
        )
        self.text_edit.setTabStopDistance(32)
        layout.addWidget(self.text_edit, 1)

        self._highlighter = _MathHighlighter(self.text_edit.document())
        self.text_edit.textChanged.connect(self._on_text_changed)
        self.text_edit.cursorPositionChanged.connect(self._on_cursor_changed)

    def set_document(self, doc: Document) -> None:
        self._document = doc
        self._syncing_from_model = True
        try:
            lines = []
            for block in doc.blocks:
                if block.block_type == BlockType.PAGE_BREAK:
                    lines.append(PAGE_BREAK_TOKEN)
                else:
                    lines.append(block.plain_text())
            self.text_edit.setPlainText("\n".join(lines))
        finally:
            self._syncing_from_model = False

    def sync_to_document(self) -> None:
        """Atualiza `Document.blocks` preservando estruturas matemáticas a partir do editor."""
        if self._document is None:
            return
        raw_lines = self.text_edit.toPlainText().split("\n")
        new_blocks = []
        ms = self._document.math
        for ln in raw_lines:
            if ln.strip() == PAGE_BREAK_TOKEN:
                new_blocks.append(ParagraphBlock(block_type=BlockType.PAGE_BREAK, inlines=[]))
            elif not ln.strip():
                new_blocks.append(ParagraphBlock(block_type=BlockType.BLANK_LINE, inlines=[]))
            else:
                inlines = parse_mixed_line_to_inlines(
                    ln,
                    fraction_enabled=ms.fraction_enabled and ms.auto_fraction,
                    power_enabled=ms.power_enabled,
                    root_enabled=ms.root_enabled,
                )
                new_blocks.append(ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=inlines))
        if not new_blocks:
            new_blocks.append(ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=[TextRun("")]))
        self._document.blocks = new_blocks

    def _on_text_changed(self) -> None:
        if self._syncing_from_model or self._document is None:
            return
        self.sync_to_document()
        self._document.touch()
        self.document_edited.emit()

    def _on_cursor_changed(self) -> None:
        if self._syncing_from_model:
            return
        cur = self.text_edit.textCursor()
        self.cursor_moved.emit(cur.blockNumber(), cur.positionInBlock())

    def insert_text_at_cursor(self, text: str) -> None:
        cur = self.text_edit.textCursor()
        cur.insertText(text)
        self.text_edit.setTextCursor(cur)
        self.text_edit.setFocus()

    def insert_page_break(self) -> None:
        cur = self.text_edit.textCursor()
        if cur.positionInBlock() > 0:
            cur.insertText("\n")
        cur.insertText(f"{PAGE_BREAK_TOKEN}\n")
        self.text_edit.setTextCursor(cur)
        self.text_edit.setFocus()

    def focus_logical_position(self, pos: LogicalPosition) -> None:
        """Sincronização reversa: clique no preview posiciona o cursor no editor."""
        doc = self.text_edit.document()
        block = doc.findBlockByNumber(max(0, min(pos.block_index, doc.blockCount() - 1)))
        if not block.isValid():
            return

        # Calcula offset textual aproximado dentro do bloco
        char_off = pos.char_offset
        if self._document and 0 <= pos.block_index < len(self._document.blocks):
            dom_block = self._document.blocks[pos.block_index]
            prefix = 0
            for idx, node in enumerate(dom_block.inlines):
                if idx == pos.node_index:
                    if isinstance(node, TextRun):
                        prefix += min(pos.char_offset, len(node.text))
                    elif pos.sub_slot and hasattr(node, "slot_text") and hasattr(node, pos.sub_slot):
                        prefix += min(pos.sub_offset, len(node.slot_text(pos.sub_slot)))
                    elif pos.char_offset >= 1:
                        prefix += len(ParagraphBlock(inlines=[node]).plain_text())
                    break
                prefix += len(ParagraphBlock(inlines=[node]).plain_text())
            char_off = prefix

        char_off = max(0, min(char_off, len(block.text())))
        cur = QTextCursor(block)
        cur.setPosition(block.position() + char_off)
        self._syncing_from_model = True
        try:
            self.text_edit.setTextCursor(cur)
            self.text_edit.ensureCursorVisible()
            self.text_edit.setFocus()
        finally:
            self._syncing_from_model = False

    def get_current_block_math_expression(self) -> Optional[str]:
        cur = self.text_edit.textCursor()
        return cur.block().text().strip() or None

    def replace_block_text(self, block_index: int, new_text: str) -> None:
        doc = self.text_edit.document()
        block = doc.findBlockByNumber(block_index)
        if not block.isValid():
            return
        cur = QTextCursor(block)
        cur.movePosition(QTextCursor.MoveOperation.EndOfBlock, QTextCursor.MoveMode.KeepAnchor)
        cur.insertText(new_text)
        self.text_edit.setTextCursor(cur)
        self.text_edit.setFocus()

    def stats(self) -> tuple[int, int]:
        txt = self.text_edit.toPlainText().replace(PAGE_BREAK_TOKEN, "")
        words = len(txt.split())
        chars = len(txt.replace("\n", ""))
        return words, chars
