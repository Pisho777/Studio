#!/usr/bin/env python3
"""
PISHO STUDIO — MATHEMATICAL AST PARSER
Parser lexical e sintático (recursive-descent) para expressões matemáticas.
Produz AST tipada e converte para nós estruturados do Document.

Zero dependências de Qt/PySide6.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Tuple

from .document import (
    FractionNode,
    InlineNode,
    PowerNode,
    RootNode,
    SymbolNode,
    TextRun,
)


class TokenType(Enum):
    NUMBER = "NUMBER"
    IDENT = "IDENT"
    OP = "OP"
    DIV = "DIV"
    POW = "POW"
    SUPERSCRIPT = "SUPERSCRIPT"
    ROOT_SYM = "ROOT_SYM"
    LPAREN = "LPAREN"
    RPAREN = "RPAREN"
    EOF = "EOF"


_SUPERSCRIPT_MAP = {
    "⁰": "0", "¹": "1", "²": "2", "³": "3", "⁴": "4",
    "⁵": "5", "⁶": "6", "⁷": "7", "⁸": "8", "⁹": "9",
    "ⁿ": "n",
}

_ROOT_INDEX_MAP = {
    "√": "",
    "∛": "3",
    "∜": "4",
}

_COMPARE_OPS = {"=", "≠", "≤", "≥", "≈", "≡"}
_ADD_OPS = {"+", "-", "−", "±"}
_MUL_OPS = {"*", "×", "÷"}


@dataclass(frozen=True)
class Token:
    type: TokenType
    value: str
    start: int
    end: int


class MathParseError(ValueError):
    """Erro sintático compreensível com posição exata no texto de entrada."""

    def __init__(self, message: str, position: int, source: str):
        self.message = message
        self.position = position
        self.source = source
        super().__init__(f"{message} (posição {position} em {source!r})")


# ─── Nós da AST ───

@dataclass(frozen=True)
class MathASTNode:
    """Base para nós da AST matemática."""
    pass


@dataclass(frozen=True)
class NumberASTNode(MathASTNode):
    value: str


@dataclass(frozen=True)
class VariableASTNode(MathASTNode):
    name: str


@dataclass(frozen=True)
class UnaryOpASTNode(MathASTNode):
    op: str
    operand: MathASTNode


@dataclass(frozen=True)
class BinaryOpASTNode(MathASTNode):
    op: str
    left: MathASTNode
    right: MathASTNode


@dataclass(frozen=True)
class FractionASTNode(MathASTNode):
    numerator: MathASTNode
    denominator: MathASTNode


@dataclass(frozen=True)
class PowerASTNode(MathASTNode):
    base: MathASTNode
    exponent: MathASTNode


@dataclass(frozen=True)
class RootASTNode(MathASTNode):
    radicand: MathASTNode
    index: Optional[MathASTNode] = None


@dataclass(frozen=True)
class GroupASTNode(MathASTNode):
    inner: MathASTNode


def tokenize_math(source: str) -> List[Token]:
    """Tokeniza uma expressão matemática preservando posições originais."""
    tokens: List[Token] = []
    i = 0
    n = len(source)
    while i < n:
        ch = source[i]
        if ch.isspace():
            i += 1
            continue
        if ch.isdigit():
            start = i
            while i < n and (source[i].isdigit() or (source[i] == "." and i + 1 < n and source[i + 1].isdigit())):
                i += 1
            tokens.append(Token(TokenType.NUMBER, source[start:i], start, i))
            continue
        if ch.isalpha():
            start = i
            while i < n and source[i].isalpha():
                i += 1
            ident = source[start:i]
            if ident.lower() == "sqrt":
                tokens.append(Token(TokenType.ROOT_SYM, "sqrt", start, i))
            else:
                tokens.append(Token(TokenType.IDENT, ident, start, i))
            continue
        if ch in _SUPERSCRIPT_MAP:
            start = i
            digits = []
            while i < n and source[i] in _SUPERSCRIPT_MAP:
                digits.append(_SUPERSCRIPT_MAP[source[i]])
                i += 1
            tokens.append(Token(TokenType.SUPERSCRIPT, "".join(digits), start, i))
            continue
        if ch in _ROOT_INDEX_MAP:
            tokens.append(Token(TokenType.ROOT_SYM, ch, i, i + 1))
            i += 1
            continue
        if ch == "/":
            tokens.append(Token(TokenType.DIV, ch, i, i + 1))
            i += 1
            continue
        if ch == "^":
            tokens.append(Token(TokenType.POW, ch, i, i + 1))
            i += 1
            continue
        if ch == "(":
            tokens.append(Token(TokenType.LPAREN, ch, i, i + 1))
            i += 1
            continue
        if ch == ")":
            tokens.append(Token(TokenType.RPAREN, ch, i, i + 1))
            i += 1
            continue
        if ch in _COMPARE_OPS or ch in _ADD_OPS or ch in _MUL_OPS:
            tokens.append(Token(TokenType.OP, ch, i, i + 1))
            i += 1
            continue
        raise MathParseError(f"Caractere inesperado '{ch}'", i, source)

    tokens.append(Token(TokenType.EOF, "", n, n))
    return tokens


class MathParser:
    """Parser recursive-descent para expressões matemáticas."""

    def __init__(self, source: str):
        self.source = source
        self.tokens = tokenize_math(source)
        self.pos = 0

    def _peek(self) -> Token:
        return self.tokens[self.pos]

    def _advance(self) -> Token:
        tok = self.tokens[self.pos]
        if tok.type != TokenType.EOF:
            self.pos += 1
        return tok

    def parse(self) -> MathASTNode:
        if self._peek().type == TokenType.EOF:
            raise MathParseError("Expressão matemática vazia", 0, self.source)
        node = self._parse_comparison()
        if self._peek().type != TokenType.EOF:
            tok = self._peek()
            raise MathParseError(f"Token inesperado '{tok.value}'", tok.start, self.source)
        return node

    def _parse_comparison(self) -> MathASTNode:
        node = self._parse_additive()
        while self._peek().type == TokenType.OP and self._peek().value in _COMPARE_OPS:
            op = self._advance().value
            right = self._parse_additive()
            node = BinaryOpASTNode(op, node, right)
        return node

    def _parse_additive(self) -> MathASTNode:
        node = self._parse_multiplicative()
        while self._peek().type == TokenType.OP and self._peek().value in _ADD_OPS:
            op = self._advance().value
            right = self._parse_multiplicative()
            node = BinaryOpASTNode(op, node, right)
        return node

    def _parse_multiplicative(self) -> MathASTNode:
        node = self._parse_power()
        while True:
            tok = self._peek()
            if tok.type == TokenType.OP and tok.value in _MUL_OPS:
                self._advance()
                right = self._parse_power()
                node = BinaryOpASTNode(tok.value, node, right)
            elif tok.type == TokenType.DIV:
                self._advance()
                if self._peek().type == TokenType.EOF:
                    raise MathParseError("Denominador ausente após '/'", tok.end, self.source)
                right = self._parse_power()
                node = FractionASTNode(numerator=node, denominator=right)
            elif tok.type in (TokenType.IDENT, TokenType.LPAREN, TokenType.ROOT_SYM):
                # Multiplicação implícita: ex. 3a^2b, 2(x+1), 3√2
                right = self._parse_power()
                node = BinaryOpASTNode("", node, right)
            else:
                break
        return node

    def _parse_power(self) -> MathASTNode:
        node = self._parse_unary()
        if self._peek().type == TokenType.POW:
            tok = self._advance()
            if self._peek().type == TokenType.EOF:
                raise MathParseError("Expoente ausente após '^'", tok.end, self.source)
            exp = self._parse_power()  # associativo à direita
            return PowerASTNode(base=node, exponent=exp)
        if self._peek().type == TokenType.SUPERSCRIPT:
            sup_tok = self._advance()
            return PowerASTNode(base=node, exponent=NumberASTNode(sup_tok.value))
        return node

    def _parse_unary(self) -> MathASTNode:
        tok = self._peek()
        if tok.type == TokenType.OP and tok.value in ("+", "-", "−"):
            self._advance()
            operand = self._parse_unary()
            return UnaryOpASTNode(tok.value, operand)
        return self._parse_primary()

    def _parse_primary(self) -> MathASTNode:
        tok = self._peek()
        if tok.type == TokenType.NUMBER:
            self._advance()
            return NumberASTNode(tok.value)
        if tok.type == TokenType.IDENT:
            self._advance()
            return VariableASTNode(tok.value)
        if tok.type == TokenType.ROOT_SYM:
            self._advance()
            idx_val = _ROOT_INDEX_MAP.get(tok.value, "")
            idx_node = NumberASTNode(idx_val) if idx_val else None
            if tok.value == "sqrt" and self._peek().type != TokenType.LPAREN:
                raise MathParseError("'(' esperado após 'sqrt'", tok.end, self.source)
            radicand = self._parse_primary()
            return RootASTNode(radicand=radicand, index=idx_node)
        if tok.type == TokenType.LPAREN:
            open_tok = self._advance()
            if self._peek().type == TokenType.RPAREN:
                raise MathParseError("Parênteses vazios '()'", open_tok.start, self.source)
            inner = self._parse_comparison()
            if self._peek().type != TokenType.RPAREN:
                raise MathParseError("Parêntese de fechamento ')' esperado", self._peek().start, self.source)
            self._advance()
            return GroupASTNode(inner)
        raise MathParseError(f"Esperado número, variável ou expressão, encontrado '{tok.value or 'EOF'}'", tok.start, self.source)


def parse_math_expression(source: str) -> MathASTNode:
    """Analisa uma expressão matemática completa e retorna sua AST tipada."""
    return MathParser(source).parse()


def ast_to_text(node: MathASTNode, strip_outer_group: bool = False) -> str:
    """Converte uma sub-AST para string legível (usada em slots de fração/potência/raiz)."""
    if isinstance(node, NumberASTNode):
        return node.value
    if isinstance(node, VariableASTNode):
        return node.name
    if isinstance(node, UnaryOpASTNode):
        return f"{node.op}{ast_to_text(node.operand)}"
    if isinstance(node, GroupASTNode):
        inner = ast_to_text(node.inner)
        return inner if strip_outer_group else f"({inner})"
    if isinstance(node, FractionASTNode):
        return f"{ast_to_text(node.numerator)}/{ast_to_text(node.denominator)}"
    if isinstance(node, PowerASTNode):
        return f"{ast_to_text(node.base)}^{ast_to_text(node.exponent)}"
    if isinstance(node, RootASTNode):
        idx = f"{ast_to_text(node.index)}" if node.index else ""
        return f"{idx}√{ast_to_text(node.radicand)}"
    if isinstance(node, BinaryOpASTNode):
        return f"{ast_to_text(node.left)} {node.op} {ast_to_text(node.right)}"
    return ""


def _unwrap_group(node: MathASTNode) -> MathASTNode:
    while isinstance(node, GroupASTNode):
        node = node.inner
    return node


def ast_to_inline_nodes(node: MathASTNode) -> List[InlineNode]:
    """Converte uma AST matemática em lista recursiva de InlineNodes estruturados."""
    if isinstance(node, NumberASTNode):
        return [TextRun(node.value)]
    if isinstance(node, VariableASTNode):
        return [TextRun(node.name)]
    if isinstance(node, UnaryOpASTNode):
        return [SymbolNode(node.op)] + ast_to_inline_nodes(node.operand)
    if isinstance(node, GroupASTNode):
        return [SymbolNode("(")] + ast_to_inline_nodes(node.inner) + [SymbolNode(")")]
    if isinstance(node, FractionASTNode):
        return [
            FractionNode(
                numerator=ast_to_inline_nodes(_unwrap_group(node.numerator)),
                denominator=ast_to_inline_nodes(_unwrap_group(node.denominator)),
            )
        ]
    if isinstance(node, PowerASTNode):
        return [
            PowerNode(
                base=ast_to_inline_nodes(node.base),
                exponent=ast_to_inline_nodes(_unwrap_group(node.exponent)),
            )
        ]
    if isinstance(node, RootASTNode):
        return [
            RootNode(
                radicand=ast_to_inline_nodes(_unwrap_group(node.radicand)),
                index=ast_to_inline_nodes(_unwrap_group(node.index)) if node.index else [],
            )
        ]
    if isinstance(node, BinaryOpASTNode):
        if node.op == "":
            return ast_to_inline_nodes(node.left) + ast_to_inline_nodes(node.right)
        return (
            ast_to_inline_nodes(node.left)
            + [TextRun(" "), SymbolNode(node.op), TextRun(" ")]
            + ast_to_inline_nodes(node.right)
        )
    return []


def parse_expression_to_inlines(source: str) -> List[InlineNode]:
    """Atalho: faz o parsing da expressão e retorna os InlineNodes estruturados."""
    ast = parse_math_expression(source)
    return ast_to_inline_nodes(ast)


import re

_MIXED_MATH_SPAN_RE = re.compile(
    r"""
    (?:
        \(\s*[^()\n]+\s*\)\s*/\s*\(\s*[^()\n]+\s*\)   # (a+b)/(c+d) ou (1/2)/(3/4)
        |
        \(\s*\d+\s*/\s*\d+\s*\)\s*/\s*\(\s*\d+\s*/\s*\d+\s*\)
        |
        [√∛∜]\s*(?:\([^()\n]+\)|\{[^}\n]+\}|\d+)      # √49, √(x^2 + 1/4)
        |
        sqrt\s*\([^()\n]+\)                           # sqrt(x+1)
        |
        (?<![A-Za-z0-9_/])\d+\s*/\s*\d+(?![/\d])      # 1/2, 125/256
        |
        (?:\([^()\n]+\)|[A-Za-z0-9]+)\^(?:\([^()\n]+\)|[A-Za-z0-9]+)  # x^2, a^(n+1), (a-b)^3
        |
        [A-Za-z0-9]+[⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ]+                    # x², a³
        |
        [×÷±≠≤≥≈≡]                                    # operadores matemáticos isolados
    )
    """,
    re.VERBOSE,
)


def parse_mixed_line_to_inlines(
    line_text: str,
    fraction_enabled: bool = True,
    power_enabled: bool = True,
    root_enabled: bool = True,
) -> List[InlineNode]:
    """
    Converte uma linha digitada pelo usuário (texto misto + matemática)
    em InlineNodes estruturados sem quebrar prosa comum.
    """
    if not line_text:
        return [TextRun("")]

    # Tenta primeiro capturar frações aninhadas completas como "(1/2)/(3/4)" antes do regex genérico
    # Verifica se a linha inteira parece uma expressão matemática pura contendo fração/potência/raiz
    stripped = line_text.strip()
    if any(sym in stripped for sym in ("/", "^", "√", "∛", "∜", "sqrt(", "²", "³")) and not any(
        ch in stripped for ch in (",", ";", "?", "!")
    ):
        # Se toda a linha for válida como expressão matemática e não tiver palavras longas de prosa
        words = [w for w in re.findall(r"[A-Za-zÀ-ÿ]+", stripped) if w.lower() != "sqrt"]
        if all(len(w) <= 2 for w in words):
            try:
                inlines = parse_expression_to_inlines(stripped)
                if inlines:
                    return inlines
            except MathParseError:
                pass

    nodes: List[InlineNode] = []
    last = 0
    for m in _MIXED_MATH_SPAN_RE.finditer(line_text):
        start, end = m.span()
        if start > last:
            nodes.append(TextRun(line_text[last:start]))
        seg = m.group(0).strip()
        try:
            parsed = parse_expression_to_inlines(seg)
            # Respeita flags de configuração matemática
            filtered: List[InlineNode] = []
            for pnode in parsed:
                if isinstance(pnode, FractionNode) and not fraction_enabled:
                    filtered.append(TextRun(seg))
                elif isinstance(pnode, PowerNode) and not power_enabled:
                    filtered.append(TextRun(seg))
                elif isinstance(pnode, RootNode) and not root_enabled:
                    filtered.append(TextRun(seg))
                else:
                    filtered.append(pnode)
            nodes.extend(filtered)
        except MathParseError:
            nodes.append(TextRun(m.group(0)))
        last = end

    if last < len(line_text):
        nodes.append(TextRun(line_text[last:]))

    return nodes or [TextRun(line_text)]

