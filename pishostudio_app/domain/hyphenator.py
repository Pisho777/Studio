#!/usr/bin/env python3
"""
PISHO STUDIO — BRAZILIAN PORTUGUESE SYLLABIC HYPHENATOR
Divisão silábica automática em pt_BR via Pyphen para o DocumentPlanner.
Preserva capitalização, acentos e pontuação sem modificar caracteres originais.

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Optional, Tuple
import unicodedata

import pyphen


@dataclass(frozen=True)
class HyphenSplitResult:
    """Resultado de uma tentativa de quebra silábica que caiba no espaço restante."""
    fit_text: str        # Segmento para a linha atual (já inclui '-' ao final)
    rest_text: str       # Restante da palavra para continuar na linha seguinte
    core_split_len: int  # Quantos caracteres do token original foram consumidos em fit_text (sem contar '-')


_LEADING_PUNCT = set("(\"'«[{-–—¿¡")
_TRAILING_PUNCT = set(".,;:!?)\"'»]}-–—…")


def _is_portuguese_alpha(ch: str) -> bool:
    if not ch.isalpha():
        return False
    cat = unicodedata.category(ch)
    return cat.startswith("L")


class BrazilianHyphenator:
    """Hifenizador silábico offline para Português do Brasil (pt_BR)."""

    def __init__(self, lang: str = "pt_BR", min_word_len: int = 4):
        self.lang = lang
        self.min_word_len = min_word_len
        self._dic = pyphen.Pyphen(lang=lang)

    @staticmethod
    def _split_punctuation(token: str) -> Tuple[str, str, str]:
        """Separa pontuação inicial/final preservando o núcleo alfabético intacto."""
        start = 0
        end = len(token)
        while start < end and token[start] in _LEADING_PUNCT:
            start += 1
        while end > start and token[end - 1] in _TRAILING_PUNCT:
            end -= 1
        return token[:start], token[start:end], token[end:]

    def is_hyphenatable(self, token: str) -> bool:
        """Verifica se o token é uma palavra divisível (exclui siglas curtas, números, símbolos)."""
        _, core, _ = self._split_punctuation(token)
        if len(core) < self.min_word_len:
            return False
        if not all(_is_portuguese_alpha(ch) for ch in core):
            return False
        # Evita dividir siglas curtas totalmente em maiúsculas (ex: "FNDE", "ABNT", "PDF")
        if core.isupper() and len(core) <= 5:
            return False
        return True

    def syllabify_pairs(self, token: str) -> Tuple[Tuple[str, str], ...]:
        """Retorna todos os pares válidos (prefixo, sufixo) em ordem decrescente de prefixo."""
        lead, core, trail = self._split_punctuation(token)
        if not self.is_hyphenatable(token):
            return ()
        pairs = []
        for left, right in self._dic.iterate(core):
            # Evita sílabas degeneradas de 1 caractere apenas se houver alternativa melhor,
            # e garante que ambos os lados tenham pelo menos 2 caracteres para leitura limpa.
            if len(left) >= 2 and len(right) >= 2:
                pairs.append((lead + left, right + trail))
        return tuple(pairs)

    def find_best_split(
        self,
        token: str,
        remaining_width_px: int,
        measure_fn: Callable[[str], int],
    ) -> Optional[HyphenSplitResult]:
        """
        Retorna a maior divisão silábica `fit_text = prefix + '-'` cujo tamanho físico real
        `measure_fn(fit_text)` seja <= `remaining_width_px`.
        """
        lead, core, trail = self._split_punctuation(token)
        if not self.is_hyphenatable(token):
            return None

        # Pyphen.iterate já retorna os cortes do maior prefixo para o menor
        for left, right in self._dic.iterate(core):
            if len(left) < 2 or len(right) < 2:
                continue
            candidate_fit = f"{lead}{left}-"
            if measure_fn(candidate_fit) <= remaining_width_px:
                return HyphenSplitResult(
                    fit_text=candidate_fit,
                    rest_text=f"{right}{trail}",
                    core_split_len=len(lead) + len(left),
                )
        return None
