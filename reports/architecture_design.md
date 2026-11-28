# PISHO STUDIO — ETAPA 2: NOVA ARQUITETURA (ATUALIZADA)

**Data:** 2026-11-27  
**Projeto:** `D:\Github\Fonts\PishoStudio`  
**Status:** Aprovada com ajustes técnicos obrigatórios

---

## 1. Princípios Arquiteturais

1. **Editor Único Orientado a Páginas (Experiência Word/WordPad):** O aplicativo abre diretamente em um canvas de páginas A4 pautadas. Não existe separação entre editor de texto e janela separada de preview.
2. **Domínio 100% Independente de Qt (`domain/`):**
   - `pishostudio_app/domain/` **não pode importar `PySide6` em nenhuma circunstância**.
   - O modelo `Document` e suas operações são Python puro. O histórico de edição (`QUndoStack`) reside na camada `ui/` por meio de adaptadores (`QUndoCommand`), sem acoplar o domínio ao Qt.
3. **Um Único Mecanismo de Composição (`RasterComposer`):**
   - Pré-visualização ao vivo e renderização final compartilham **exatamente o mesmo `RasterComposer`** e as mesmas regras tipográficas.
   - O preview utiliza resolução reduzida, cache por linha e invalidação incremental (*dirty-line*), mas **nunca** implementa uma lógica tipográfica paralela.
4. **Determinismo Estrito:**
   - Paginação, quebras de linha e posições tipográficas base são **100% determinísticas**.
   - A aleatoriedade visual (seleção de variantes, jitter sutil de posição/escala/rotação, opacidade) é aplicada **após** o planejamento, com seeds reproduzíveis por página e por elemento. A troca de variantes nunca altera a paginação.
5. **Single Source of Truth (SSOT) e Caminhos Portáteis:**
   - Um único `Document` alimenta editor, planner, preview, renderização final e `.pisho`.
   - Toda resolução de ativos passa por `engines/paths.py` (desenvolvimento, PyInstaller `_MEIPASS`, registro Windows `HKCU\Software\PishoStudio\GlyphLibraryPath` e `%APPDATA%\PishoStudio`).

---

## 2. Nova Estrutura de Diretórios e Módulos

```text
D:\Github\Fonts\PishoStudio\
├── .venv/                               # Ambiente virtual reproduzível
├── requirements.txt                     # Dependências validadas e fixadas
├── PishoStudio.spec                     # Empacotamento PyInstaller (etapa final)
├── pytest.ini                           # Configuração limpa
├── installer/
│   └── pishostudio.iss                  # Instalador Inno Setup
├── assets/                              # Ícones e ativos de interface
├── glyph_library/
│   └── input/Organizados/               # Biblioteca externa editável (163+ PNGs RGBA 100×180)
├── output/                              # Saídas oficiais e referências visuais
├── engines/                             # Motores independentes de GUI (Python puro)
│   ├── __init__.py
│   ├── paths.py                         # Resolução centralizada de caminhos (dev / frozen / user)
│   ├── glyph_store.py                   # Métricas tipográficas reais + cache em memória
│   ├── raster_composer.py               # Único compositor tipográfico (preview e render final)
│   ├── fraction_renderer.py             # Geometria de frações (2 pautas: T = P - D/2, U+2500)
│   ├── ink_compositor_fixed.py          # Compositor de tinta #173F73 aprovado
│   ├── paper_naturalization/            # Naturalização orgânica preservando as 23 pautas e escrita
│   ├── postprocess.py                   # OpenCV: apenas Fisheye aprovado + resize opcional
│   ├── ttf_fallback.py                  # Fallback explícito via Pisho_Merged.ttf
│   └── exporters.py                     # Exportação PNG (300 DPI) e PDF multipágina A4
├── pishostudio_app/                     # Aplicação Desktop
│   ├── __init__.py
│   ├── main.py                          # Bootstrap limpo
│   ├── domain/                          # Núcleo 100% puro (ZERO PySide6)
│   │   ├── __init__.py
│   │   ├── document.py                  # Document, Block, InlineNode, CursorPosition, Selection, Settings
│   │   ├── operations.py                # Operações puras de edição (insert, delete, paste, math) + inversos para Undo/Redo
│   │   ├── planner.py                   # DocumentPlanner determinístico + hit-testing lógico
│   │   └── math_parser.py               # Parser e AST matemática
│   ├── services/                        # Adaptadores Qt (QSettings, QFileSystemWatcher, QThreadPool)
│   ├── ui/                              # Interface PySide6 estilo Word + adaptadores QUndoStack
│   └── tests/                           # Testes unitários, integração real e UI
└── archive/                             # Código legado/experimental preservado
```

---

## 3. Métricas Tipográficas Reais (`GlyphStore`)

O `GlyphStore` preserva integralmente a geometria oficial dos recortes (`100 × 180 px`, PNG RGBA transparente, baseline local `Y = 119`) e distingue explicitamente:

- **Dimensões originais do PNG:** `png_width` (100 px), `png_height` (180 px).
- **Bounding box dos pixels visíveis:** `(bbox_left, bbox_top, bbox_right, bbox_bottom, bbox_width, bbox_height)` calculado sobre o canal alfa (`alpha > 0`).
- **Bearings:** `left_bearing = bbox_left`, `top_bearing = bbox_top`, `right_bearing = png_width - 1 - bbox_right`.
- **Advance width:** `advance_width` calculado a partir do `bbox_width` (ou largura própria para espaço/pontuação) + `letter_spacing_px`, **nunca** presumindo avanço fixo de 100 px para todos os glifos.
- **Baseline local:** `baseline_y = 119` (referência para alinhamento vertical às 21 pautas úteis de `baseline_positions.json`).
- **Espaçamento configurável:** `letter_spacing_px` entre caracteres e `word_spacing_px` entre palavras.

Para garantir **determinismo de paginação**, o `DocumentPlanner` utiliza uma métrica canônica determinística por caractere (derivada da variante primária `v0` ou média estável da entrada no `GlyphStore`), enquanto o jitter e a escolha de variantes ocorrem apenas na fase visual do `RasterComposer`, sem alterar quebras de linha ou página.

---

## 4. Modelo de Edição Completo

O modelo de edição reside em `domain/document.py` e `domain/operations.py` (puro Python), enquanto a UI mantém `QUndoStack` com `QUndoCommand`s finos que delegam para as operações do domínio:

1. **Cursor lógico (`LogicalPosition`):** `(block_index: int, node_index: int, char_offset: int)`. Para nós atômicos/estruturados (`FractionNode`, `PowerNode`, `RootNode`), o cursor pode estar *antes* (`offset=0`), *dentro* de um sub-slot (numerador/denominador/base/expoente/radicando) ou *após* (`offset=1`).
2. **Seleção (`SelectionRange`):** `(anchor: LogicalPosition, focus: LogicalPosition)`, suportando seleção dentro de um `TextRun`, entre múltiplos `TextRun`s, envolvendo nós matemáticos e entre múltiplos `ParagraphBlock`s.
3. **Inserção e exclusão de texto:** Operações atômicas `insert_text(doc, pos, text)` e `delete_range(doc, selection)` que dividem/mesclam `TextRun`s adjacentes e preservam o estado anterior para reversão exata.
4. **Colagem com múltiplas linhas:** `paste_text(doc, selection, multiline_text)` remove a seleção ativa (se houver), divide por `\n` criando novos `ParagraphBlock`s e retorna a nova posição lógica do cursor.
5. **Inserção, seleção e exclusão de fórmulas:** `insert_math_node(doc, pos, node)` insere `FractionNode`, `PowerNode` ou `RootNode` no ponto do cursor; seleção pode englobar o nó inteiro ou editar seus campos internos; exclusão remove o nó de forma reversível.
6. **Undo/Redo de operações compostas:** Cada operação no domínio produz um registro inverso (ou snapshot incremental de blocos afetados); na camada `ui/`, um `QUndoCommand` encapsula `redo()`/`undo()` e permite agrupar comandos compostos via `beginMacro()`/`endMacro()`.
7. **Replanejamento, quebras de linha e paginação:** Após qualquer mutação, o `DocumentPlanner` recalcula de forma determinística as `PlannedLine`s (quebrando palavras na margem direita `PAGE_W_PX - MARGIN_RIGHT_PX = 2303 px`) e distribui nas 21 pautas úteis por página (`baseline_positions.json[1:-1]`).
8. **Hit-testing:** O `DocumentPlanner` armazena `PlacedBox(rect_px, block_index, node_index, char_offset)` para cada caractere/nó; cliques do mouse na página são convertidos da coordenada visual `(x_view, y_view)` para `(x_page, y_page)` (dividindo pelo zoom) e resolvidos para a `LogicalPosition` mais próxima.

---

## 5. Um Único Mecanismo de Composição (`RasterComposer`)

```mermaid
flowchart LR
    PLAN["DocumentPlan (determinístico)"] --> RC["RasterComposer.compose_page(..., scale, apply_jitter, seed)"]
    RC -->|"Preview ao vivo (scale=0.35, dirty lines em cache)"| UI["PageCanvas (QPainter)"]
    RC -->|"Render final (scale=1.0, 2480x3507)"| INK["FixedInkCompositor (#173F73)"]
    INK --> PAPER["PaperNaturalizationEngine v2 (preserva 23 pautas e tinta)"]
    PAPER --> POST["OpenCV Fisheye opcional (preserva original)"]
    POST --> EXP["PNG 300 DPI / PDF A4"]
```

- **Mesma regra tipográfica:** `RasterComposer` é a única fonte de posicionamento físico de glifos, frações (`FractionRenderer`), potências e raízes.
- O preview apenas passa `scale=zoom` (ou compõe linhas específicas via `compose_line(...)`) e reutiliza o cache de linhas não modificadas.

---

## 6. Naturalização do Papel (Preservação do Oficial)

- O arquivo oficial `D_recycled_fibers.png` (2480×3507, 300 DPI) é preservado como referência base.
- O `PaperNaturalizationEngine` v2 aplica variações orgânicas sutis (fibras, variação tonal de baixa frequência, micro-manchas não uniformes, variação de superfície) por página (`seed + page_index * 10000`), **sem apagar a textura natural ao redor das 23 pautas** e **protegendo integralmente a geometria/legibilidade das pautas e a textura da tinta azul `#173F73`**.
- Nenhuma substituição do papel oficial será feita sem comparação visual lado a lado e aprovação explícita.

---

## 7. Validação do Ambiente e Dependências

- Antes de fixar definitivamente o Python 3.14, a Etapa 1 de implementação valida a criação de `.venv` com `PySide6`, `Pillow`, `numpy`, `opencv-python`, `fontTools`, `fpdf2` e `pytest`, registrando as versões exatas em `requirements.txt` e no relatório da etapa.
