#!/usr/bin/env python3
"""
PISHO STUDIO — PREVIEW & EXPORT RENDER SERVICE
Execução assíncrona via QThreadPool + QRunnable + WorkerSignals(QObject).

Recursos:
- Cache por página (page_number, content_hash, settings_hash, render_scale, quality)
- Priorização da página visível
- Cancelamento e descarte de resultados obsoletos via request_id monotônico
- Exportação PNG e PDF em segundo plano sem congelar a interface
"""

from __future__ import annotations

import copy
import hashlib
import json
import logging
from pathlib import Path
import threading
from typing import Callable, Dict, List, Optional, Tuple

from PIL import Image
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal
from PySide6.QtGui import QImage

from engines.exporters import ExportResult, export_document_pdf, export_pages_png
from engines.page_pipeline import PageRenderPipeline
from engines.raster_composer import CompositionStats
from pishostudio_app.domain import Document, DocumentPlan

logger = logging.getLogger(__name__)


def pil_to_qimage(pil_img: Image.Image) -> QImage:
    """Converte PIL Image em QImage RGBA8888 com cópia segura de memória."""
    rgba = pil_img.convert("RGBA")
    data = rgba.tobytes("raw", "RGBA")
    qimg = QImage(data, rgba.width, rgba.height, rgba.width * 4, QImage.Format.Format_RGBA8888)
    return qimg.copy()


class _WorkerSignals(QObject):
    page_ready = Signal(int, int, object, object)  # request_id, page_number, QImage, CompositionStats
    page_failed = Signal(int, int, str)            # request_id, page_number, error
    export_progress = Signal(int, int, str)        # current, total, stage
    export_finished = Signal(object)               # ExportResult
    export_failed = Signal(str)                    # error


class _PreviewPageTask(QRunnable):
    def __init__(
        self,
        request_id: int,
        page_number: int,
        doc: Document,
        plan: DocumentPlan,
        pipeline: PageRenderPipeline,
        render_scale: float,
        high_quality: bool,
        cache_key: str,
        is_stale_fn: Callable[[int], bool],
        store_cache_fn: Callable[[str, QImage, CompositionStats], None],
        signals: _WorkerSignals,
    ):
        super().__init__()
        self.setAutoDelete(True)
        self.request_id = request_id
        self.page_number = page_number
        self.doc = doc
        self.plan = plan
        self.pipeline = pipeline
        self.render_scale = render_scale
        self.high_quality = high_quality
        self.cache_key = cache_key
        self.is_stale_fn = is_stale_fn
        self.store_cache_fn = store_cache_fn
        self.signals = signals

    def run(self) -> None:
        if self.is_stale_fn(self.request_id):
            return
        try:
            rendered = self.pipeline.render_page(
                doc=self.doc,
                plan=self.plan,
                page_number=self.page_number,
                render_scale=self.render_scale,
                apply_paper_naturalization=self.high_quality,
                apply_ink_texture=self.high_quality,
                apply_jitter=True,
                apply_postprocess=self.doc.render.fisheye_enabled,
            )
            if self.is_stale_fn(self.request_id):
                return
            display_img = rendered.fisheye_image if rendered.fisheye_image is not None else rendered.image
            qimg = pil_to_qimage(display_img)
            self.store_cache_fn(self.cache_key, qimg, rendered.stats)
            if not self.is_stale_fn(self.request_id):
                try:
                    self.signals.page_ready.emit(self.request_id, self.page_number, qimg, rendered.stats)
                except RuntimeError:
                    pass
        except Exception as exc:
            logger.exception("Erro ao renderizar preview da página %s", self.page_number)
            if not self.is_stale_fn(self.request_id):
                try:
                    self.signals.page_failed.emit(self.request_id, self.page_number, str(exc))
                except RuntimeError:
                    pass


class _ExportTask(QRunnable):
    def __init__(
        self,
        fmt: str,
        doc: Document,
        plan: DocumentPlan,
        pipeline: PageRenderPipeline,
        target_path: Path,
        page_numbers: Optional[List[int]],
        cancel_flag: threading.Event,
        signals: _WorkerSignals,
    ):
        super().__init__()
        self.setAutoDelete(True)
        self.fmt = fmt
        self.doc = doc
        self.plan = plan
        self.pipeline = pipeline
        self.target_path = Path(target_path)
        self.page_numbers = page_numbers
        self.cancel_flag = cancel_flag
        self.signals = signals

    def run(self) -> None:
        try:
            def on_prog(cur: int, tot: int, stage: str) -> None:
                self.signals.export_progress.emit(cur, tot, stage)

            if self.fmt == "png":
                res = export_pages_png(
                    doc=self.doc,
                    plan=self.plan,
                    pipeline=self.pipeline,
                    output_dir=self.target_path,
                    page_numbers=self.page_numbers,
                    progress_cb=on_prog,
                    cancel_check=self.cancel_flag.is_set,
                )
            else:
                res = export_document_pdf(
                    doc=self.doc,
                    plan=self.plan,
                    pipeline=self.pipeline,
                    output_pdf_path=self.target_path,
                    page_numbers=self.page_numbers,
                    progress_cb=on_prog,
                    cancel_check=self.cancel_flag.is_set,
                )
            self.signals.export_finished.emit(res)
        except Exception as exc:
            logger.exception("Erro na exportação %s", self.fmt)
            self.signals.export_failed.emit(str(exc))


class PreviewRenderService(QObject):
    """Gerencia cache incremental de preview e exportação assíncrona em segundo plano."""

    page_ready = Signal(int, object, object)     # page_number, QImage, CompositionStats
    page_failed = Signal(int, str)               # page_number, error
    processing_changed = Signal(bool)            # True enquanto há páginas pendentes
    export_progress = Signal(int, int, str)
    export_finished = Signal(object)             # ExportResult
    export_failed = Signal(str)

    MAX_CACHE_ENTRIES = 48

    def __init__(self, pipeline: Optional[PageRenderPipeline] = None, parent: Optional[QObject] = None):
        super().__init__(parent)
        self.pipeline = pipeline or PageRenderPipeline()
        self.pool = QThreadPool.globalInstance()

        self._lock = threading.Lock()
        self._request_id = 0
        self._pending_pages: set[int] = set()
        self._page_cache: Dict[str, Tuple[QImage, CompositionStats]] = {}
        self._export_cancel = threading.Event()

        self._signals = _WorkerSignals()
        self._signals.page_ready.connect(self._on_worker_page_ready)
        self._signals.page_failed.connect(self._on_worker_page_failed)
        self._signals.export_progress.connect(self.export_progress)
        self._signals.export_finished.connect(self.export_finished)
        self._signals.export_failed.connect(self.export_failed)

    def _compute_cache_key(
        self,
        doc: Document,
        plan: DocumentPlan,
        page_number: int,
        render_scale: float,
        high_quality: bool,
    ) -> str:
        page_plan = plan.pages[page_number - 1]
        lines_sig = [
            (
                ln.line_index_on_page,
                ln.baseline_y_px,
                [(e.kind, e.text, e.x_px, e.width_px) for e in ln.elements],
            )
            for ln in page_plan.lines
        ]
        tables_sig = [
            (t.x_px, t.y_px, t.width_px, t.height_px, [(c.row_index, c.col_index, c.content_x_px, len(c.inlines)) for c in t.cells])
            for t in getattr(page_plan, "tables", ())
        ]
        rules_sig = [
            (r.x0_px, r.y0_px, r.x1_px, r.y1_px)
            for r in getattr(page_plan, "rules", ())
        ]
        payload = json.dumps(
            {
                "page": page_number,
                "lines": lines_sig,
                "tables": tables_sig,
                "rules": rules_sig,
                "writing": doc.writing.to_dict(),
                "render": doc.render.to_dict(),
                "scale": round(render_scale, 3),
                "hq": high_quality,
            },
            sort_keys=True,
            ensure_ascii=False,
        )
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    def clear_cache(self) -> None:
        with self._lock:
            self._page_cache.clear()

    def _store_cache(self, key: str, qimg: QImage, stats: CompositionStats) -> None:
        with self._lock:
            if len(self._page_cache) >= self.MAX_CACHE_ENTRIES:
                # Remove a entrada mais antiga
                first_key = next(iter(self._page_cache))
                del self._page_cache[first_key]
            self._page_cache[key] = (qimg, stats)

    def _is_stale(self, req_id: int) -> bool:
        with self._lock:
            return req_id != self._request_id

    def request_preview(
        self,
        doc: Document,
        plan: DocumentPlan,
        visible_page: int = 1,
        render_scale: float = 0.38,
        high_quality: bool = False,
        max_prefetch_distance: int = 1,
    ) -> None:
        """
        Agenda atualização do preview dando prioridade à página visível e adjacentes.
        Descarta automaticamente requisições de revisões anteriores.
        """
        if plan.total_pages == 0:
            return

        doc_snapshot = copy.deepcopy(doc)
        visible_page = max(1, min(visible_page, plan.total_pages))

        # Ordem de prioridade: página visível -> adjacentes -> restantes até limite
        ordered_pages: List[int] = [visible_page]
        for dist in range(1, plan.total_pages):
            if dist <= max_prefetch_distance or plan.total_pages <= 5:
                if visible_page + dist <= plan.total_pages:
                    ordered_pages.append(visible_page + dist)
                if visible_page - dist >= 1:
                    ordered_pages.append(visible_page - dist)

        with self._lock:
            self._request_id += 1
            req_id = self._request_id
            self._pending_pages.clear()

        to_schedule: List[Tuple[int, str]] = []
        for p_num in ordered_pages:
            key = self._compute_cache_key(doc_snapshot, plan, p_num, render_scale, high_quality)
            with self._lock:
                cached = self._page_cache.get(key)
            if cached is not None:
                qimg, stats = cached
                self.page_ready.emit(p_num, qimg, stats)
            else:
                to_schedule.append((p_num, key))

        if not to_schedule:
            self.processing_changed.emit(False)
            return

        with self._lock:
            for p_num, _ in to_schedule:
                self._pending_pages.add(p_num)
        self.processing_changed.emit(True)

        for p_num, key in to_schedule:
            task = _PreviewPageTask(
                request_id=req_id,
                page_number=p_num,
                doc=doc_snapshot,
                plan=plan,
                pipeline=self.pipeline,
                render_scale=render_scale,
                high_quality=high_quality,
                cache_key=key,
                is_stale_fn=self._is_stale,
                store_cache_fn=self._store_cache,
                signals=self._signals,
            )
            self.pool.start(task, priority=10 if p_num == visible_page else 0)

    def _on_worker_page_ready(self, req_id: int, page_num: int, qimg: QImage, stats: CompositionStats) -> None:
        if self._is_stale(req_id):
            return
        with self._lock:
            self._pending_pages.discard(page_num)
            still_busy = len(self._pending_pages) > 0
        self.page_ready.emit(page_num, qimg, stats)
        self.processing_changed.emit(still_busy)

    def _on_worker_page_failed(self, req_id: int, page_num: int, error: str) -> None:
        if self._is_stale(req_id):
            return
        with self._lock:
            self._pending_pages.discard(page_num)
            still_busy = len(self._pending_pages) > 0
        self.page_failed.emit(page_num, error)
        self.processing_changed.emit(still_busy)

    def start_export(
        self,
        fmt: str,
        doc: Document,
        plan: DocumentPlan,
        target_path: Path,
        page_numbers: Optional[List[int]] = None,
    ) -> None:
        self._export_cancel.clear()
        task = _ExportTask(
            fmt=fmt,
            doc=copy.deepcopy(doc),
            plan=plan,
            pipeline=self.pipeline,
            target_path=target_path,
            page_numbers=page_numbers,
            cancel_flag=self._export_cancel,
            signals=self._signals,
        )
        self.pool.start(task, priority=5)

    def cancel_export(self) -> None:
        self._export_cancel.set()
