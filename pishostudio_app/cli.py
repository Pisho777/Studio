#!/usr/bin/env python3
"""
PISHO STUDIO — HEADLESS CLI & DOCUMENT VALIDATOR
Permite construir `.pisho` a partir de texto estruturado, validar glifos/páginas
e exportar PDF/PNG em lote sem abrir interface gráfica.
"""

from __future__ import annotations

import argparse
import ctypes
from dataclasses import asdict, dataclass
import glob
import json
import os
from pathlib import Path
import sys
from typing import Any, Callable, Dict, List, Optional

from PIL import Image

from engines.exporters import export_document_pdf, export_pages_png
from engines.glyph_store import GlyphStore
from engines.page_pipeline import PageRenderPipeline
from engines.paper_models import list_paper_models
from engines.paths import DPI
from pishostudio_app.domain import (
    BlockType,
    Document,
    DocumentPlanner,
    create_document_from_text,
)


@dataclass(frozen=True)
class ValidationReport:
    """Relatório estruturado de validação de um documento `.pisho` ou `.txt`."""
    file: str
    paper_model: str
    total_pages: int
    total_blocks: int
    tables_count: int
    column_sections_count: int
    missing_chars: List[str]
    missing_by_page: Dict[int, List[str]]
    warnings: List[str]
    errors: List[str]

    @property
    def ok(self) -> bool:
        return len(self.errors) == 0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["ok"] = self.ok
        d["missing_by_page"] = {str(k): v for k, v in self.missing_by_page.items()}
        return d


def attach_parent_console_if_needed() -> None:
    """Anexa ao console pai no Windows quando EXE (`console=False`) e garante stdio UTF-8 seguro."""
    if os.name == "nt" and (sys.stdout is None or sys.stderr is None):
        try:
            kernel32 = ctypes.windll.kernel32
            if kernel32.AttachConsole(-1):
                if sys.stdout is None:
                    sys.stdout = open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1)
                if sys.stderr is None:
                    sys.stderr = open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1)
        except Exception:
            pass

    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def _print_json(payload: Dict[str, Any]) -> None:
    print(json.dumps(payload, indent=2, ensure_ascii=True))


def expand_input_paths(patterns: List[str]) -> List[Path]:
    """Expande padrões glob (ex: *.txt) preservando caminhos literais existentes."""
    resolved: List[Path] = []
    seen: set[Path] = set()
    for pat in patterns:
        p = Path(pat)
        if p.exists():
            rp = p.resolve()
            if rp not in seen:
                seen.add(rp)
                resolved.append(p)
            continue
        matches = sorted(glob.glob(pat))
        if matches:
            for m in matches:
                mp = Path(m)
                rmp = mp.resolve()
                if rmp not in seen:
                    seen.add(rmp)
                    resolved.append(mp)
        else:
            resolved.append(p)
    return resolved


def load_any_document(
    path: Path,
    paper_model: Optional[str] = None,
    paper_profile: Optional[str] = None,
) -> Document:
    """Carrega `.pisho`/`.json` ou converte `.txt`/`.md` via parser único."""
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Arquivo não encontrado: {path}")

    if path.suffix.lower() in (".pisho", ".json"):
        doc = Document.from_json(path.read_text(encoding="utf-8"))
        doc.modified = False
    else:
        raw = path.read_text(encoding="utf-8")
        doc = create_document_from_text(
            raw,
            name=path.stem,
            paper_model=paper_model or "agenda",
            smart_latex=True,
            auto_detect_tables=True,
        )
        doc.modified = False

    if paper_model:
        doc.render.paper_model = paper_model
    if paper_profile:
        doc.render.paper_profile = paper_profile
    return doc


def validate_document(
    doc: Document,
    file_label: str,
    glyph_store: Optional[GlyphStore] = None,
) -> ValidationReport:
    """Valida paginação, glifos reais por página, tabelas, colunas e linhas em branco."""
    gs = glyph_store or GlyphStore()
    planner = DocumentPlanner(glyph_store=gs)
    plan = planner.plan_document(doc)

    missing_by_page: Dict[int, set[str]] = {}
    for page in plan.pages:
        pg_miss: set[str] = set()
        for ln in page.lines:
            for el in ln.elements:
                pg_miss.update(el.missing_chars)
        for tbl in page.tables:
            for cell in tbl.cells:
                seq = planner.metrics.measure_inlines(
                    list(cell.inlines),
                    doc.writing.global_scale,
                    doc.writing.letter_spacing_px,
                    doc.writing.word_spacing_px,
                )
                for item in seq.items:
                    pg_miss.update(item.missing_chars)
        if pg_miss:
            missing_by_page[page.page_number] = pg_miss

    warnings: List[str] = []
    errors: List[str] = []

    for pg_num, chars in sorted(missing_by_page.items()):
        joined = ", ".join(f"{ch!r} (U+{ord(ch):04X})" for ch in sorted(chars))
        warnings.append(f"Página {pg_num} possui caractere(s) sem glifo real (fallback TTF): {joined}")

    # Verifica colunas abertas sem === FIM COLUNAS === e tabelas vazias
    open_cols = 0
    consecutive_blanks = 0
    max_consecutive_blanks = 0
    tables_count = 0
    column_sections_count = 0

    for idx, blk in enumerate(doc.blocks):
        if blk.block_type == BlockType.BLANK_LINE:
            consecutive_blanks += 1
            max_consecutive_blanks = max(max_consecutive_blanks, consecutive_blanks)
        else:
            consecutive_blanks = 0

        if blk.block_type == BlockType.COLUMNS_START:
            column_sections_count += 1
            open_cols += 1
        elif blk.block_type == BlockType.COLUMNS_END:
            if open_cols == 0:
                errors.append(f"Bloco {idx}: '=== FIM COLUNAS ===' sem abertura correspondente.")
            else:
                open_cols -= 1
        elif blk.block_type == BlockType.TABLE:
            tables_count += 1
            if blk.table is None or blk.table.num_rows == 0 or blk.table.num_cols == 0:
                errors.append(f"Bloco {idx}: tabela vazia sem linhas/colunas válidas.")

    if open_cols > 0:
        errors.append("Seção '=== COLUNAS ===' sem '=== FIM COLUNAS ===' correspondente.")
    if max_consecutive_blanks >= 4:
        warnings.append(
            f"Há {max_consecutive_blanks} linhas em branco consecutivas; considere reduzir espaçamentos ou usar colunas."
        )

    return ValidationReport(
        file=file_label,
        paper_model=doc.render.paper_model,
        total_pages=plan.total_pages,
        total_blocks=len(doc.blocks),
        tables_count=tables_count,
        column_sections_count=column_sections_count,
        missing_chars=list(plan.missing_chars),
        missing_by_page={k: sorted(v) for k, v in sorted(missing_by_page.items())},
        warnings=warnings,
        errors=errors,
    )


def _parse_pages_arg(pages_str: Optional[str]) -> Optional[List[int]]:
    if not pages_str:
        return None
    out: List[int] = []
    for part in pages_str.split(","):
        s = part.strip()
        if "-" in s:
            a, b = s.split("-", 1)
            if a.strip().isdigit() and b.strip().isdigit():
                out.extend(range(int(a.strip()), int(b.strip()) + 1))
        elif s.isdigit():
            out.append(int(s))
    return sorted(set(p for p in out if p >= 1)) or None


def _export_png_with_dpi(
    doc: Document,
    pipeline: PageRenderPipeline,
    target_path: Path,
    dpi: int = DPI,
    pages: Optional[List[int]] = None,
) -> Dict[str, Any]:
    plan = pipeline.planner.plan_document(doc)
    target = Path(target_path)
    is_single_file_target = target.suffix.lower() == ".png"
    out_dir = target.parent if is_single_file_target else target
    base_name = target.stem if is_single_file_target else doc.name

    res = export_pages_png(
        doc=doc,
        plan=plan,
        pipeline=pipeline,
        output_dir=out_dir,
        page_numbers=pages,
        base_name=base_name,
    )
    if dpi != DPI and res.success:
        scale_f = max(0.25, float(dpi) / float(DPI))
        for f_str in res.files + res.fisheye_files:
            fp = Path(f_str)
            with Image.open(fp) as im:
                nw = max(1, int(round(im.width * scale_f)))
                nh = max(1, int(round(im.height * scale_f)))
                resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
                resized.save(fp, dpi=(dpi, dpi))

    # Se usuário pediu arquivo exato "saida.png" e só gerou 1 página, renomeia exatamente para saida.png
    if is_single_file_target and len(res.files) == 1:
        generated = Path(res.files[0])
        if generated != target:
            target.parent.mkdir(parents=True, exist_ok=True)
            generated.replace(target)
            res.files[0] = str(target)

    return {
        "success": res.success,
        "files": res.files,
        "pages": res.pages_exported,
        "real_glyphs": res.total_real_glyphs,
        "fallback_glyphs": res.total_fallback_glyphs,
        "fallback_chars": res.fallback_chars,
        "error": res.error,
    }


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="PishoStudio",
        description="Pisho Studio CLI — construção em lote (.txt -> .pisho), validação e exportação PDF/PNG.",
    )
    parser.add_argument("--smoke-test", action="store_true", help="Executa verificação ponta a ponta isolada.")
    parser.add_argument("--build", nargs="+", metavar="INPUT", help="Converte arquivo(s) .txt/.md (ou globs) em .pisho.")
    parser.add_argument("--export-pdf", nargs="+", metavar="INPUT", help="Exporta .pisho/.txt para PDF.")
    parser.add_argument("--export-png", nargs="+", metavar="INPUT", help="Exporta .pisho/.txt para PNG(s).")
    parser.add_argument("--validate", nargs="+", metavar="INPUT", help="Valida paginação, tabelas, colunas e glifos.")
    parser.add_argument("--list-glyphs", action="store_true", help="Lista caracteres disponíveis na biblioteca real.")
    parser.add_argument("-o", "--output", help="Arquivo ou diretório de saída.")
    parser.add_argument("--paper", choices=[m.id for m in list_paper_models()], help="Modelo de folha (agenda / caderno_universitario).")
    parser.add_argument("--profile", choices=["A_original", "B_subtle", "C_natural", "D_intense"], help="Perfil de textura do papel.")
    parser.add_argument("--pdf", nargs="?", const="__AUTO__", help="Ao usar --build, exporta também PDF.")
    parser.add_argument("--png", nargs="?", const="__AUTO__", help="Ao usar --build, exporta também PNG(s).")
    parser.add_argument("--dpi", type=int, default=DPI, help="Resolução alvo em DPI para --export-png (padrão: 300).")
    parser.add_argument("--pages", help="Páginas específicas (ex: 1,3-4).")
    parser.add_argument("--strict", action="store_true", help="Falha com código != 0 se houver avisos ou glifos ausentes.")
    parser.add_argument("--json", action="store_true", help="Saída estruturada em JSON.")
    return parser


def has_cli_command(argv: List[str]) -> bool:
    cli_flags = {"--smoke-test", "--build", "--export-pdf", "--export-png", "--validate", "--list-glyphs", "--help", "-h"}
    return any(arg in cli_flags for arg in argv)


def run_cli(
    argv: List[str],
    smoke_test_fn: Optional[Callable[[], int]] = None,
) -> int:
    attach_parent_console_if_needed()
    parser = _build_arg_parser()
    args = parser.parse_args(argv)

    if args.smoke_test:
        return smoke_test_fn() if smoke_test_fn else 0

    gs = GlyphStore()

    if args.list_glyphs:
        chars = gs.get_all_chars()
        payload = {
            "organized_dir": str(gs.organized_dir),
            "unique_chars": len(chars),
            "chars": [{"char": c, "unicode": f"U+{ord(c):04X}"} for c in chars],
        }
        if args.json:
            _print_json(payload)
        else:
            print(f"Biblioteca ativa: {gs.organized_dir} ({len(chars)} caracteres únicos)")
            print("".join(chars))
        return 0

    pipeline = PageRenderPipeline(glyph_store=gs)
    pages_filter = _parse_pages_arg(args.pages)

    if args.validate:
        paths = expand_input_paths(args.validate)
        reports: List[Dict[str, Any]] = []
        exit_code = 0
        for p in paths:
            if not p.exists():
                err = {"file": str(p), "ok": False, "errors": [f"Arquivo não encontrado: {p}"], "warnings": []}
                reports.append(err)
                exit_code = 2
                continue
            doc = load_any_document(p, paper_model=args.paper, paper_profile=args.profile)
            rep = validate_document(doc, str(p), glyph_store=gs)
            reports.append(rep.to_dict())
            if not rep.ok:
                exit_code = 1
            elif args.strict and (rep.missing_chars or rep.warnings):
                exit_code = 1

        if args.json:
            _print_json({"results": reports})
        else:
            for r in reports:
                status = "OK" if r.get("ok") else "ERRO"
                print(
                    f"[{status}] {r['file']} | papel={r.get('paper_model', '-')} "
                    f"| páginas={r.get('total_pages', 0)} | tabelas={r.get('tables_count', 0)} "
                    f"| colunas={r.get('column_sections_count', 0)}"
                )
                for e in r.get("errors", []):
                    print(f"  ERRO: {e}")
                for w in r.get("warnings", []):
                    print(f"  AVISO: {w}")
        return exit_code

    if args.build:
        inputs = expand_input_paths(args.build)
        multi = len(inputs) > 1 or (args.output and Path(args.output).is_dir())
        out_opt = Path(args.output) if args.output else None
        results: List[Dict[str, Any]] = []
        exit_code = 0

        for in_path in inputs:
            if not in_path.exists():
                results.append({"input": str(in_path), "ok": False, "error": "Arquivo não encontrado"})
                exit_code = 2
                continue
            doc = load_any_document(in_path, paper_model=args.paper, paper_profile=args.profile)
            if out_opt is None:
                pisho_out = in_path.with_suffix(".pisho")
            elif multi or out_opt.suffix.lower() != ".pisho":
                out_opt.mkdir(parents=True, exist_ok=True)
                pisho_out = out_opt / f"{in_path.stem}.pisho"
            else:
                out_opt.parent.mkdir(parents=True, exist_ok=True)
                pisho_out = out_opt

            doc.modified = False
            pisho_out.write_text(doc.to_json(indent=2), encoding="utf-8")
            rep = validate_document(doc, str(pisho_out), glyph_store=gs)
            item: Dict[str, Any] = {
                "input": str(in_path),
                "output": str(pisho_out),
                "validation": rep.to_dict(),
                "ok": rep.ok,
            }

            if args.pdf:
                pdf_target = (
                    pisho_out.with_suffix(".pdf")
                    if args.pdf == "__AUTO__"
                    else (Path(args.pdf) / f"{in_path.stem}.pdf" if multi or Path(args.pdf).is_dir() else Path(args.pdf))
                )
                plan = pipeline.planner.plan_document(doc)
                pdf_res = export_document_pdf(doc, plan, pipeline, pdf_target, page_numbers=pages_filter)
                item["pdf"] = {"success": pdf_res.success, "file": pdf_res.files[0] if pdf_res.files else None}

            if args.png:
                png_target = pisho_out.parent / f"{in_path.stem}_png" if args.png == "__AUTO__" else Path(args.png)
                item["png"] = _export_png_with_dpi(doc, pipeline, png_target, dpi=args.dpi, pages=pages_filter)

            if not rep.ok or (args.strict and (rep.missing_chars or rep.warnings)):
                exit_code = 1
            results.append(item)

        if args.json:
            _print_json({"results": results})
        else:
            for item in results:
                if "validation" not in item:
                    print(f"[ERRO] {item['input']}: {item.get('error')}")
                    continue
                v = item["validation"]
                print(
                    f"[OK] {item['input']} -> {item['output']} "
                    f"({v['total_pages']} pág., tabelas={v['tables_count']}, colunas={v['column_sections_count']})"
                )
                for w in v.get("warnings", []):
                    print(f"  AVISO: {w}")
                if "pdf" in item and item["pdf"].get("file"):
                    print(f"  PDF: {item['pdf']['file']}")
        return exit_code

    if args.export_pdf:
        inputs = expand_input_paths(args.export_pdf)
        multi = len(inputs) > 1 or (args.output and Path(args.output).is_dir())
        out_opt = Path(args.output) if args.output else None
        results = []
        exit_code = 0
        for in_path in inputs:
            if not in_path.exists():
                results.append({"input": str(in_path), "success": False, "error": "Arquivo não encontrado"})
                exit_code = 2
                continue
            doc = load_any_document(in_path, paper_model=args.paper, paper_profile=args.profile)
            plan = pipeline.planner.plan_document(doc)
            if out_opt is None:
                pdf_out = in_path.with_suffix(".pdf")
            elif multi or out_opt.suffix.lower() != ".pdf":
                out_opt.mkdir(parents=True, exist_ok=True)
                pdf_out = out_opt / f"{in_path.stem}.pdf"
            else:
                pdf_out = out_opt
            res = export_document_pdf(doc, plan, pipeline, pdf_out, page_numbers=pages_filter)
            results.append({
                "input": str(in_path),
                "success": res.success,
                "files": res.files,
                "pages": res.pages_exported,
                "real_glyphs": res.total_real_glyphs,
                "fallback_chars": res.fallback_chars,
                "error": res.error,
            })
            if not res.success:
                exit_code = 3
        if args.json:
            _print_json({"results": results})
        else:
            for r in results:
                print(f"PDF ({'OK' if r['success'] else 'ERRO'}): {r.get('files')} ({r.get('pages', 0)} páginas)")
        return exit_code

    if args.export_png:
        inputs = expand_input_paths(args.export_png)
        out_opt = Path(args.output) if args.output else None
        results = []
        exit_code = 0
        for in_path in inputs:
            if not in_path.exists():
                results.append({"input": str(in_path), "success": False, "error": "Arquivo não encontrado"})
                exit_code = 2
                continue
            doc = load_any_document(in_path, paper_model=args.paper, paper_profile=args.profile)
            target = out_opt if out_opt is not None else (in_path.parent / f"{in_path.stem}_png")
            r = _export_png_with_dpi(doc, pipeline, target, dpi=args.dpi, pages=pages_filter)
            r["input"] = str(in_path)
            results.append(r)
            if not r["success"]:
                exit_code = 3
        if args.json:
            _print_json({"results": results})
        else:
            for r in results:
                print(f"PNG ({'OK' if r['success'] else 'ERRO'}): {len(r.get('files', []))} arquivo(s) -> {r.get('files', [])[:2]}")
        return exit_code

    parser.print_help()
    return 0
