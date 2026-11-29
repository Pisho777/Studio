#!/usr/bin/env python3
"""
PISHO STUDIO — SMART EXPRESSION CONVERTER & TABLE DETECTOR
Analisa qualquer trecho selecionado (texto plano, LaTeX, ChatGPT, português matemático ou tabela)
e sugere conversões estruturadas para equações manuscritas ou tabelas.

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import List, Optional, Tuple

from .document import InlineNode, inlines_plain_text
from .math_parser import (
    MathParseError,
    parse_expression_to_inlines,
    parse_mixed_line_to_inlines,
)


@dataclass(frozen=True)
class ConversionSuggestion:
    """Sugestão de conversão de texto selecionado para equação estruturada."""
    title: str
    expression: str
    description: str
    inlines: Tuple[InlineNode, ...]
    confidence: float = 0.9


@dataclass(frozen=True)
class ParsedTableCandidate:
    """Resultado da detecção automática de tabela a partir de texto selecionado."""
    title: str
    headers: Tuple[str, ...]
    rows: Tuple[Tuple[str, ...], ...]
    delimiter: str
    has_header: bool = True


_SUP_TO_ASCII = str.maketrans({
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
    "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9", "ⁿ": "n",
})


def _extract_braced(text: str, start: int) -> Tuple[str, int]:
    """Extrai conteúdo entre `{...}` com balanceamento a partir de `start`."""
    if start >= len(text) or text[start] != "{":
        return "", start
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return text[start + 1 : i], i + 1
    return text[start + 1 :], len(text)


def _convert_latex_constructs(text: str) -> str:
    r"""Converte comandos LaTeX comuns (\frac, \sqrt, operadores) para sintaxe Pisho."""
    s = text.strip()
    # Remove delimitadores de bloco/inline LaTeX
    for left, right in (("$$", "$$"), ("\\[", "\\]"), ("\\(", "\\)"), ("$", "$")):
        if s.startswith(left) and s.endswith(right) and len(s) > len(left) + len(right):
            s = s[len(left) : len(s) - len(right)].strip()
    s = s.replace("$", "")

    # Substituições de símbolos LaTeX
    latex_syms = (
        (r"\\times\b", "×"),
        (r"\\cdot\b", "×"),
        (r"\\div\b", "÷"),
        (r"\\pm\b", "±"),
        (r"\\neq\b", "≠"),
        (r"\\ne\b", "≠"),
        (r"\\leq\b", "≤"),
        (r"\\le\b", "≤"),
        (r"\\geq\b", "≥"),
        (r"\\ge\b", "≥"),
        (r"\\approx\b", "≈"),
        (r"\\equiv\b", "≡"),
        (r"\\Delta\b", "Δ"),
        (r"\\pi\b", "π"),
        (r"\\cap\b", "∩"),
        (r"\\cup\b", "∪"),
        (r"\\left\s*", ""),
        (r"\\right\s*", ""),
    )
    for pat, rep in latex_syms:
        s = re.sub(pat, rep, s)

    # Converte \frac{A}{B} / \dfrac / \tfrac iterativamente (suporta aninhamento)
    for _ in range(8):
        m = re.search(r"\\(?:d|t)?frac\b", s)
        if not m:
            break
        pos = m.end()
        while pos < len(s) and s[pos].isspace():
            pos += 1
        num, pos = _extract_braced(s, pos)
        while pos < len(s) and s[pos].isspace():
            pos += 1
        den, pos = _extract_braced(s, pos)
        if not num and not den:
            break
        num_c = f"({num})" if any(op in num for op in "+-×÷±/ ") else num
        den_c = f"({den})" if any(op in den for op in "+-×÷±/ ") or re.match(r"^\d+[A-Za-z]", den) else den
        s = s[: m.start()] + f"{num_c}/{den_c}" + s[pos:]

    # Converte \sqrt[n]{A} e \sqrt{A}
    for _ in range(8):
        m = re.search(r"\\sqrt\b", s)
        if not m:
            break
        pos = m.end()
        while pos < len(s) and s[pos].isspace():
            pos += 1
        idx_str = ""
        if pos < len(s) and s[pos] == "[":
            end_b = s.find("]", pos + 1)
            if end_b != -1:
                idx_str = s[pos + 1 : end_b].strip()
                pos = end_b + 1
                while pos < len(s) and s[pos].isspace():
                    pos += 1
        rad, pos = _extract_braced(s, pos)
        sym = "∛" if idx_str == "3" else ("∜" if idx_str == "4" else "√")
        rad_c = f"({rad})" if any(op in rad for op in "+-×÷±/^ ") else rad
        s = s[: m.start()] + f"{sym}{rad_c}" + s[pos:]

    # Converte ^{exp} -> ^(exp) ou ^exp
    s = re.sub(r"\^\{([^{}]+)\}", lambda m: f"^({m.group(1)})" if len(m.group(1)) > 1 else f"^{m.group(1)}", s)
    return s


def _wrap_parens(expr: str) -> str:
    e = expr.strip()
    if e.startswith("(") and e.endswith(")"):
        return e
    return f"({e})"


def _find_top_level_slash(expr: str) -> int:
    """Encontra '/' em nível raiz (fora de parênteses) se existir apenas um."""
    depth = 0
    found = -1
    for i, ch in enumerate(expr):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "/" and depth == 0:
            if found != -1:
                return -1
            found = i
    return found


def _normalize_ascii_math(text: str) -> str:
    """Normaliza atalhos digitados comuns e português matemático para sintaxe Pisho."""
    s = _convert_latex_constructs(text)

    # Normaliza português matemático comum
    s = re.sub(
        r"\braiz\s+c[uú]bica\s+de\s+(\([^()]+\)|[^\s,;]+)",
        lambda m: f"∛{_wrap_parens(m.group(1))}",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r"\braiz\s+quadrada\s+de\s+(\([^()]+\)|[^\s,;]+)",
        lambda m: f"√{_wrap_parens(m.group(1))}",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(
        r"\braiz\s+de\s+(\([^()]+\)|[^\s,;]+)",
        lambda m: f"√{_wrap_parens(m.group(1))}",
        s,
        flags=re.IGNORECASE,
    )
    s = re.sub(r"(\([^()]+\)|[A-Za-z0-9']+)\s+ao\s+quadrado\b", r"\1^2", s, flags=re.IGNORECASE)
    s = re.sub(r"(\([^()]+\)|[A-Za-z0-9']+)\s+ao\s+cubo\b", r"\1^3", s, flags=re.IGNORECASE)
    s = re.sub(r"(\([^()]+\)|[A-Za-z0-9']+)\s+elevado\s+a\s+(\([^()]+\)|-?[A-Za-z0-9]+)", r"\1^\2", s, flags=re.IGNORECASE)
    s = re.sub(r"(\([^()]+\)|[A-Za-z0-9^']+)\s+sobre\s+(\([^()]+\)|[A-Za-z0-9^']+)", r"\1/\2", s, flags=re.IGNORECASE)

    # Atalhos de operadores
    s = s.replace("+/-", "±").replace("+-", "±")
    s = s.replace("<=", "≤").replace(">=", "≥").replace("!=", "≠").replace("~=", "≈")
    s = re.sub(r"\bsqrt\s*\(", "√(", s, flags=re.IGNORECASE)
    s = re.sub(r"\bcbrt\s*\(", "∛(", s, flags=re.IGNORECASE)
    s = s.replace("*", "×").replace("−", "-")

    # Expoentes Unicode colados viram ^N se dentro de expressão
    s = re.sub(
        r"([A-Za-z0-9\)])([⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ]+)",
        lambda m: f"{m.group(1)}^{m.group(2).translate(_SUP_TO_ASCII)}",
        s,
    )
    # Remove espaços duplicados mantendo layout limpo
    s = re.sub(r"[ \t]{2,}", " ", s).strip()
    return s


def _group_compound_denominator(expr: str) -> str:
    """Agrupa denominadores implícitos como `/2a` ou `/2πr` em `/(2a)`."""
    return re.sub(r"/\s*(\d+[A-Za-z][A-Za-z0-9']*)", r"/(\1)", expr)


def analyze_selection_for_conversion(selected_text: str) -> List[ConversionSuggestion]:
    """
    Analisa o texto selecionado pelo usuário e retorna sugestões ranqueadas
    para conversão em equação matemática estruturada.
    """
    raw = (selected_text or "").strip()
    if not raw:
        return []

    suggestions: List[ConversionSuggestion] = []
    seen_exprs: set[str] = set()

    def _add(title: str, expr: str, desc: str, conf: float) -> None:
        expr_clean = expr.strip()
        if not expr_clean or expr_clean in seen_exprs:
            return
        try:
            inlines = parse_mixed_line_to_inlines(expr_clean)
            if not any(n.kind in ("fraction", "power", "root", "symbol") for n in inlines):
                # Tenta parser estrito se for só variável/operador
                inlines = parse_expression_to_inlines(expr_clean)
            seen_exprs.add(expr_clean)
            suggestions.append(
                ConversionSuggestion(
                    title=title,
                    expression=expr_clean,
                    description=desc,
                    inlines=tuple(inlines),
                    confidence=conf,
                )
            )
        except MathParseError:
            pass

    norm = _normalize_ascii_math(raw)
    norm_den = _group_compound_denominator(norm)

    if norm_den != norm:
        _add(
            "Equação Estruturada (denominador agrupado)",
            norm_den,
            f"Agrupa termos no denominador em fração vertical: {norm_den}",
            0.96,
        )

    # Verifica padrão "= <numerador> / <denominador>" em nível raiz (fora de parênteses)
    m_eq_frac = re.match(r"^([^=]+=\s*)([^\n]+)$", norm_den)
    if m_eq_frac:
        lhs, rhs = m_eq_frac.group(1), m_eq_frac.group(2).strip()
        slash_idx = _find_top_level_slash(rhs)
        if slash_idx != -1:
            rhs_num, rhs_den = rhs[:slash_idx].strip(), rhs[slash_idx + 1 :].strip()
            if any(op in rhs_num for op in ("+", "-", "±", " ")) and not (rhs_num.startswith("(") and rhs_num.endswith(")")):
                den_w = rhs_den if (rhs_den.startswith("(") and rhs_den.endswith(")")) or rhs_den.isalnum() else f"({rhs_den})"
                grouped_eq = f"{lhs}({rhs_num})/{den_w}"
                _add(
                    "Fração com numerador inteiro agrupado",
                    grouped_eq,
                    f"Coloca toda a expressão ({rhs_num}) sobre {den_w}",
                    0.94,
                )

    _add(
        "Conversão Direta Padrão",
        norm,
        f"Normaliza operadores e estrutura matemática: {norm}",
        0.90,
    )

    # Sugestão alternativa: se toda seleção contém '/' único no nível raiz sem '=' e tem '+'/'-' no numerador
    top_slash = _find_top_level_slash(norm_den) if "=" not in norm_den else -1
    if top_slash != -1:
        left_p, right_p = norm_den[:top_slash].strip(), norm_den[top_slash + 1 :].strip()
        if any(op in left_p for op in ("+", "-", "±")) and not (left_p.startswith("(") and left_p.endswith(")")):
            r_wrap = right_p if (right_p.startswith("(") and right_p.endswith(")")) or right_p.isalnum() else f"({right_p})"
            grouped_all = f"({left_p})/{r_wrap}"
            _add(
                "Fração Única Completa",
                grouped_all,
                f"Agrupa tudo antes da barra como numerador sobre {r_wrap}",
                0.88,
            )

    # Sugestão específica se o usuário selecionou uma raiz sem parênteses em volta da expressão composta
    m_root_comp = re.match(r"^([√∛∜])\s*([^\s(].*[+\-×/].*)$", norm)
    if m_root_comp:
        wrapped_root = f"{m_root_comp.group(1)}({m_root_comp.group(2).strip()})"
        _add(
            "Raiz com radicando estendido",
            wrapped_root,
            f"Estende o vínculo da raiz sobre toda a expressão: {wrapped_root}",
            0.93,
        )

    # Ordena por confiança decrescente
    suggestions.sort(key=lambda item: item.confidence, reverse=True)
    return suggestions


def detect_table_from_text(selected_text: str) -> Optional[ParsedTableCandidate]:
    """
    Analisa uma seleção de linhas e verifica se pode ser convertida em Tabela.
    Suporta delimitadores `\t`, `|`, `;` ou alinhamento por múltiplos espaços,
    preservando título opcional na primeira linha (ex: 'Tabela de valores:').
    """
    raw_lines = [ln.rstrip() for ln in (selected_text or "").splitlines() if ln.strip()]
    if len(raw_lines) < 2:
        return None

    def _split_cols(line: str, delim: str) -> List[str]:
        if delim == "spaces":
            parts = re.split(r"\s{2,}", line.strip())
        elif delim == "|":
            stripped = line.strip().strip("|")
            parts = [p.strip() for p in stripped.split("|")]
        else:
            parts = [p.strip() for p in line.split(delim)]
        return parts

    # Testa se primeira linha é um título (apenas 1 coluna / termina com ':')
    title = ""
    candidate_lines = raw_lines
    best_delim = None
    for delim in ("\t", "|", ";", "spaces"):
        counts_all = [len(_split_cols(ln, delim)) for ln in raw_lines]
        if len(raw_lines) >= 3 and counts_all[0] == 1 and all(c >= 2 for c in counts_all[1:]):
            title = raw_lines[0].strip()
            candidate_lines = raw_lines[1:]
            best_delim = delim
            break
        if all(c >= 2 for c in counts_all):
            best_delim = delim
            break

    if best_delim is None:
        return None

    parsed_rows = [_split_cols(ln, best_delim) for ln in candidate_lines]
    max_cols = max(len(r) for r in parsed_rows)
    if max_cols < 2:
        return None

    norm_rows = tuple(tuple(r + [""] * (max_cols - len(r))) for r in parsed_rows)
    return ParsedTableCandidate(
        title=title,
        headers=norm_rows[0],
        rows=norm_rows[1:],
        delimiter=best_delim,
        has_header=True,
    )
