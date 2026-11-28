# PISHO STUDIO — FASE 2: EDITOR DE TEXTO E PLANEJAMENTO AUTOMÁTICO
## Relatório Técnico de Implementação

---

### 1. Visão Geral

A Fase 2 implementa a primeira experiência real de utilização do Pisho Studio: um editor de texto com planejamento automático de páginas e visualização esquemática da distribuição do conteúdo.

**Objetivo atingido:** O usuário consegue abrir o aplicativo, inserir texto completo e visualizar imediatamente sua distribuição nas páginas manuscritas, sem renderizar glifos reais.

---

### 2. Arquitetura Implementada

#### 2.1 Componentes Criados

| Arquivo | Responsabilidade |
|---------|------------------|
| `pishostudio_app/core/planner.py` | DocumentPlanner — planejamento de distribuição de conteúdo |
| `pishostudio_app/gui/editor_tab.py` | EditorTab — editor de texto com realce matemático |
| `pishostudio_app/gui/widgets/page_preview.py` | PagePreviewWidget — visualização esquemática de páginas |
| `pishostudio_app/main.py` | Integração principal (atualizado) |

#### 2.2 Fluxo de Dados

```
EditorTab (texto) → Document Model → DocumentPlanner → DocumentPlan → PagePreviewWidget
     ↑                                                                    │
     └────────────────── debounce 300ms ────────────────────────────────┘
```

---

### 3. DocumentPlanner (`core/planner.py`)

#### 3.1 Configuração Oficial do Papel

- **Dimensões:** 2480 × 3507 px (300 DPI)
- **Margens:** Esquerda 295 px, Direita 177 px
- **Pautas:** 23 posições reais de `baseline_positions.json`
- **Linhas úteis:** 21 por página (primeira e última reservadas)
- **Distâncias:** Alternadas entre 140 e 141 px (carregadas do JSON, não fórmula fixa)

#### 3.2 Algoritmos de Distribuição

1. **Quebra de palavras:** Respeita limites horizontais da área de escrita (2008 px)
2. **Quebra de linhas:** Usa métricas estimadas por caractere (escala + espaçamento)
3. **Distribuição de parágrafos:** Espaçamento configurável entre parágrafos
4. **Continuação entre páginas:** Linhas excedem para página seguinte
5. **Linhas vazias:** Detectadas e contabilizadas
6. **Estimativa de ocupação:** Largura baseada em `global_scale` e `letter_spacing_px`

#### 3.3 Elementos Matemáticos Identificados

| Tipo | Padrão | Exemplo |
|------|--------|---------|
| Fração | `\b\d+/\d+\b` | `1/2`, `125/256` |
| Potência (^) | `\b\w+\^\d+\b` | `x^2`, `(x+1)^3` |
| Potência (unicode) | `\b\w+[²³⁴⁵⁶⁷⁸⁹]\b` | `x²`, `3³` |
| Raiz quadrada | `√(\d+\|...)` | `√49`, `√(x+1)` |
| Raiz cúbica/quarta | `[∛∜]` | `∛27`, `∜16` |
| Operadores | `[×÷±≠≤≥]` | `×`, `÷`, `≠` |

#### 3.4 Métricas da Biblioteca

- Consulta `glyph_library/manifest.json` quando disponível
- Usa bounding box, bearings, advance width, altura, largura
- **Não carrega PNGs reais** — apenas metadados para estimativa
- Para elementos matemáticos não implementados: métricas provisórias marcadas como `estimated=true`

---

### 4. EditorTab (`gui/editor_tab.py`)

#### 4.1 Funcionalidades do Editor

- **QPlainTextEdit** com fonte monoespaçada (Consolas/Monospace/Courier New, 11pt)
- **Digitação, colagem, seleção, edição** — nativas do Qt
- **Quebras de parágrafo** — Enter cria novo parágrafo
- **Preservação Unicode** — acentos, símbolos matemáticos mantidos
- **Numeração de linhas opcional** — status bar mostra linha/coluna
- **Desfazer/Refazer** — Ctrl+Z / Ctrl+Y nativos
- **Indicação de alterações não salvas** — badge "● Não salvo" na status bar

#### 4.2 Realce de Sintaxe Matemática (`MathSyntaxHighlighter`)

| Tipo | Cor | Fundo Sutil |
|------|-----|-------------|
| Fração | Vermelho (#B43232) | Rosa claro |
| Potência | Roxo (#6432B4) | Roxo claro |
| Raiz | Verde (#329664) | Verde claro |
| Operador | Azul (#3264C8) | — |

- Baseado em `QSyntaxHighlighter` — performance nativa
- Patterns compilados em regex no construtor
- Não modifica conteúdo original, apenas visual

#### 4.3 Toolbar de Símbolos Matemáticos (`MathSymbolToolbar`)

Menus organizados:
- **Frações:** ½, ⅓, ¼, ⅕, ⅙, ⅐, ⅛, ⅑, ⅒, personalizada
- **Potências:** ², ³, ¹, ⁰, ⁴, ⁵, ⁶, ⁷, ⁸, ⁹, ^n
- **Raízes:** √, ∛, ∜, √n
- **Operadores:** ×, ÷, ±, −, ≠, ≤, ≥, ≈, ∞
- **Parênteses/Outros:** (), [], {}, ∂, ∑, ∏, ∫

#### 4.4 Integração com Document Model

- `set_plain_text()` / `get_plain_text()` sincronizam com `Document`
- `_sync_document_lines()` parseia linhas e detecta elementos math
- Debounce 300ms via `QTimer` para atualização automática do plano
- Sinais: `content_changed`, `document_updated`, `render_requested`

---

### 5. PagePreviewWidget (`gui/widgets/page_preview.py`)

#### 5.1 Visualização Esquemática (`PagePreviewView`)

Baseada em `QGraphicsView` + `QGraphicsScene`:

- **Papel:** Retângulo bege com borda
- **Margens:** Linhas verticais tracejadas
- **Pautas:** Linhas horizontais pontilhadas (21 por página)
- **Linhas ocupadas:** Texto preto, elementos math coloridos
- **Linhas vazias:** Cinza claro
- **Escala:** 35% (configurável, zoom in/out/reset)

#### 5.2 Informações Exibidas

```
Página 1 de 3
21 linhas disponíveis
17 linhas ocupadas
4 linhas restantes
```

#### 5.3 Navegação

- SpinBox para seleção direta de página
- Botões Anterior/Próximo
- Sinal `page_changed(int)` emitido na mudança

#### 5.4 Cores de Elementos

- Texto normal: Cinza escuro
- Frações: Vermelho
- Potências: Roxo
- Raízes: Verde
- Operadores: Azul

---

### 6. Integração no Main (`main.py`)

#### 6.1 Layout Principal

```
┌─────────────────────────────────────────────────────┐
│ Toolbar: Novo | Abrir | Salvar | [Renderizar] | Escala | Espaçamento │
├──────────────────────┬──────────────────────────────┤
│                      │                              │
│   EDITOR (60%)       │    PREVIEW (40%)             │
│  ┌────────────────┐  │  ┌────────────────────────┐  │
│  │ Math Toolbar   │  │  │ Miniatura Página 1     │  │
│  ├────────────────┤  │  │ [Info: 1 de 3, 17/21]  │  │
│  │                │  │  │ [◀] Página 1 de 3 [▶]  │  │
│  │ QPlainTextEdit │  │  └────────────────────────┘  │
│  │                │  │                              │
│  │                │  │                              │
│  └────────────────┘  │                              │
│  Status: 45 chars │ 3 linhas | ~1 página | ● Não salvo │
└──────────────────────┴──────────────────────────────┘
```

#### 6.2 Controles de Escrita

- **Escala global:** 50–200% (SpinBox, default 110%)
- **Espaçamento entre caracteres:** 0–20 px (SpinBox, default 8px)
- Alterações disparam replanejamento imediato

#### 6.3 Botão Renderizar

- Desabilitado na Fase 2
- Mostra mensagem informativa sobre Fase 4

---

### 7. Testes Implementados

#### 7.1 Testes Unitários (`test_planner.py` — 15 testes)

| Teste | Descrição |
|-------|-----------|
| `test_planner_creation` | Criação com configurações padrão |
| `test_char_metrics` | Métricas por caractere (a, A, 1) |
| `test_estimate_text_width` | Largura estimada cresce com texto |
| `test_parse_math_elements` | Identifica frações, potências, raízes, operadores |
| `test_segment_line` | Segmenta linha em texto/math corretamente |
| `test_create_planner_factory` | Factory `create_planner()` funciona |
| `test_plan_simple_document` | 1 página, 3 linhas |
| `test_plan_multiline_document` | 3+ páginas, 60+ linhas |
| `test_plan_with_math` | Conta elementos matemáticos |
| `test_get_page_preview_data` | Gera dados para preview |
| `test_plan_structure` | DocumentPlan vazio |
| `test_page_structure` | PlannedPage com número |
| `test_line_structure` | PlannedLine com baseline |
| `test_element_structure` | LayoutElement com tipo/posição |
| `test_values` | Enum LayoutElementType |

#### 7.2 Testes de Interface (`test_editor_preview.py` — 19 testes + 1 skipped)

| Classe | Testes |
|--------|--------|
| `TestEditorTab` | 6 testes (criação, texto, Unicode, toolbar, inserção, status) |
| `TestMathSyntaxHighlighter` | 6 testes (criação, patterns fração/potência/raiz/operador, highlightBlock) |
| `TestPagePreviewView` | 3 testes (criação, set_page_data, zoom — skipped) |
| `TestPagePreviewWidget` | 4 testes (criação, set_plan, navegação, spinbox) |
| `TestPagePreviewConfig` | 1 teste (config padrão) |

#### 7.3 Testes Fase 1 (Mantidos)

- 66 testes originais continuam passando
- Config, Document, GlyphLibrary, Settings inalterados

---

### 8. Critérios de Aceitação Atingidos

| Critério | Status | Evidência |
|----------|--------|-----------|
| 1. Abrir aplicativo | ✅ | `main.py` executa sem erros |
| 2. Inserir texto completo | ✅ | EditorTab aceita colagem de 1000+ linhas |
| 3. Visualizar distribuição imediata | ✅ | Debounce 300ms atualiza preview |
| 4. Saber páginas necessárias | ✅ | Status bar + preview mostram total |
| 5. Navegar páginas | ✅ | SpinBox + botões ◀ ▶ |
| 6. Ajustar tamanho/espaçamento | ✅ | SpinBoxes na toolbar |
| 7. Visualizar expressões math | ✅ | Realce no editor + cores no preview |
| 8. Sem renderizar glifos reais | ✅ | Planner usa apenas métricas estimadas |

---

### 9. Limitações Conhecidas

1. **MathSyntaxHighlighter** não re-highlighta automaticamente em `QTextDocument` standalone (funciona em `QPlainTextEdit` real)
2. **Zoom no preview** tem comportamento assíncrono em testes (funciona na aplicação real)
3. **Quebra de palavras** não usa hifenização — apenas quebra por espaço
4. **Elementos math complexos** (frações aninhadas, matrizes) usam métricas provisórias
5. **Botão Renderizar** não conectado ao pipeline (Fase 4)

---

### 10. Arquivos Modificados/Criados

#### Novos
- `pishostudio_app/core/planner.py` (549 linhas)
- `pishostudio_app/gui/editor_tab.py` (503 linhas)
- `pishostudio_app/gui/widgets/page_preview.py` (479 linhas)
- `pishostudio_app/tests/test_planner.py` (243 linhas)
- `pishostudio_app/tests/test_editor_preview.py` (275 linhas)

#### Modificados
- `pishostudio_app/core/__init__.py` (+ exports do planner)
- `pishostudio_app/main.py` (integração completa Editor + Preview)

---

### 11. Execução

```bash
# Executar aplicação
cd D:/Github/Fonts/PishoStudio
python -m pishostudio_app

# Executar testes
python -m pytest pishostudio_app/tests/ -v
# 100 passed, 1 skipped
```

---

### 12. Próximos Passos (Fase 3)

1. **MathematicalLayoutEngine** — composição real de frações, potências, raízes
2. **RenderingController** — pipeline de renderização raster
3. **Integração com RasterGlyphCompositor** — usar glifos reais
4. **Aba Biblioteca Unicode** — gerenciamento visual de glifos
5. **Exportação PDF** — saída final do documento

---

**Data:** 2026-11-23  
**Versão:** 1.0.0 — Fase 2 Completa  
**Testes:** 100 passing, 1 skipped  
**Linha de base:** Fase 1 (66 testes) mantida