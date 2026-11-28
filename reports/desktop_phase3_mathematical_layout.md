# PISHO STUDIO — FASE 3: MATHEMATICAL LAYOUT ENGINE
## Relatório Técnico de Implementação

---

### 1. Visão Geral

A Fase 3 implementa o **MathematicalLayoutEngine**, motor responsável por interpretar, estruturar e calcular o posicionamento de expressões matemáticas no Pisho Studio.

**Objetivo atingido:** O aplicativo agora compreende a estrutura de expressões matemáticas (frações, potências, raízes, operadores), calcula suas métricas e dimensões, e integra essas informações no planejamento de páginas e visualização esquemática.

---

### 2. Arquitetura Implementada

#### 2.1 Novos Módulos Criados

| Arquivo | Responsabilidade |
|---------|------------------|
| `pishostudio_app/core/math_layout.py` | MathematicalLayoutEngine — parser, métricas, layout |
| `pishostudio_app/tests/test_math_layout.py` | 33 testes unitários |

#### 2.2 Módulos Atualizados

| Arquivo | Alterações |
|---------|------------|
| `pishostudio_app/core/planner.py` | Integração com MathematicalLayoutEngine |
| `pishostudio_app/gui/editor_tab.py` | Dialogs para inserção de fórmulas estruturadas |
| `pishostudio_app/gui/widgets/page_preview.py` | Visualização visual de frações, potências, raízes |
| `pishostudio_app/core/__init__.py` | Exports do módulo math_layout |

---

### 3. MathematicalLayoutEngine (`core/math_layout.py`)

#### 3.1 Estruturas de Dados

```python
# Tipos de elementos
MathLayoutElementType: FRACTION, SUPERSCRIPT, RADICAL, OPERATOR, 
                       PARENTHESIS, NUMBER, VARIABLE, GROUPED, TEXT

# Elemento estruturado
MathLayoutElement:
    - type: MathLayoutElementType
    - text, source_text
    - numerator, denominator (frações)
    - base, exponent (potências)
    - radicand, index (raízes)
    - children (expressões agrupadas)
    - metrics: MathLayoutMetrics
    - x, y (posição)

# Métricas
MathLayoutMetrics:
    - width, height, ascent, descent, baseline_offset
    - numerator_metrics, denominator_metrics
    - base_metrics, exponent_metrics
    - radical_metrics, index_metrics
```

#### 3.2 Parser de Expressões (`MathExpressionParser`)

**Frações reconhecidas:**
- `1/2`, `3/4`, `125/256` (simples)
- `(a+b)/(c+d)` (com parênteses)
- **Não interpreta:** datas (`23/11/2026`), URLs, caminhos (`D:/Github/Fonts`)

**Potências reconhecidas:**
- `x^2`, `x^3`, `2^10` (notação caret)
- `x²`, `x³`, `x⁴`... `x⁹` (unicode sobrescrito)
- `(a-b)³`, `(x+1)^n` (base complexa)

**Raízes reconhecidas:**
- `√49`, `√144`, `√(x+1)` (quadrada)
- `∛27`, `∛8` (cúbica)
- `∜16` (quarta)
- `√{radicando}`, `∛{radicando}` (com chaves)

**Operadores reconhecidos:**
`+`, `-`, `×`, `÷`, `=`, `≠`, `≤`, `≥`, `±`

**Agrupamentos:**
Parênteses `( )`, colchetes `[ ]`, chaves `{ }` preservam hierarquia

#### 3.3 Calculadora de Métricas (`MathMetricsCalculator`)

- Usa métricas reais da biblioteca de glifos quando disponíveis
- Fallback para estimativas baseadas em `WritingSettings` (escala, espaçamento)
- Integração opcional com `FractionRenderer` para medição precisa de frações
- Calcula: largura, altura, ascent, descent, baseline_offset

#### 3.4 Engine Principal (`MathematicalLayoutEngine`)

```python
engine = MathematicalLayoutEngine(
    writing_settings=WritingSettings(),
    fraction_renderer=FractionRenderer(),  # opcional
)

# Layout de uma linha
result = engine.layout_line("1/2 + 1/4 = 3/4", line_index=0)
# result: MathLayoutResult com expressions, total_width, total_height, warnings

# Métricas específicas
w, h = engine.get_fraction_metrics("125", "256", pauta_index=0)
w, h = engine.get_superscript_metrics("x", "2")
w, h = engine.get_radical_metrics("49", "2")
```

---

### 4. Integração com DocumentPlanner

#### 4.1 Atualizações em `planner.py`

- Adicionado `math_engine` como atributo do `DocumentPlanner`
- `parse_math_elements()` agora usa `MathExpressionParser` interno
- Novo método `_convert_layout_element()` para compatibilidade com `MathElement` do Document Model
- Planejamento usa métricas calculadas pelo math engine para:
  - Largura de frações (usa geometria duas pautas oficial)
  - Altura de potências e raízes
  - Quebra de linha respeitando elementos matemáticos atômicos

#### 4.2 Regras de Quebra de Linha

- **Frações nunca divididas** entre linhas (numerador + denominador mantidos juntos)
- **Potências mantidas** (base + expoente juntos)
- **Raízes mantidas** (símbolo + radicando juntos)
- Quebra controlada apenas em operadores (`+`, `-`, `×`, `÷`, `=`) quando necessário

---

### 5. Integração com Editor (`editor_tab.py`)

#### 5.1 Novos Dialogs de Inserção

| Dialog | Funcionalidade |
|--------|----------------|
| **Inserir Fração** | Campos para numerador e denominador (ex: `a+b` / `c+d`) |
| **Inserir Potência** | Campos para base e expoente (usa unicode ²³⁴⁵⁶⁷⁸⁹ quando possível) |
| **Inserir Raiz** | Combo para tipo (√, ∛, ∜, personalizado) + campo radicando |

#### 5.2 Toolbar Atualizada

```
[Inserir Fração] | [Inserir Potência] | [Inserir Raiz] | [Frações rápidas] | [Potências rápidas] | [Raízes rápidas] | [Operadores] | [Mais símbolos]
```

- Ações principais abrem dialogs estruturados
- Menus rápidos mantidos para símbolos comuns
- Inserção preserva texto original no editor

---

### 6. Integração com Preview (`page_preview.py`)

#### 6.1 Visualização Estruturada

| Elemento | Representação Visual |
|----------|---------------------|
| **Fração** | Numerador acima, barra horizontal, denominador abaixo |
| **Potência** | Base na linha, expoente menor e elevado à direita |
| **Raiz** | Símbolo radical (√, ∛, ∜) + vinculum (linha horizontal) + radicando |
| **Outros** | Retângulo colorido com texto |

#### 6.2 Cores por Tipo

- Frações: Vermelho (#B43232)
- Potências: Roxo (#6432B4)
- Raízes: Verde (#329664)
- Operadores: Azul (#3264C8)
- Texto normal: Cinza escuro

---

### 5. Testes Implementados

#### 5.1 `test_math_layout.py` — 33 testes

| Classe | Testes | Cobertura |
|--------|--------|-----------|
| `TestMathExpressionParser` | 17 | Frações, potências, raízes, operadores, casos negativos |
| `TestMathMetricsCalculator` | 4 | Texto, frações, potências, raízes |
| `TestMathematicalLayoutEngine` | 7 | Linhas, métricas específicas, documento |
| `TestIntegrationWithPlanner` | 3 | Integração planner + math engine |

#### 5.2 Casos de Teste Principais

**Frações:**
- ✅ `1/2`, `3/4`, `125/256`
- ✅ `(a+b)/(c+d)`
- ✅ **Não interpreta:** `23/11/2026`, `D:/Github/Fonts`, `site.com/path`

**Potências:**
- ✅ `x^2`, `x^3`, `(a-b)^3`, `2^10`
- ✅ `x²`, `x³`, `x⁴`... `x⁹`

**Raízes:**
- ✅ `√49`, `√(x+1)`, `∛27`, `∜16`

**Expressões completas:**
- ✅ `1/2 + 1/4 = 3/4`
- ✅ `3/4 - 1/2 = 1/4`
- ✅ `24 × 13 = 312`
- ✅ `√144 + √81 = 21`
- ✅ `(5+3)×2 = 16`
- ✅ `2x + 6 = 20`

---

### 6. Resultados de Testes

```
133 passed, 1 skipped, 1 warning in 1.95s
```

- 100 testes originais (Fases 1-2) mantidos passando
- 33 novos testes (Fase 3) passando
- 1 teste skipped (zoom assíncrono em ambiente de teste)

---

### 7. Geometria de Frações (Conformidade Fase 3.12.3)

O math_engine respeita a geometria oficial:

- **PNG glifo:** 100 × 180 px, baseline Y=119
- **Pauta real (P):** de `baseline_positions.json`
- **Distância (D):** espaçamento real entre pautas (140 ou 141 px)
- **Pauta intermediária (T):** `T = P - D/2`
- **Numerador baseline:** T
- **Divisor U+2500:** traço central (Y=116 local) em T
- **Denominador baseline:** P
- **Escala números:** 100% (tamanho original)

**Não reintroduzido:** modelo anterior de redução 50%.

---

### 8. Limitações Conhecidas

1. **Parser não é um CAS completo** — não resolve expressões, apenas estrutura
2. **Métricas de glifos reais** — dependem de `FractionRenderer` carregado; sem ele usa estimativas
3. **Dialogs modais** — bloqueiam editor durante inserção (padrão Qt)
4. **Preview esquemático** — não renderiza glifos reais, apenas representação visual
4. **Unicode sobrescrito limitado** — apenas ²³⁴⁵⁶⁷⁸⁹; expoentes maiores usam `^`

---

### 9. Arquivos Entregues

#### Novos
- `pishostudio_app/core/math_layout.py` (1060 linhas)
- `pishostudio_app/tests/test_math_layout.py` (420 linhas)

#### Modificados
- `pishostudio_app/core/planner.py` (+ math_engine, parse integrado)
- `pishostudio_app/gui/editor_tab.py` (+ 3 dialogs de fórmula)
- `pishostudio_app/gui/widgets/page_preview.py` (+ desenho estruturado)
- `pishostudio_app/core/__init__.py` (+ exports math_layout)

---

### 10. Execução

```bash
# Executar aplicação
cd D:/Github/Fonts/PishoStudio
python -m pishostudio_app

# Executar todos os testes
python -m pytest pishostudio_app/tests/ -v
# 133 passed, 1 skipped
```

---

### 11. Critérios de Conclusão Atingidos

| Critério | Status | Evidência |
|----------|--------|-----------|
| 1. Parser reconhece frações, potências, raízes, operadores | ✅ | 17 testes parser |
| 2. Estruturas têm métricas e posições | ✅ | MathLayoutMetrics, 4 testes calculator |
| 3. Frações usam regras Fase 3.12.3 | ✅ | get_fraction_metrics usa geometria duas pautas |
| 4. DocumentPlanner calcula ocupação | ✅ | Integração planner + math_engine |
| 5. Preview representa estruturas | ✅ | _draw_fraction_visual, _draw_power_visual, _draw_root_visual |
| 6. Editor preserva texto original | ✅ | Dialogs inserem notação textual |
| 7. Datas/URLs/caminhos não confundidos | ✅ | 3 testes negativos passando |
| 8. Todos testes anteriores passam | ✅ | 133 passed total |

---

### 12. Próximos Passos (Fase 4)

1. **RenderingController** — pipeline de renderização raster completa
2. **Integração RasterGlyphCompositor** — usar glifos reais para frações/potências/raízes
3. **Composição de frações aninhadas** — suporte a frações dentro de frações
4. **Exportação PDF** — saída final do documento renderizado
5. **Aba Biblioteca Unicode** — gerenciamento visual de glifos

---

**Data:** 2026-11-23  
**Versão:** 1.0.0 — Fase 3 Completa  
**Testes:** 133 passing, 1 skipped  
**Linha de base:** Fases 1-2 (100 testes) mantidas