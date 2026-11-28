#!/usr/bin/env python3
"""
PISHO STUDIO — DOCUMENT SERVICE
Persistência nativa (.pisho v2 com migração de v1), importação .txt,
modelos prontos e recuperação automática após encerramento inesperado.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Dict, Optional

from engines.paths import get_user_data_dir
from pishostudio_app.domain import (
    Document,
    ParagraphBlock,
    TextRun,
    create_document_from_text,
    create_empty_document,
    parse_expression_to_inlines,
)

logger = logging.getLogger(__name__)

DOCUMENT_TEMPLATES: Dict[str, str] = {
    "blank": "Documento em Branco",
    "math_exercises": "Lista de Exercícios Matemáticos",
    "letter": "Carta / Redação Manuscrita",
}


class DocumentService:
    """Gerencia ciclo de vida, serialização `.pisho` e autosave de documentos."""

    FILE_EXTENSION = ".pisho"

    def __init__(self, recovery_dir: Optional[Path] = None):
        self.recovery_dir = Path(recovery_dir) if recovery_dir else (get_user_data_dir() / "recovery")
        self.recovery_dir.mkdir(parents=True, exist_ok=True)
        self.recovery_file = self.recovery_dir / "autosave_latest.pisho"

    def create_from_template(self, template_id: str = "blank") -> Document:
        if template_id == "math_exercises":
            doc = Document(
                name="Exercicios Matematicos",
                blocks=[
                    ParagraphBlock(inlines=[TextRun("Hoje vamos estudar equacoes matematicas.")]),
                    ParagraphBlock(inlines=parse_expression_to_inlines("(a+b)/(c+d) = x^2 + √49")),
                    ParagraphBlock(inlines=[]),
                    ParagraphBlock(inlines=[TextRun("Simplifique as expressoes:")]),
                    ParagraphBlock(inlines=parse_expression_to_inlines("1/2 + 3/4 = 5/4")),
                    ParagraphBlock(inlines=parse_expression_to_inlines("(a-b)^3 = a^3 - 3a^2b + 3ab^2 - b^3")),
                ],
            )
            doc.modified = False
            return doc

        if template_id == "letter":
            doc = create_document_from_text(
                "Prezado leitor,\n\n"
                "Este documento foi escrito diretamente no Pisho Studio, "
                "com composicao em caligrafia real sobre papel pautado.\n\n"
                "Atenciosamente,\nPisho Studio",
                name="Carta Manuscrita",
            )
            doc.modified = False
            return doc

        return create_empty_document("Novo Documento")

    def save_document(self, doc: Document, path: Path) -> Path:
        path = Path(path)
        if path.suffix.lower() not in (".pisho", ".json", ".txt"):
            path = path.with_suffix(self.FILE_EXTENSION)
        path.parent.mkdir(parents=True, exist_ok=True)

        if path.suffix.lower() == ".txt":
            path.write_text(doc.plain_text(), encoding="utf-8")
        else:
            doc.modified = False
            path.write_text(doc.to_json(indent=2), encoding="utf-8")

        doc.modified = False
        self.clear_recovery()
        logger.info("Documento salvo em %s", path)
        return path

    def load_document(self, path: Path) -> Document:
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Arquivo não encontrado: {path}")

        content = path.read_text(encoding="utf-8")
        if path.suffix.lower() == ".txt":
            doc = create_document_from_text(content, name=path.stem)
            doc.modified = False
            return doc

        try:
            data = json.loads(content)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Arquivo '{path.name}' não é um JSON válido: {exc}") from exc

        doc = self._migrate_and_parse(data, fallback_name=path.stem)
        doc.modified = False
        logger.info("Documento carregado de %s (schema v%s)", path, doc.schema_version)
        return doc

    def _migrate_and_parse(self, data: dict, fallback_name: str = "Documento") -> Document:
        """Suporta schema v2 atual e migra documentos legados v1 (`raw_text`/`lines`)."""
        if "blocks" in data:
            return Document.from_dict(data)

        # Migração explícita de formato legado v1
        raw_text = str(data.get("raw_text", ""))
        name = str(data.get("name", fallback_name))
        doc = create_document_from_text(raw_text, name=name)
        doc.id = str(data.get("id", doc.id))
        if isinstance(data.get("writing"), dict):
            from pishostudio_app.domain import WritingSettings
            doc.writing = WritingSettings.from_dict(data["writing"])
        if isinstance(data.get("render"), dict):
            from pishostudio_app.domain import RenderSettings
            rs = data["render"].copy()
            if "resize_target" in rs and isinstance(rs["resize_target"], (list, tuple)) and len(rs["resize_target"]) == 2:
                rs["resize_target_w"] = int(rs["resize_target"][0])
                rs["resize_target_h"] = int(rs["resize_target"][1])
            doc.render = RenderSettings.from_dict(rs)
        return doc

    def save_recovery_snapshot(self, doc: Document, source_path: Optional[Path] = None) -> None:
        try:
            payload = {
                "source_path": str(source_path) if source_path else "",
                "document": doc.to_dict(),
            }
            self.recovery_file.write_text(
                json.dumps(payload, indent=2, ensure_ascii=False),
                encoding="utf-8",
            )
        except Exception as exc:
            logger.warning("Falha ao gravar snapshot de recuperação: %s", exc)

    def has_recovery_snapshot(self) -> bool:
        return self.recovery_file.exists() and self.recovery_file.stat().st_size > 10

    def load_recovery_snapshot(self) -> Optional[tuple[Document, Optional[Path]]]:
        if not self.has_recovery_snapshot():
            return None
        try:
            payload = json.loads(self.recovery_file.read_text(encoding="utf-8"))
            doc_data = payload.get("document", {})
            doc = self._migrate_and_parse(doc_data)
            doc.modified = True
            src = payload.get("source_path") or ""
            return doc, (Path(src) if src else None)
        except Exception as exc:
            logger.warning("Snapshot de recuperação inválido: %s", exc)
            return None

    def clear_recovery(self) -> None:
        try:
            if self.recovery_file.exists():
                self.recovery_file.unlink()
        except OSError:
            pass
