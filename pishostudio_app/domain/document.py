#!/usr/bin/env python3
"""
PISHO STUDIO — DOMAIN DOCUMENT MODEL
Single Source of Truth do documento manuscrito, 100% independente de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from enum import Enum
import json
from typing import Any, Dict, List, Optional, Tuple, Union
import uuid


class BlockType(Enum):
    """Tipos de bloco lógico no documento."""
    PARAGRAPH = "paragraph"
    TITLE = "title"
    SECTION = "section"
    LIST_ITEM = "list_item"
    BLANK_LINE = "blank_line"
    PAGE_BREAK = "page_break"
    TABLE = "table"
    COLUMNS_START = "columns_start"
    COLUMN_BREAK = "column_break"
    COLUMNS_END = "columns_end"


class MissingGlyphBehavior(Enum):
    """Comportamento explícito quando um caractere não possui glifo manuscrito real."""
    TTF_FALLBACK = "ttf_fallback"
    MARK_MISSING = "mark_missing"
    SKIP = "skip"


@dataclass(frozen=True)
class LogicalPosition:
    """Posição lógica determinística do cursor no documento (suporta nós, sub-slots e células)."""
    block_index: int = 0
    node_index: int = 0
    char_offset: int = 0
    sub_slot: Optional[str] = None  # Ex: "numerator", "denominator", "base", "exponent", "index", "radicand"
    sub_offset: int = 0
    sub_path: Tuple[Tuple[str, int], ...] = ()
    cell_row: int = -1  # -1 fora de tabela; 0 = cabeçalho (quando has_header) ou 1ª linha
    cell_col: int = -1

    @property
    def is_inside_math(self) -> bool:
        return self.sub_slot is not None or len(self.sub_path) > 0

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["sub_path"] = [list(item) for item in self.sub_path]
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> LogicalPosition:
        raw_path = data.get("sub_path", [])
        sub_path = tuple((str(p[0]), int(p[1])) for p in raw_path) if raw_path else ()
        return cls(
            block_index=int(data.get("block_index", 0)),
            node_index=int(data.get("node_index", 0)),
            char_offset=int(data.get("char_offset", 0)),
            sub_slot=data.get("sub_slot"),
            sub_offset=int(data.get("sub_offset", 0)),
            sub_path=sub_path,
        )


@dataclass(frozen=True)
class SelectionRange:
    """Intervalo de seleção entre duas posições lógicas."""
    anchor: LogicalPosition
    focus: LogicalPosition

    @property
    def is_empty(self) -> bool:
        return self.anchor == self.focus


@dataclass
class RunStyle:
    """Ajuste local opcional de estilo sem quebrar o padrão da folha."""
    scale_multiplier: float = 1.0


@dataclass
class TextRun:
    """Trecho contínuo de texto simples dentro de um parágrafo."""
    text: str = ""
    style: Optional[RunStyle] = None
    kind: str = "text"

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {"kind": "text", "text": self.text}
        if self.style is not None:
            data["style"] = asdict(self.style)
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> TextRun:
        style_data = data.get("style")
        style = RunStyle(**style_data) if isinstance(style_data, dict) else None
        return cls(text=str(data.get("text", "")), style=style)


@dataclass
class SymbolNode:
    """Operador ou símbolo matemático estruturado."""
    symbol: str
    kind: str = "symbol"

    def to_dict(self) -> Dict[str, Any]:
        return {"kind": "symbol", "symbol": self.symbol}

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> SymbolNode:
        return cls(symbol=str(data.get("symbol", "")))


def _needs_grouping_parens(nodes: List["InlineNode"], rendered: str) -> bool:
    if not rendered:
        return False
    if rendered.startswith("(") and rendered.endswith(")"):
        return False
    if any(isinstance(n, (FractionNode, PowerNode, RootNode, SymbolNode)) for n in nodes):
        return True
    return any(ch in rendered for ch in (" ", "+", "-", "−", "*", "×", "÷", "/", "^", "="))


def inlines_plain_text(inlines: List["InlineNode"]) -> str:
    """Retorna representação textual legível de uma lista recursiva de InlineNodes."""
    parts: List[str] = []
    for node in inlines:
        if isinstance(node, TextRun):
            parts.append(node.text)
        elif isinstance(node, SymbolNode):
            parts.append(node.symbol)
        elif isinstance(node, FractionNode):
            num_s = inlines_plain_text(node.numerator)
            den_s = inlines_plain_text(node.denominator)
            if _needs_grouping_parens(node.numerator, num_s):
                num_s = f"({num_s})"
            if _needs_grouping_parens(node.denominator, den_s):
                den_s = f"({den_s})"
            parts.append(f"{num_s}/{den_s}")
        elif isinstance(node, PowerNode):
            base_s = inlines_plain_text(node.base)
            exp_s = inlines_plain_text(node.exponent)
            if _needs_grouping_parens(node.base, base_s):
                base_s = f"({base_s})"
            if _needs_grouping_parens(node.exponent, exp_s):
                exp_s = f"({exp_s})"
            parts.append(f"{base_s}^{exp_s}")
        elif isinstance(node, RootNode):
            idx = inlines_plain_text(node.index)
            rad_s = inlines_plain_text(node.radicand)
            if _needs_grouping_parens(node.radicand, rad_s):
                rad_s = f"({rad_s})"
            prefix = f"{idx}√" if idx else "√"
            parts.append(f"{prefix}{rad_s}")
    return "".join(parts)


def _coerce_inline_list(value: Union[str, List["InlineNode"], None]) -> List["InlineNode"]:
    if value is None:
        return []
    if isinstance(value, str):
        return [TextRun(value)] if value else []
    if isinstance(value, list):
        out: List[InlineNode] = []
        for item in value:
            if isinstance(item, dict):
                out.append(inline_from_dict(item))
            else:
                out.append(item)
        return out
    return []


@dataclass
class FractionNode:
    """Fração vertical estruturada com campos recursivos de InlineNode."""
    numerator: Union[List["InlineNode"], str] = field(default_factory=list)
    denominator: Union[List["InlineNode"], str] = field(default_factory=list)
    kind: str = "fraction"

    def __post_init__(self) -> None:
        self.numerator = _coerce_inline_list(self.numerator)
        self.denominator = _coerce_inline_list(self.denominator)

    def slot_text(self, slot: str) -> str:
        return inlines_plain_text(getattr(self, slot))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": "fraction",
            "numerator": [n.to_dict() for n in self.numerator],
            "denominator": [n.to_dict() for n in self.denominator],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> FractionNode:
        return cls(
            numerator=_coerce_inline_list(data.get("numerator", [])),
            denominator=_coerce_inline_list(data.get("denominator", [])),
        )


@dataclass
class PowerNode:
    """Potência/expoente estruturado com campos recursivos de InlineNode."""
    base: Union[List["InlineNode"], str] = field(default_factory=list)
    exponent: Union[List["InlineNode"], str] = field(default_factory=list)
    kind: str = "power"

    def __post_init__(self) -> None:
        self.base = _coerce_inline_list(self.base)
        self.exponent = _coerce_inline_list(self.exponent)

    def slot_text(self, slot: str) -> str:
        return inlines_plain_text(getattr(self, slot))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": "power",
            "base": [n.to_dict() for n in self.base],
            "exponent": [n.to_dict() for n in self.exponent],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> PowerNode:
        return cls(
            base=_coerce_inline_list(data.get("base", [])),
            exponent=_coerce_inline_list(data.get("exponent", [])),
        )


@dataclass
class RootNode:
    """Raiz estruturada com campos recursivos de InlineNode."""
    radicand: Union[List["InlineNode"], str] = field(default_factory=list)
    index: Union[List["InlineNode"], str] = field(default_factory=list)
    kind: str = "root"

    def __post_init__(self) -> None:
        self.radicand = _coerce_inline_list(self.radicand)
        self.index = _coerce_inline_list(self.index)

    def slot_text(self, slot: str) -> str:
        return inlines_plain_text(getattr(self, slot))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": "root",
            "radicand": [n.to_dict() for n in self.radicand],
            "index": [n.to_dict() for n in self.index],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> RootNode:
        return cls(
            radicand=_coerce_inline_list(data.get("radicand", [])),
            index=_coerce_inline_list(data.get("index", [])),
        )


InlineNode = Union[TextRun, SymbolNode, FractionNode, PowerNode, RootNode]


def inline_from_dict(data: Dict[str, Any]) -> InlineNode:
    """Desserializa um nó inline pelo campo `kind`."""
    kind = data.get("kind", "text")
    if kind == "text":
        return TextRun.from_dict(data)
    if kind == "symbol":
        return SymbolNode.from_dict(data)
    if kind == "fraction":
        return FractionNode.from_dict(data)
    if kind == "power":
        return PowerNode.from_dict(data)
    if kind == "root":
        return RootNode.from_dict(data)
    raise ValueError(f"Tipo de nó inline desconhecido: {kind!r}")


def _clamp_ratio(val: float) -> float:
    return max(0.0, min(1.0, float(val)))


PAGE_REGION_PRESETS: Dict[str, Tuple[str, float, float]] = {
    "full": ("Largura Total", 0.0, 1.0),
    "left_half": ("Metade Esquerda", 0.0, 0.48),
    "right_half": ("Metade Direita", 0.52, 1.0),
    "center": ("Centro da Folha", 0.18, 0.82),
    "left_two_thirds": ("2/3 à Esquerda", 0.0, 0.65),
    "right_third": ("1/3 à Direita", 0.68, 1.0),
    "third_left": ("Terço Esquerdo", 0.0, 0.31),
    "third_center": ("Terço Central", 0.34, 0.66),
    "third_right": ("Terço Direito", 0.69, 1.0),
}


@dataclass
class ColumnSectionMeta:
    """Configuração modular de colunas e região horizontal da página."""
    columns: int = 2
    page_region: str = "full"
    x_start_ratio: float = 0.0
    x_end_ratio: float = 1.0
    column_gap_px: int = 56
    show_divider: bool = False
    auto_balance: bool = True

    def normalized_ratios(self) -> Tuple[float, float]:
        if self.page_region in PAGE_REGION_PRESETS:
            _, s, e = PAGE_REGION_PRESETS[self.page_region]
            return s, e
        s = _clamp_ratio(self.x_start_ratio)
        e = _clamp_ratio(self.x_end_ratio)
        if e - s < 0.15:
            return 0.0, 1.0
        return s, e

    def to_editor_token(self) -> str:
        parts = [f"cols={max(1, min(4, int(self.columns)))}"]
        if self.page_region and self.page_region != "full":
            parts.append(f"regiao={self.page_region}")
        if self.page_region == "custom":
            parts.append(f"faixa={self.x_start_ratio:.2f}-{self.x_end_ratio:.2f}")
        if self.show_divider:
            parts.append("divisoria=sim")
        if not self.auto_balance:
            parts.append("manual=sim")
        return f"=== COLUNAS ({' | '.join(parts)}) ==="

    @classmethod
    def from_editor_token(cls, line: str) -> Optional["ColumnSectionMeta"]:
        s = line.strip()
        if not (s.startswith("=== COLUNAS") and s.endswith("===")):
            return None
        meta = cls()
        inner = s[len("=== COLUNAS") : -3].strip()
        if inner.startswith("(") and inner.endswith(")"):
            inner = inner[1:-1]
        for part in inner.split("|"):
            kv = part.strip()
            if "=" not in kv:
                if kv.isdigit():
                    meta.columns = max(1, min(4, int(kv)))
                continue
            k, v = [p.strip().lower() for p in kv.split("=", 1)]
            if k in ("cols", "colunas") and v.isdigit():
                meta.columns = max(1, min(4, int(v)))
            elif k in ("regiao", "região", "region"):
                meta.page_region = v
            elif k == "faixa" and "-" in v:
                a, b = v.split("-", 1)
                try:
                    meta.x_start_ratio = _clamp_ratio(float(a))
                    meta.x_end_ratio = _clamp_ratio(float(b))
                    meta.page_region = "custom"
                except ValueError:
                    pass
            elif k in ("divisoria", "divisória", "divider"):
                meta.show_divider = v in ("sim", "true", "1", "yes")
            elif k == "manual":
                meta.auto_balance = v not in ("sim", "true", "1", "yes")
        return meta

    def to_dict(self) -> Dict[str, Any]:
        return {
            "columns": int(self.columns),
            "page_region": self.page_region,
            "x_start_ratio": float(self.x_start_ratio),
            "x_end_ratio": float(self.x_end_ratio),
            "column_gap_px": int(self.column_gap_px),
            "show_divider": bool(self.show_divider),
            "auto_balance": bool(self.auto_balance),
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ColumnSectionMeta":
        return cls(
            columns=max(1, min(4, int(data.get("columns", 2)))),
            page_region=str(data.get("page_region", "full")),
            x_start_ratio=float(data.get("x_start_ratio", 0.0)),
            x_end_ratio=float(data.get("x_end_ratio", 1.0)),
            column_gap_px=int(data.get("column_gap_px", 56)),
            show_divider=bool(data.get("show_divider", False)),
            auto_balance=bool(data.get("auto_balance", True)),
        )


@dataclass
class TableData:
    """Estrutura de tabela manuscrita com suporte a título e matemática em células."""
    title: str = ""
    rows: List[List[List[InlineNode]]] = field(default_factory=list)
    has_header: bool = True
    show_outer_border: bool = True
    show_grid: bool = True

    @property
    def num_rows(self) -> int:
        return len(self.rows)

    @property
    def num_cols(self) -> int:
        return max((len(r) for r in self.rows), default=0)

    def editor_lines(self) -> List[str]:
        out = [f"=== TABELA: {self.title} ===" if self.title.strip() else "=== TABELA ==="]
        for r in self.rows:
            out.append("\t".join(inlines_plain_text(cell) for cell in r))
        out.append("=== FIM TABELA ===")
        return out

    def to_dict(self) -> Dict[str, Any]:
        return {
            "title": self.title,
            "has_header": self.has_header,
            "show_outer_border": self.show_outer_border,
            "show_grid": self.show_grid,
            "rows": [[[n.to_dict() for n in cell] for cell in row] for row in self.rows],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "TableData":
        raw_rows = data.get("rows", [])
        rows: List[List[List[InlineNode]]] = []
        for row in raw_rows:
            parsed_row: List[List[InlineNode]] = []
            for cell in row:
                parsed_row.append(_coerce_inline_list(cell))
            rows.append(parsed_row)
        return cls(
            title=str(data.get("title", "")),
            rows=rows,
            has_header=bool(data.get("has_header", True)),
            show_outer_border=bool(data.get("show_outer_border", True)),
            show_grid=bool(data.get("show_grid", True)),
        )


@dataclass
class ParagraphBlock:
    """Um bloco/parágrafo lógico do documento (inclui tabela ou seção em colunas)."""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    block_type: BlockType = BlockType.PARAGRAPH
    inlines: List[InlineNode] = field(default_factory=list)
    table: Optional[TableData] = None
    column_meta: Optional[ColumnSectionMeta] = None

    def plain_text(self) -> str:
        """Retorna representação textual legível do bloco."""
        if self.block_type == BlockType.TABLE and self.table is not None:
            return "\n".join(self.table.editor_lines())
        if self.block_type == BlockType.COLUMNS_START:
            meta = self.column_meta or ColumnSectionMeta()
            return meta.to_editor_token()
        if self.block_type == BlockType.COLUMN_BREAK:
            return "--- PRÓXIMA COLUNA ---"
        if self.block_type == BlockType.COLUMNS_END:
            return "=== FIM COLUNAS ==="
        return inlines_plain_text(self.inlines)

    def to_dict(self) -> Dict[str, Any]:
        data: Dict[str, Any] = {
            "id": self.id,
            "block_type": self.block_type.value,
            "inlines": [n.to_dict() for n in self.inlines],
        }
        if self.table is not None:
            data["table"] = self.table.to_dict()
        if self.column_meta is not None:
            data["column_meta"] = self.column_meta.to_dict()
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ParagraphBlock:
        tbl_raw = data.get("table")
        col_raw = data.get("column_meta")
        return cls(
            id=str(data.get("id", str(uuid.uuid4())[:8])),
            block_type=BlockType(data.get("block_type", "paragraph")),
            inlines=[inline_from_dict(n) for n in data.get("inlines", [])],
            table=TableData.from_dict(tbl_raw) if isinstance(tbl_raw, dict) else None,
            column_meta=ColumnSectionMeta.from_dict(col_raw) if isinstance(col_raw, dict) else None,
        )


@dataclass
class WritingSettings:
    """Configurações únicas de escrita e naturalização tipográfica."""
    global_scale: float = 1.10
    letter_spacing_px: int = 8
    word_spacing_px: int = 40
    char_pos_jitter_px: int = 3
    baseline_jitter_px: int = 2
    scale_jitter: float = 0.02
    rotation_jitter_deg: float = 0.3
    use_real_bbox: bool = True
    opacity_levels: Tuple[float, ...] = (0.98, 0.99, 1.00)
    missing_glyph_behavior: MissingGlyphBehavior = MissingGlyphBehavior.TTF_FALLBACK
    hyphenation_enabled: bool = True

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["opacity_levels"] = list(self.opacity_levels)
        d["missing_glyph_behavior"] = self.missing_glyph_behavior.value
        return d

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> WritingSettings:
        filtered = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        if "opacity_levels" in filtered:
            filtered["opacity_levels"] = tuple(float(x) for x in filtered["opacity_levels"])
        if "missing_glyph_behavior" in filtered and isinstance(filtered["missing_glyph_behavior"], str):
            filtered["missing_glyph_behavior"] = MissingGlyphBehavior(filtered["missing_glyph_behavior"])
        return cls(**filtered)


@dataclass
class MathSettings:
    """Configurações únicas de matemática."""
    fraction_enabled: bool = True
    power_enabled: bool = True
    root_enabled: bool = True
    auto_fraction: bool = True

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> MathSettings:
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class RenderSettings:
    """Configurações únicas de papel, tinta e pós-processamento aprovado."""
    paper_model: str = "agenda"
    paper_profile: str = "C_natural"
    paper_seed: int = 42
    ink_mode: str = "D"
    ink_seed: int = 42
    fisheye_enabled: bool = False
    fisheye_strength: float = 0.10
    fisheye_direction: str = "center"
    preserve_original_on_fisheye: bool = True
    resize_enabled: bool = False
    resize_mode: str = "fit"
    resize_target_w: int = 1017
    resize_target_h: int = 1582

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> RenderSettings:
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class Document:
    """Modelo central do documento (Single Source of Truth)."""
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
    name: str = "Novo Documento"
    blocks: List[ParagraphBlock] = field(default_factory=list)
    writing: WritingSettings = field(default_factory=WritingSettings)
    math: MathSettings = field(default_factory=MathSettings)
    render: RenderSettings = field(default_factory=RenderSettings)
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())
    modified_at: str = field(default_factory=lambda: datetime.now().isoformat())
    modified: bool = False
    schema_version: int = 2
    revision: int = 1

    def touch(self) -> None:
        self.modified = True
        self.modified_at = datetime.now().isoformat()
        self.revision += 1

    def plain_text(self) -> str:
        return "\n".join(block.plain_text() for block in self.blocks)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "blocks": [b.to_dict() for b in self.blocks],
            "writing": self.writing.to_dict(),
            "math": self.math.to_dict(),
            "render": self.render.to_dict(),
            "created_at": self.created_at,
            "modified_at": self.modified_at,
            "modified": self.modified,
            "schema_version": self.schema_version,
            "revision": self.revision,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Document:
        return cls(
            id=str(data.get("id", str(uuid.uuid4())[:8])),
            name=str(data.get("name", "Documento")),
            blocks=[ParagraphBlock.from_dict(b) for b in data.get("blocks", [])],
            writing=WritingSettings.from_dict(data.get("writing", {})),
            math=MathSettings.from_dict(data.get("math", {})),
            render=RenderSettings.from_dict(data.get("render", {})),
            created_at=str(data.get("created_at", datetime.now().isoformat())),
            modified_at=str(data.get("modified_at", datetime.now().isoformat())),
            modified=bool(data.get("modified", False)),
            schema_version=int(data.get("schema_version", 2)),
            revision=int(data.get("revision", 1)),
        )

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent, ensure_ascii=False)

    @classmethod
    def from_json(cls, payload: str) -> Document:
        return cls.from_dict(json.loads(payload))


def create_empty_document(name: str = "Novo Documento") -> Document:
    """Cria um documento vazio com um parágrafo inicial."""
    return Document(
        name=name,
        blocks=[ParagraphBlock(block_type=BlockType.PARAGRAPH, inlines=[TextRun("")])],
    )


def create_document_from_text(
    text: str,
    name: str = "Novo Documento",
    paper_model: str = "agenda",
    smart_latex: bool = True,
    auto_detect_tables: bool = True,
) -> Document:
    """
    Cria um documento estruturado completo a partir de texto plano/estruturado,
    usando o mesmo parser de matemática, tabelas e colunas do editor.
    """
    from .text_codec import parse_text_to_blocks

    doc = Document(name=name)
    doc.render.paper_model = paper_model
    parsed = parse_text_to_blocks(
        text,
        math_settings=doc.math,
        smart_latex=smart_latex,
        auto_detect_tables=auto_detect_tables,
    )
    doc.blocks = parsed.blocks
    return doc
