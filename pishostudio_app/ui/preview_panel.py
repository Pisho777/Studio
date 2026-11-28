#!/usr/bin/env python3
"""
PISHO STUDIO — PREVIEW PANEL (Painel Direito)
Exibe páginas A4 manuscritas com atualização incremental assíncrona,
zoom, navegação e sincronização bidirecional com o editor.
"""

from __future__ import annotations

from typing import Dict, List, Optional

from PySide6.QtCore import Qt, QRect, Signal
from PySide6.QtGui import QColor, QImage, QMouseEvent, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from engines.paper_models import get_paper_model
from engines.paths import PAGE_H_PX, PAGE_W_PX
from pishostudio_app.domain import DocumentPlan, LogicalPosition


class _PageWidget(QWidget):
    """Exibe uma única página manuscrita com suporte a clique e destaque de cursor."""

    clicked = Signal(int, int, int)        # page_number, x_page_px, y_page_px
    double_clicked = Signal(int, int, int) # page_number, x_page_px, y_page_px

    def __init__(self, page_number: int, page_w: int = PAGE_W_PX, page_h: int = PAGE_H_PX, parent=None):
        super().__init__(parent)
        self.page_number = page_number
        self._page_w = page_w
        self._page_h = page_h
        self._pixmap: Optional[QPixmap] = None
        self._zoom: float = 0.35
        self._highlight_rect_page: Optional[QRect] = None
        self._update_fixed_size()

    def set_page_dimensions(self, page_w: int, page_h: int) -> None:
        if page_w != self._page_w or page_h != self._page_h:
            self._page_w = max(100, int(page_w))
            self._page_h = max(100, int(page_h))
            self._update_fixed_size()
            self.update()

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(0.15, min(1.5, zoom))
        self._update_fixed_size()
        self.update()

    def _update_fixed_size(self) -> None:
        w = max(120, int(round(self._page_w * self._zoom)))
        h = max(160, int(round(self._page_h * self._zoom)))
        self.setFixedSize(w, h)

    def set_image(self, qimg: QImage) -> None:
        self._pixmap = QPixmap.fromImage(qimg)
        self.update()

    def set_highlight_rect(self, rect_page: Optional[QRect]) -> None:
        self._highlight_rect_page = rect_page
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)

        rect = self.rect()
        if self._pixmap is not None and not self._pixmap.isNull():
            painter.drawPixmap(rect, self._pixmap)
        else:
            painter.fillRect(rect, QColor("#F5F0E3"))
            painter.setPen(QColor("#7A756A"))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, f"Compondo página {self.page_number}...")

        if self._highlight_rect_page is not None:
            r = self._highlight_rect_page
            scaled = QRect(
                int(round(r.x() * self._zoom)),
                int(round(r.y() * self._zoom)),
                max(8, int(round(r.width() * self._zoom))),
                max(10, int(round(r.height() * self._zoom))),
            )
            painter.fillRect(scaled, QColor(23, 63, 115, 28))
            painter.setPen(QPen(QColor(23, 63, 115, 110), 1))
            painter.drawRect(scaled)

        painter.setPen(QPen(QColor(0, 0, 0, 45), 1))
        painter.drawRect(rect.adjusted(0, 0, -1, -1))
        painter.end()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            px = int(round(event.position().x() / max(self._zoom, 0.01)))
            py = int(round(event.position().y() / max(self._zoom, 0.01)))
            self.clicked.emit(self.page_number, px, py)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            px = int(round(event.position().x() / max(self._zoom, 0.01)))
            py = int(round(event.position().y() / max(self._zoom, 0.01)))
            self.double_clicked.emit(self.page_number, px, py)
        super().mouseDoubleClickEvent(event)


class PreviewPanel(QWidget):
    """Painel direito: visualização contínua de páginas manuscritas A4."""

    preview_clicked = Signal(object)           # LogicalPosition
    math_double_clicked = Signal(object, str)  # LogicalPosition, expression text
    current_page_changed = Signal(int)
    zoom_changed = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._zoom: float = 0.35
        self._fit_width: bool = True
        self._plan: Optional[DocumentPlan] = None
        self._planner = None
        self._page_widgets: Dict[int, _PageWidget] = {}
        self._current_page = 1

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        # Cabeçalho compacto do preview
        bar = QHBoxLayout()
        bar.setContentsMargins(4, 2, 4, 2)
        title = QLabel("Preview Manuscrito")
        title.setStyleSheet("font-weight: 600; font-size: 10pt;")
        bar.addWidget(title)
        bar.addStretch()

        self.prev_btn = QPushButton("◀")
        self.prev_btn.setFixedWidth(30)
        self.prev_btn.clicked.connect(lambda: self.scroll_to_page(self._current_page - 1))
        bar.addWidget(self.prev_btn)

        self.page_badge = QLabel("Pág. 1 / 1")
        bar.addWidget(self.page_badge)

        self.next_btn = QPushButton("▶")
        self.next_btn.setFixedWidth(30)
        self.next_btn.clicked.connect(lambda: self.scroll_to_page(self._current_page + 1))
        bar.addWidget(self.next_btn)

        bar.addSpacing(10)
        self.zoom_out_btn = QPushButton("−")
        self.zoom_out_btn.setFixedWidth(28)
        self.zoom_out_btn.clicked.connect(self.zoom_out)
        bar.addWidget(self.zoom_out_btn)

        self.zoom_label = QLabel("35%")
        self.zoom_label.setMinimumWidth(42)
        self.zoom_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bar.addWidget(self.zoom_label)

        self.zoom_in_btn = QPushButton("+")
        self.zoom_in_btn.setFixedWidth(28)
        self.zoom_in_btn.clicked.connect(self.zoom_in)
        bar.addWidget(self.zoom_in_btn)

        self.fit_btn = QPushButton("Ajustar")
        self.fit_btn.setCheckable(True)
        self.fit_btn.setChecked(True)
        self.fit_btn.toggled.connect(self.set_fit_to_width)
        bar.addWidget(self.fit_btn)

        layout.addLayout(bar)

        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("previewScroll")
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.scroll_area, 1)

        self._container = QWidget()
        self._pages_layout = QVBoxLayout(self._container)
        self._pages_layout.setContentsMargins(18, 18, 18, 28)
        self._pages_layout.setSpacing(22)
        self._pages_layout.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        self._pages_layout.addStretch()
        self.scroll_area.setWidget(self._container)

        self.scroll_area.verticalScrollBar().valueChanged.connect(self._on_scrolled)

    def set_plan(self, plan: DocumentPlan, planner) -> None:
        self._plan = plan
        self._planner = planner
        total = max(1, plan.total_pages)

        # Ajusta quantidade de widgets de página sem recriar desnecessariamente
        existing = sorted(self._page_widgets.keys())
        if existing != list(range(1, total + 1)):
            for w in self._page_widgets.values():
                self._pages_layout.removeWidget(w)
                w.deleteLater()
            self._page_widgets.clear()

            # Remove stretch final e readiciona depois das páginas
            while self._pages_layout.count() > 0:
                item = self._pages_layout.takeAt(0)
                if item.widget():
                    item.widget().deleteLater()

            for p_num in range(1, total + 1):
                pw = _PageWidget(p_num, plan.page_width_px, plan.page_height_px)
                pw.set_zoom(self._zoom)
                pw.clicked.connect(self._on_page_clicked)
                pw.double_clicked.connect(self._on_page_double_clicked)
                self._page_widgets[p_num] = pw
                self._pages_layout.addWidget(pw, 0, Qt.AlignmentFlag.AlignHCenter)
            self._pages_layout.addStretch()
        else:
            for pw in self._page_widgets.values():
                pw.set_page_dimensions(plan.page_width_px, plan.page_height_px)

        if self._fit_width:
            avail = max(240, self.scroll_area.viewport().width() - 56)
            self.set_zoom(avail / float(max(1, plan.page_width_px)))

        self._current_page = max(1, min(self._current_page, total))
        self.page_badge.setText(f"Pág. {self._current_page} / {total}")

    def update_page_image(self, page_number: int, qimg: QImage) -> None:
        pw = self._page_widgets.get(page_number)
        if pw is not None:
            pw.set_image(qimg)

    def highlight_editor_block(self, block_index: int) -> None:
        if not self._plan:
            return
        for p_num, pw in self._page_widgets.items():
            pw.set_highlight_rect(None)
        for page in self._plan.pages:
            for ln in page.lines:
                if ln.block_index == block_index and not ln.is_empty:
                    pw = self._page_widgets.get(page.page_number)
                    if pw is not None:
                        model = get_paper_model(self._plan.paper_model)
                        top = ln.baseline_y_px - ln.ascent_px - 6
                        height = ln.ascent_px + ln.descent_px + 12
                        hx = max(0, model.writing_area_left - 12)
                        hw = (model.writing_area_right - model.writing_area_left) + 24
                        pw.set_highlight_rect(QRect(hx, max(0, top), hw, max(32, height)))
                    return

    def _on_page_clicked(self, page_number: int, x_px: int, y_px: int) -> None:
        if not self._plan or not self._planner:
            return
        pos = self._planner.hit_test(self._plan, page_number, x_px, y_px)
        self.preview_clicked.emit(pos)

    def _on_page_double_clicked(self, page_number: int, x_px: int, y_px: int) -> None:
        if not self._plan or not self._planner:
            return
        pos = self._planner.hit_test(self._plan, page_number, x_px, y_px)
        if page_number <= len(self._plan.pages):
            for ln in self._plan.pages[page_number - 1].lines:
                for elem in ln.elements:
                    if elem.block_index == pos.block_index and elem.node_index == pos.node_index and elem.kind in ("fraction", "power", "root"):
                        self.math_double_clicked.emit(pos, elem.text)
                        return

    def current_page(self) -> int:
        return self._current_page

    def zoom(self) -> float:
        return self._zoom

    def set_zoom(self, zoom: float) -> None:
        self._zoom = max(0.18, min(1.25, zoom))
        self.zoom_label.setText(f"{int(round(self._zoom * 100))}%")
        for pw in self._page_widgets.values():
            pw.set_zoom(self._zoom)
        self.zoom_changed.emit(self._zoom)

    def zoom_in(self) -> None:
        self.fit_btn.setChecked(False)
        self.set_zoom(self._zoom + 0.06)

    def zoom_out(self) -> None:
        self.fit_btn.setChecked(False)
        self.set_zoom(self._zoom - 0.06)

    def set_fit_to_width(self, enabled: bool) -> None:
        self._fit_width = enabled
        if enabled:
            pw_ref = self._plan.page_width_px if self._plan else PAGE_W_PX
            avail = max(240, self.scroll_area.viewport().width() - 56)
            self.set_zoom(avail / float(max(1, pw_ref)))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self._fit_width:
            pw_ref = self._plan.page_width_px if self._plan else PAGE_W_PX
            avail = max(240, self.scroll_area.viewport().width() - 56)
            self.set_zoom(avail / float(max(1, pw_ref)))

    def scroll_to_page(self, page_number: int) -> None:
        if not self._page_widgets:
            return
        target = max(1, min(page_number, len(self._page_widgets)))
        pw = self._page_widgets.get(target)
        if pw is not None:
            self.scroll_area.ensureWidgetVisible(pw, 0, 20)
            self._current_page = target
            self.page_badge.setText(f"Pág. {target} / {len(self._page_widgets)}")
            self.current_page_changed.emit(target)

    def _on_scrolled(self) -> None:
        if not self._page_widgets:
            return
        vp_center = self.scroll_area.verticalScrollBar().value() + self.scroll_area.viewport().height() // 2
        closest = 1
        best_dist = 10**9
        for p_num, pw in self._page_widgets.items():
            cy = pw.y() + pw.height() // 2
            d = abs(cy - vp_center)
            if d < best_dist:
                best_dist = d
                closest = p_num
        if closest != self._current_page:
            self._current_page = closest
            self.page_badge.setText(f"Pág. {closest} / {len(self._page_widgets)}")
            self.current_page_changed.emit(closest)
