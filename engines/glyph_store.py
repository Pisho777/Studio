#!/usr/bin/env python3
"""
PISHO STUDIO — GLYPH STORE
Biblioteca tipográfica raster sincronizada com glyph_library/input/Organizados/.

Responsabilidades:
- Descoberta e validação de arquivos U+XXXX.png e variantes U+XXXX_vN.png
- Cálculo de métricas reais (dimensões originais, bbox alpha > 0, bearings, baseline Y=119)
- Avanço canônico determinístico por caractere (compartilhado entre variantes)
- Métricas próprias para espaço, tabulação e caracteres sem tinta (sem exigir PNG)
- Seleção determinística de variantes por (seed, posição) evitando repetição consecutiva
- Cache em memória de imagens RGBA e métricas sem modificar os PNGs originais

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import hashlib
import json
from pathlib import Path
import random
import re
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

from engines.paths import (
    SPEC_BASELINE_Y,
    SPEC_HEIGHT,
    SPEC_WIDTH,
    get_glyph_index_path,
    get_glyph_manifest_path,
    get_glyph_organized_dir,
)

_FILENAME_RE = re.compile(r"^U\+([0-9A-Fa-f]{4,6})(?:_v(\d+))?$")

WHITESPACE_CHARS = {
    " ": 1.0,
    "\t": 4.0,
    "\u00A0": 1.0,
}


class GlyphCategory(Enum):
    """Categorias Unicode suportadas pela biblioteca."""
    UPPERCASE = "uppercase"
    LOWERCASE = "lowercase"
    NUMBERS = "numbers"
    ACCENTED = "accented"
    PUNCTUATION = "punctuation"
    MATHEMATICAL = "mathematical"
    LIGATURES = "ligatures"
    WORDS = "words"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class InvalidGlyphFile:
    """Registro de arquivo inválido ou ignorado durante a varredura."""
    file_path: Path
    file_name: str
    reason: str


@dataclass(frozen=True)
class GlyphVariant:
    """Variante individual de um glifo real carregada da biblioteca."""
    char: str
    unicode_code: str
    variant_id: str
    category: GlyphCategory
    file_path: Path
    file_name: str
    png_width: int
    png_height: int
    baseline_y: int
    bbox_left: int
    bbox_top: int
    bbox_right: int
    bbox_bottom: int
    bbox_width: int
    bbox_height: int
    left_bearing: int
    top_bearing: int
    right_bearing: int
    visual_width: int
    ink_ratio: float
    sha256: str


@dataclass(frozen=True)
class CanonicalGlyphMetrics:
    """
    Métricas tipográficas canônicas compartilhadas por todas as variantes
    de um mesmo caractere, garantindo determinismo de paginação.
    """
    char: str
    unicode_code: str
    advance_width_px: int
    baseline_y: int = SPEC_BASELINE_Y
    is_whitespace: bool = False
    has_ink_glyph: bool = True
    default_left_bearing: int = 0
    default_top_bearing: int = 0
    default_visual_width: int = 0


@dataclass
class GlyphEntry:
    """Entrada completa de um caractere na biblioteca com suas variantes."""
    char: str
    unicode_code: str
    category: GlyphCategory
    canonical_metrics: CanonicalGlyphMetrics
    variants: List[GlyphVariant] = field(default_factory=list)

    @property
    def primary_variant(self) -> Optional[GlyphVariant]:
        for v in self.variants:
            if v.variant_id == "0":
                return v
        return self.variants[0] if self.variants else None

    @property
    def variant_count(self) -> int:
        return len(self.variants)


class GlyphStore:
    """
    Repositório em memória da biblioteca Unicode de glifos reais.
    Nunca modifica os arquivos PNG originais.
    """

    DEFAULT_SIDEBEARING_PAD_PX = 4
    MIN_ADVANCE_PX = 14

    def __init__(
        self,
        organized_dir: Optional[Path] = None,
        manifest_path: Optional[Path] = None,
        index_path: Optional[Path] = None,
        advance_overrides: Optional[Dict[str, int]] = None,
        default_word_spacing_px: int = 40,
        default_letter_spacing_px: int = 8,
    ):
        self.organized_dir = Path(organized_dir) if organized_dir else get_glyph_organized_dir()
        self.manifest_path = Path(manifest_path) if manifest_path else get_glyph_manifest_path()
        self.index_path = Path(index_path) if index_path else get_glyph_index_path()
        self._advance_overrides: Dict[str, int] = dict(advance_overrides or {})
        self.default_word_spacing_px = default_word_spacing_px
        self.default_letter_spacing_px = default_letter_spacing_px

        self._entries: Dict[str, GlyphEntry] = {}
        self._image_cache: Dict[Tuple[str, str], Image.Image] = {}
        self._invalid_files: List[InvalidGlyphFile] = []
        self._manifest_categories: Dict[str, GlyphCategory] = {}
        self._total_valid_pngs: int = 0

        self.reload()

    def reload(self) -> None:
        """Recarrega toda a biblioteca a partir do sistema de arquivos."""
        self._entries.clear()
        self._image_cache.clear()
        self._invalid_files.clear()
        self._manifest_categories.clear()
        self._total_valid_pngs = 0

        self._load_manifest_hints()
        self._scan_organized_dir()

    @staticmethod
    def resolve_library_paths(chosen_path: Path) -> Tuple[Path, Path, Path]:
        """Resolve (organized_dir, manifest_path, index_path) a partir de pasta raiz ou Organizados/."""
        p = Path(chosen_path)
        if p.name.lower() == "organizados" and p.parent.name.lower() == "input":
            root = p.parent.parent
            return p, root / "manifest.json", root / "index.json"
        candidate = p / "input" / "Organizados"
        if candidate.exists() and candidate.is_dir():
            return candidate, p / "manifest.json", p / "index.json"
        return p, p.parent / "manifest.json", p.parent / "index.json"

    def set_library_path(self, chosen_path: Path) -> Dict[str, object]:
        """Aponta o GlyphStore para uma nova pasta de glifos e recarrega."""
        org_dir, man_path, idx_path = self.resolve_library_paths(chosen_path)
        self.organized_dir = org_dir
        self.manifest_path = man_path
        self.index_path = idx_path
        self.reload()
        return self.get_coverage_report()

    def reset_to_default_library(self) -> Dict[str, object]:
        """Restaura os caminhos padrão resolvidos por engines.paths e recarrega."""
        self.organized_dir = get_glyph_organized_dir()
        self.manifest_path = get_glyph_manifest_path()
        self.index_path = get_glyph_index_path()
        self.reload()
        return self.get_coverage_report()

    def _load_manifest_hints(self) -> None:
        """Lê categorias do manifest.json se existir, sem presumir sincronia perfeita."""
        if not self.manifest_path.exists():
            return
        try:
            with open(self.manifest_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            entries = data.get("entries", {})
            for char, cat_map in entries.items():
                if isinstance(cat_map, dict):
                    for cat_name in cat_map.keys():
                        try:
                            self._manifest_categories[char] = GlyphCategory(cat_name)
                            break
                        except ValueError:
                            continue
        except Exception:
            pass

    @staticmethod
    def _infer_category(char: str) -> GlyphCategory:
        cp = ord(char)
        if "A" <= char <= "Z":
            return GlyphCategory.UPPERCASE
        if "a" <= char <= "z":
            return GlyphCategory.LOWERCASE
        if "0" <= char <= "9":
            return GlyphCategory.NUMBERS
        if char in "+-=×÷±≠≤≥≈≡√∛∜∞∑∫∂∈∉⊂∪∩∅∴^/()[]{}":
            return GlyphCategory.MATHEMATICAL
        if char in ".,;:!?\"'´`~@#$%&*_\\|<>°ªº":
            return GlyphCategory.PUNCTUATION
        if 0x00C0 <= cp <= 0x024F:
            return GlyphCategory.ACCENTED
        if 0x2070 <= cp <= 0x209F or char in "¹²³":
            return GlyphCategory.MATHEMATICAL
        if 0x2190 <= cp <= 0x25FF:
            return GlyphCategory.MATHEMATICAL
        return GlyphCategory.UNKNOWN

    def _compute_canonical_advance(self, char: str, primary: GlyphVariant) -> int:
        """
        Calcula o avanço canônico determinístico independente do bbox_width de variantes.
        Respeita overrides individuais por caractere quando configurados.
        """
        if char in self._advance_overrides:
            return max(1, int(self._advance_overrides[char]))

        # Baseado na largura visual da variante primária + folga tipográfica fixa,
        # preservando independência entre largura visual de cada variante e avanço.
        if primary.visual_width <= 0:
            return max(self.MIN_ADVANCE_PX, self.default_word_spacing_px // 2)
        return max(self.MIN_ADVANCE_PX, primary.visual_width + self.DEFAULT_SIDEBEARING_PAD_PX)

    def _scan_organized_dir(self) -> None:
        if not self.organized_dir.exists():
            self._invalid_files.append(
                InvalidGlyphFile(self.organized_dir, self.organized_dir.name, "Diretório Organizados não encontrado")
            )
            return

        grouped: Dict[str, List[GlyphVariant]] = {}

        for entry_path in sorted(self.organized_dir.iterdir(), key=lambda p: p.name.lower()):
            if entry_path.is_dir():
                continue

            if entry_path.suffix.lower() != ".png":
                self._invalid_files.append(
                    InvalidGlyphFile(entry_path, entry_path.name, f"Extensão não-PNG ignorada: {entry_path.suffix or '<sem extensão>'}")
                )
                continue

            match = _FILENAME_RE.match(entry_path.stem)
            if not match:
                self._invalid_files.append(
                    InvalidGlyphFile(entry_path, entry_path.name, "Nome de arquivo fora do padrão U+XXXX[_vN].png")
                )
                continue

            hex_code = match.group(1).upper()
            variant_id = match.group(2) if match.group(2) is not None else "0"
            try:
                cp = int(hex_code, 16)
                char = chr(cp)
            except ValueError:
                self._invalid_files.append(
                    InvalidGlyphFile(entry_path, entry_path.name, f"Codepoint Unicode inválido: {hex_code}")
                )
                continue

            unicode_code = f"U+{cp:04X}"

            try:
                raw_bytes = entry_path.read_bytes()
                sha256 = hashlib.sha256(raw_bytes).hexdigest()
                with Image.open(entry_path) as opened:
                    if opened.size != (SPEC_WIDTH, SPEC_HEIGHT):
                        self._invalid_files.append(
                            InvalidGlyphFile(
                                entry_path,
                                entry_path.name,
                                f"Dimensões inválidas: {opened.size}, esperado ({SPEC_WIDTH}, {SPEC_HEIGHT})",
                            )
                        )
                        continue
                    if opened.mode != "RGBA":
                        self._invalid_files.append(
                            InvalidGlyphFile(
                                entry_path,
                                entry_path.name,
                                f"Modo de cor inválido: {opened.mode}, esperado RGBA",
                            )
                        )
                        continue
                    img = opened.copy()
            except Exception as exc:
                self._invalid_files.append(
                    InvalidGlyphFile(entry_path, entry_path.name, f"Erro ao ler PNG: {exc}")
                )
                continue

            alpha = np.asarray(img.getchannel("A"))
            mask = alpha > 0
            if np.any(mask):
                ys, xs = np.where(mask)
                bbox_left = int(xs.min())
                bbox_right = int(xs.max())
                bbox_top = int(ys.min())
                bbox_bottom = int(ys.max())
                bbox_width = bbox_right - bbox_left + 1
                bbox_height = bbox_bottom - bbox_top + 1
                left_bearing = bbox_left
                top_bearing = bbox_top
                right_bearing = SPEC_WIDTH - 1 - bbox_right
                ink_ratio = float(np.count_nonzero(mask)) / float(SPEC_WIDTH * SPEC_HEIGHT)
            else:
                bbox_left = bbox_top = bbox_right = bbox_bottom = 0
                bbox_width = bbox_height = 0
                left_bearing = top_bearing = right_bearing = 0
                ink_ratio = 0.0

            category = self._manifest_categories.get(char) or self._infer_category(char)
            variant = GlyphVariant(
                char=char,
                unicode_code=unicode_code,
                variant_id=variant_id,
                category=category,
                file_path=entry_path,
                file_name=entry_path.name,
                png_width=SPEC_WIDTH,
                png_height=SPEC_HEIGHT,
                baseline_y=SPEC_BASELINE_Y,
                bbox_left=bbox_left,
                bbox_top=bbox_top,
                bbox_right=bbox_right,
                bbox_bottom=bbox_bottom,
                bbox_width=bbox_width,
                bbox_height=bbox_height,
                left_bearing=left_bearing,
                top_bearing=top_bearing,
                right_bearing=right_bearing,
                visual_width=bbox_width,
                ink_ratio=ink_ratio,
                sha256=sha256,
            )

            grouped.setdefault(char, []).append(variant)
            self._image_cache[(char, variant_id)] = img
            self._total_valid_pngs += 1

        for char, variants in grouped.items():
            variants.sort(key=lambda v: (int(v.variant_id) if v.variant_id.isdigit() else 999, v.variant_id))
            primary = next((v for v in variants if v.variant_id == "0"), variants[0])
            canonical = CanonicalGlyphMetrics(
                char=char,
                unicode_code=primary.unicode_code,
                advance_width_px=self._compute_canonical_advance(char, primary),
                baseline_y=SPEC_BASELINE_Y,
                is_whitespace=False,
                has_ink_glyph=True,
                default_left_bearing=primary.left_bearing,
                default_top_bearing=primary.top_bearing,
                default_visual_width=primary.visual_width,
            )
            self._entries[char] = GlyphEntry(
                char=char,
                unicode_code=primary.unicode_code,
                category=primary.category,
                canonical_metrics=canonical,
                variants=variants,
            )

    # ─── Configuração individual de avanço ───

    def set_advance_override(self, char: str, advance_width_px: int) -> None:
        """Define avanço canônico individual para um caractere."""
        val = max(1, int(advance_width_px))
        self._advance_overrides[char] = val
        if char in self._entries:
            old = self._entries[char].canonical_metrics
            self._entries[char].canonical_metrics = CanonicalGlyphMetrics(
                char=old.char,
                unicode_code=old.unicode_code,
                advance_width_px=val,
                baseline_y=old.baseline_y,
                is_whitespace=old.is_whitespace,
                has_ink_glyph=old.has_ink_glyph,
                default_left_bearing=old.default_left_bearing,
                default_top_bearing=old.default_top_bearing,
                default_visual_width=old.default_visual_width,
            )

    # ─── Consultas públicas ───

    def has_glyph(self, char: str) -> bool:
        return char in self._entries

    def get_entry(self, char: str) -> Optional[GlyphEntry]:
        return self._entries.get(char)

    def get_variants(self, char: str) -> List[GlyphVariant]:
        entry = self._entries.get(char)
        return list(entry.variants) if entry else []

    def get_image(self, char: str, variant_id: str = "0") -> Optional[Image.Image]:
        """Retorna imagem RGBA em cache (cópia somente leitura se necessário, sem I/O)."""
        img = self._image_cache.get((char, variant_id))
        if img is not None:
            return img
        entry = self._entries.get(char)
        if entry and entry.variants:
            return self._image_cache.get((char, entry.variants[0].variant_id))
        return None

    def get_canonical_metrics(
        self,
        char: str,
        word_spacing_px: Optional[int] = None,
    ) -> Optional[CanonicalGlyphMetrics]:
        """
        Retorna métricas canônicas para glifos reais e para espaços/tabulação sem PNG.
        Retorna None quando o caractere não existe na biblioteca e não é espaço.
        """
        if char in WHITESPACE_CHARS:
            w_space = self.default_word_spacing_px if word_spacing_px is None else word_spacing_px
            advance = max(1, int(round(w_space * WHITESPACE_CHARS[char])))
            return CanonicalGlyphMetrics(
                char=char,
                unicode_code=f"U+{ord(char):04X}",
                advance_width_px=advance,
                baseline_y=SPEC_BASELINE_Y,
                is_whitespace=True,
                has_ink_glyph=False,
            )
        entry = self._entries.get(char)
        return entry.canonical_metrics if entry else None

    def get_advance_width(
        self,
        char: str,
        letter_spacing_px: Optional[int] = None,
        word_spacing_px: Optional[int] = None,
    ) -> Optional[int]:
        """Retorna avanço horizontal canônico (incluindo letter_spacing para não-espaços)."""
        metrics = self.get_canonical_metrics(char, word_spacing_px=word_spacing_px)
        if metrics is None:
            return None
        if metrics.is_whitespace:
            return metrics.advance_width_px
        l_space = self.default_letter_spacing_px if letter_spacing_px is None else letter_spacing_px
        return metrics.advance_width_px + max(0, int(l_space))

    def select_variant(
        self,
        char: str,
        seed: int = 42,
        position_index: int = 0,
        previous_variant_id: Optional[str] = None,
    ) -> Optional[GlyphVariant]:
        """
        Seleciona uma variante de forma determinística por (seed, char, position_index),
        evitando repetição consecutiva quando houver mais de uma variante.
        """
        entry = self._entries.get(char)
        if not entry or not entry.variants:
            return None
        if len(entry.variants) == 1:
            return entry.variants[0]

        candidates = entry.variants
        if previous_variant_id is not None:
            filtered = [v for v in candidates if v.variant_id != previous_variant_id]
            if filtered:
                candidates = filtered

        # Seed determinística isolada por (seed, codepoint, posição)
        mixed = (seed * 1000003) ^ (ord(char) * 7919) ^ (position_index * 104729)
        rng = random.Random(mixed)
        return candidates[rng.randrange(len(candidates))]

    def get_all_chars(self) -> List[str]:
        return sorted(self._entries.keys())

    def get_chars_with_variants(self) -> List[str]:
        return sorted(c for c, e in self._entries.items() if e.variant_count > 1)

    def get_chars_by_category(self, category: GlyphCategory) -> List[str]:
        return sorted(c for c, e in self._entries.items() if e.category == category)

    def get_missing_chars(self, text: str) -> List[str]:
        """Retorna caracteres únicos de `text` sem glifo real (ignora espaço/tab/quebra)."""
        missing = {
            ch
            for ch in text
            if ch not in WHITESPACE_CHARS and ch not in ("\n", "\r") and ch not in self._entries
        }
        return sorted(missing)

    @property
    def invalid_files(self) -> List[InvalidGlyphFile]:
        return list(self._invalid_files)

    def get_coverage_report(self) -> Dict[str, object]:
        by_category: Dict[str, int] = {}
        for cat in GlyphCategory:
            cnt = len(self.get_chars_by_category(cat))
            if cnt > 0:
                by_category[cat.value] = cnt
        return {
            "organized_dir": str(self.organized_dir),
            "unique_chars": len(self._entries),
            "total_valid_pngs": self._total_valid_pngs,
            "chars_with_variants": len(self.get_chars_with_variants()),
            "invalid_or_ignored_files": len(self._invalid_files),
            "categories": by_category,
        }
