#!/usr/bin/env python3
"""
PISHO STUDIO — DOCUMENT EXPORTERS (PNG 300 DPI + PDF Multipágina A4)
Exportação real com verificação de integridade dos arquivos gerados.

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import io
from pathlib import Path
from typing import Callable, List, Optional

from fpdf import FPDF
from PIL import Image

from engines.page_pipeline import PageRenderPipeline
from engines.paper_models import get_paper_model
from engines.paths import DPI, PAGE_H_PX, PAGE_W_PX
from pishostudio_app.domain.document import Document
from pishostudio_app.domain.planner import DocumentPlan


@dataclass
class ExportResult:
    """Resultado auditável de uma exportação PNG ou PDF."""
    success: bool
    format: str  # "png" | "pdf"
    files: List[str] = field(default_factory=list)
    fisheye_files: List[str] = field(default_factory=list)
    pages_exported: int = 0
    total_real_glyphs: int = 0
    total_fallback_glyphs: int = 0
    fallback_chars: List[str] = field(default_factory=list)
    error: Optional[str] = None


def _sanitize_filename(name: str) -> str:
    safe = "".join(c if c.isalnum() or c in ("-", "_", " ") else "_" for c in name).strip()
    return safe.replace(" ", "_") or "documento"


def export_pages_png(
    doc: Document,
    plan: DocumentPlan,
    pipeline: PageRenderPipeline,
    output_dir: Path,
    page_numbers: Optional[List[int]] = None,
    base_name: Optional[str] = None,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> ExportResult:
    """Exporta páginas em PNG 300 DPI preservando original e gerando _fisheye.png se ativo."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    prefix = _sanitize_filename(base_name or doc.name)
    targets = page_numbers or list(range(1, plan.total_pages + 1))

    result = ExportResult(success=False, format="png")
    total = len(targets)

    model = get_paper_model(doc.render.paper_model)
    for idx, page_num in enumerate(targets, start=1):
        if cancel_check and cancel_check():
            result.error = "Exportação cancelada pelo usuário"
            return result
        if progress_cb:
            progress_cb(idx - 1, total, f"Renderizando página {page_num}/{plan.total_pages}...")

        rendered = pipeline.render_page(
            doc=doc,
            plan=plan,
            page_number=page_num,
            render_scale=1.0,
            apply_paper_naturalization=True,
            apply_ink_texture=True,
            apply_jitter=True,
            apply_postprocess=True,
        )

        out_path = output_dir / f"{prefix}_p{page_num:03d}.png"
        rendered.image.save(out_path, dpi=(DPI, DPI))
        # Verificação de integridade do PNG gravado
        if not out_path.exists() or out_path.stat().st_size == 0:
            raise IOError(f"Arquivo PNG inválido após gravação: {out_path}")
        with Image.open(out_path) as check_img:
            if not doc.render.resize_enabled and check_img.size != (model.width_px, model.height_px):
                raise ValueError(f"Dimensão PNG inesperada em {out_path}: {check_img.size}")

        result.files.append(str(out_path))
        if rendered.fisheye_image is not None:
            fish_path = out_path.with_name(f"{out_path.stem}_fisheye.png")
            rendered.fisheye_image.save(fish_path, dpi=(DPI, DPI))
            if not fish_path.exists() or fish_path.stat().st_size == 0:
                raise IOError(f"Arquivo PNG fisheye inválido após gravação: {fish_path}")
            result.fisheye_files.append(str(fish_path))

        result.pages_exported += 1
        result.total_real_glyphs += rendered.stats.real_glyphs
        result.total_fallback_glyphs += rendered.stats.fallback_glyphs
        for ch in rendered.stats.fallback_chars:
            if ch not in result.fallback_chars:
                result.fallback_chars.append(ch)

    if progress_cb:
        progress_cb(total, total, "Exportação PNG concluída")
    result.success = True
    return result


def export_document_pdf(
    doc: Document,
    plan: DocumentPlan,
    pipeline: PageRenderPipeline,
    output_pdf_path: Path,
    page_numbers: Optional[List[int]] = None,
    use_fisheye_when_enabled: bool = True,
    progress_cb: Optional[Callable[[int, int, str], None]] = None,
    cancel_check: Optional[Callable[[], bool]] = None,
) -> ExportResult:
    """Exporta documento completo (ou páginas selecionadas) para PDF A4 300 DPI via fpdf2."""
    output_pdf_path = Path(output_pdf_path)
    output_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    targets = page_numbers or list(range(1, plan.total_pages + 1))

    result = ExportResult(success=False, format="pdf")
    total = len(targets)

    model = get_paper_model(doc.render.paper_model)
    pdf = FPDF(orientation="P", unit="mm", format=(model.width_mm, model.height_mm))
    pdf.set_auto_page_break(False)

    model = get_paper_model(doc.render.paper_model)
    for idx, page_num in enumerate(targets, start=1):
        if cancel_check and cancel_check():
            result.error = "Exportação cancelada pelo usuário"
            return result
        if progress_cb:
            progress_cb(idx - 1, total, f"Compondo página {page_num} para PDF...")

        rendered = pipeline.render_page(
            doc=doc,
            plan=plan,
            page_number=page_num,
            render_scale=1.0,
            apply_paper_naturalization=True,
            apply_ink_texture=True,
            apply_jitter=True,
            apply_postprocess=True,
        )

        page_img = (
            rendered.fisheye_image
            if (use_fisheye_when_enabled and rendered.fisheye_image is not None)
            else rendered.image
        )
        rgb_img = page_img.convert("RGB")
        buf = io.BytesIO()
        rgb_img.save(buf, format="JPEG", quality=95, dpi=(DPI, DPI))
        buf.seek(0)

        pdf.add_page()
        pdf.image(buf, x=0, y=0, w=model.width_mm, h=model.height_mm)

        result.pages_exported += 1
        result.total_real_glyphs += rendered.stats.real_glyphs
        result.total_fallback_glyphs += rendered.stats.fallback_glyphs
        for ch in rendered.stats.fallback_chars:
            if ch not in result.fallback_chars:
                result.fallback_chars.append(ch)

    pdf.output(str(output_pdf_path))

    # Validação de integridade do PDF gerado
    if not output_pdf_path.exists() or output_pdf_path.stat().st_size < 1024:
        raise IOError(f"Arquivo PDF inválido ou vazio: {output_pdf_path}")
    header = output_pdf_path.read_bytes()[:5]
    if header != b"%PDF-":
        raise IOError(f"Cabeçalho PDF inválido em {output_pdf_path}: {header!r}")
    if len(pdf.pages) != len(targets):
        raise ValueError(f"Contagem de páginas PDF divergente: {len(pdf.pages)} != {len(targets)}")

    result.files.append(str(output_pdf_path))
    if progress_cb:
        progress_cb(total, total, "Exportação PDF concluída")
    result.success = True
    return result
