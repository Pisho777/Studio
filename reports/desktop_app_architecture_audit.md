# PISHO STUDIO — AUDITORIA DE ARQUITETURA E PLANO DE APLICATIVO DESKTOP

**Projeto:** `D:\Github\Fonts\PishoStudio`  
**Data:** 23/11/2026  
**Versão:** 1.0

---

## A. DIAGNÓSTICO ATUAL

### A.1 Estrutura de Diretórios

```
D:\Github\Fonts\PishoStudio\
├── engines/                      # Motores de composição (13 módulos)
│   ├── camera_simulator.py       # Simulador de câmera (Fase 4)
│   ├── glyph_compositor/         # Compositor de glifos (estrutura base)
│   ├── ink_compositor/           # Compositor de tinta esferográfica (4 modos A-D)
│   ├── paper_naturalization/     # Naturalização de papel (4 perfis A-D)
│   ├── photo_compositor/         # Composição fotográfica (Fase 4)
│   ├── procedural_paper/         # Geração procedural de papel (5 módulos)
│   ├── raster_glyph_compositor/  # Compositor raster + FractionRenderer
│   ├── sheet_ingestion/          # Ingestão de folhas
│   ├── template_generator/       # Gerador de templates
│   └── ttf_renderer/             # Renderizador TTF (fallback)
├── glyph_library/                # Biblioteca de caracteres Unicode
│   ├── input/Organizados/        # 125 PNGs RGBA nomeados por Unicode
│   ├── imported/                 # Glifos aprovados por categoria
│   ├── rejected/                 # Rejeitados com log
│   ├── manifest.json             # 1021 linhas, metadados completos
│   ├── index.json                # Índice
│   ├── importer.py               # Importador com validação SHA-256
│   ├── validator.py              # Validador
│   └── specimen_generator.py     # Gerador de espécimes
├── output/                       # Saídas de todas as fases (30+ pastas)
├── reports/                      # Relatórios técnicos (20+ arquivos)
├── tests/                        # Testes unitários
├── compose_exercicios_completos.py
├── generate_exercicios_naturalizado.py
├── test_phase3_12_3_fractions.py
└── ... (scripts de teste diversos)
```

### A.2 Tecnologias Utilizadas

| Tecnologia | Versão | Uso |
|------------|--------|-----|
| Python | 3.14.9 | Linguagem principal |
| Pillow/PIL | 10.x | Processamento de imagens |
| NumPy | 2.5.4 | Arrays, operações matriciais |
| OpenCV | 5.1.0 | Pós-processamento (fisheye, warp, resize) |
| fontTools | 4.x | Métricas de fonte TTF |
| random (stdlib) | - | Geração determinística com seeds |

### A.3 Motores Existentes — Estado Real

| Motor | Status | Validado Visualmente | Arquivos Principais |
|-------|--------|---------------------|---------------------|
| **TTF Renderer** | ✅ Implementado | Sim (teste A) | `engines/ttf_renderer/ttf_renderer.py` |
| **Glyph Compositor** | ⚠️ Estrutura apenas | Não | `engines/glyph_compositor/glyph_compositor.py` |
| **Ink Compositor** | ✅ 4 modos (A-D) | Sim (Fase 3.4-3.8) | `engines/ink_compositor/ink_compositor.py` + configs |
| **Paper Naturalization** | ✅ 4 perfis (A-D) | Sim (Fase 3.9) | `engines/paper_naturalization/` (7 módulos) |
| **Procedural Paper** | ✅ 5 variantes | Sim (Fase 3.3) | `engines/procedural_paper/` (5 módulos) |
| **Raster Glyph Compositor** | ✅ + FractionRenderer | Sim (Fases 3.6-3.12) | `engines/raster_glyph_compositor/` |
| **Fraction Renderer** | ✅ 3.12.3 (duas pautas) | Sim (última iteração) | `engines/raster_glyph_compositor/fraction_renderer.py` |
| **Photo Compositor** | ⚠️ Fase 4 experimental | Parcial | `engines/photo_compositor/photo_compositor.py` |
| **Camera Simulator** | ⚠️ Fase 4 experimental | Parcial | `engines/camera_simulator.py` |
| **Sheet Ingestion** | ✅ Estrutura | Teste | `engines/sheet_ingestion/sheet_ingestion.py` |
| **Template Generator** | ✅ Estrutura | Teste | `engines/template_generator/template_generator.py` |

### A.4 Biblioteca de Glifos — Estado

| Aspecto | Detalhes |
|---------|----------|
| **Total em Organizados/** | 125 arquivos PNG RGBA (100×180 px) |
| **Caracteres únicos** | ~121 (inclui maiúsculas, minúsculas, números, operadores, U+2500, U+00B1, U+00D7, U+00F7, U+2070-2079, U+2190-2193, U+2212, U+221A, U+221B, U+2260, U+2264, U+2265, U+2500) |
| **Variantes** | 4 (s, t, z, ±) |
| **Nomenclatura** | `U+XXXX.png` / `U+XXXX_vN.png` |
| **Manifest** | 1021 linhas, SHA-256, bounding boxes, bearings, ink_ratio |
| **Importador** | Validação completa (dimensões, alfa, duplicatas, recorte) |
| **Baseline oficial** | Y = 119 px (contado de cima para baixo) |

### A.5 Configurações Oficiais (Imutáveis)

| Item | Valor | Arquivo |
|------|-------|---------|
| Papel oficial | `D_recycled_fibers.png` (2480×3507, 300 DPI) | `output/phase3_3_paper_variants/` |
| Baseline positions | 23 pautas (Y: 210→3297, espaçamentos 140/141) | `output/phase3_5_2_baseline_calibration/baseline_positions.json` |
| Margens | Esquerda: 295 px, Direita: 177 px | Múltiplos configs |
| Glifo baseline | Y = 119 px | `glyph_library/manifest.json`, engines |
| Tinta | RGB(23, 63, 115) — #173F73 | `engines/ink_compositor/ink_config.py` |
| Opacidade | [0.98, 0.99, 1.00] | Múltiplos |
| Seed padrão | 42 | Universal |

### A.6 Testes Disponíveis

| Script | Fase | Descrição |
|--------|------|-----------|
| `test_phase3_9_paper_naturalization.py` | 3.9 | 4 perfis + samples + comparison |
| `test_phase3_10_opencv.py` | 3.10 | OpenCV validation (resize, warp, fisheye) |
| `test_phase3_12_fractions.py` | 3.12 | FractionRenderer v1 (50% escala) |
| `test_phase3_12_2_fractions.py` | 3.12.2 | FractionRenderer v2 (comparação escalas) |
| `test_phase3_12_3_fractions.py` | **3.12.3** | **Duas pautas, 100% escala, regras oficiais** |
| `generate_exercicios_naturalizado.py` | 3.12.3 | Exercícios completos em 8 páginas |
| `compose_exercicios_completos.py` | 3.7 | Composição original |

### A.7 Funcionalidades Principais

#### ✅ Implementado e Validado
1. **Geração de papel procedural** — 5 variantes, D_recycled_fibers aprovado
2. **Calibração de baseline** — 23 pautas, espaçamentos 140/141 px
3. **Composição de tinta** — 4 modos (A=controle, B=opacidade, C=textura, D=completo)
4. **Naturalização de escrita** — Escala 110%, spacing 8/40, jitter ±3/±2, rotação ±0.3°
5. **Naturalização de papel** — 4 perfis (A=original, B=sutil, C=natural, D=intenso), seed única por página
6. **FractionRenderer (3.12.3)** — Duas pautas verticais, T = P - D/2, números 100%, divisor U+2500 alinhado a T + 30px h-offset
7. **Importação de glifos** — Validação SHA-256, bounding box, bearings, categorias Unicode
8. **OpenCV integration** — Resize (fit/crop/stretch), warpPerspective, warpAffine, fisheye, interpolação
9. **Exportação PNG 300 DPI** — Com metadados JSON completos

#### ⚠️ Parcialmente Implementado
1. **Glyph Compositor** — Apenas estrutura/dataclasses, `compose_text()` levanta `NotImplementedError`
2. **Photo Compositor** — Fase 4 experimental (flash, iluminação, fisheye)
3. **Camera Simulator** — Fase 4 experimental
4. **Template Generator** — Estrutura básica

#### ❌ Inexistente / Planejado
1. **Editor de texto com planejamento automático** — Não existe
2. **Document Planner** — Não existe (cálculo de páginas, quebras, posições)
3. **Mathematical Layout Engine** — Apenas FractionRenderer isolado
4. **Interface gráfica** — Zero
5. **Exportação PDF** — Não validada (apenas PNG)
6. **Empacotamento executável** — Não iniciado

---

## B. ARQUITETURA PROPOSTA PARA O APLICATIVO DESKTOP

### B.1 Tecnologia Recomendada: **PySide6 (Qt for Python)**

**Justificativa técnica:**

| Critério | PySide6 | PyQt6 | Tkinter | CustomTkinter |
|----------|---------|-------|---------|---------------|
| Licença | LGPL v3 (compatível) | GPL v3 / Comercial | PSF (livre) | MIT |
| Windows nativo | ✅ Excelente | ✅ Excelente | ✅ Básico | ✅ Bom |
| Processamento imagem | ✅ QImage/QPixmap | ✅ QImage/QPixmap | ❌ Limitado | ❌ Limitado |
| High DPI (300 DPI) | ✅ Nativo | ✅ Nativo | ⚠️ Parcial | ⚠️ Parcial |
| Model/View/Delegate | ✅ Completo | ✅ Completo | ❌ Não | ❌ Não |
| Threading/Async | ✅ QThread/QRunnable | ✅ QThread | ✅ threading | ✅ threading |
| Empacotamento | ✅ PyInstaller/Nuitka | ✅ PyInstaller/Nuitka | ✅ PyInstaller | ✅ PyInstaller |
| Curva de aprendizado | Média | Média | Baixa | Baixa |
| Ecossistema Qt | ✅ Completo | ✅ Completo | - | - |

**Decisão:** PySide6 oferece o melhor equilíbrio entre licença (LGPL permite uso comercial com linking dinâmico), suporte nativo a high-DPI/imagens, modelo Model/View para bibliotecas grandes, e integração nativa com OpenCV/NumPy via `QImage.fromData()`.

### B.2 Estrutura de Módulos Proposta

```
pishostudio_app/
├── main.py                     # Entry point, QApplication setup
├── core/                       # Núcleo não-GUI (reutilizável)
│   ├── __init__.py
│   ├── config.py               # Configurações centralizadas (paths, constants)
│   ├── document.py             # Document model (texto, estrutura, páginas)
│   ├── planner.py              # DocumentPlanner (cálculo páginas, linhas, quebras)
│   ├── glyph_library.py        # GlyphLibraryManager (sync, index, variants)
│   ├── math_layout.py          # MathematicalLayoutEngine (fractions, ops)
│   ├── rendering.py            # RenderingController (orquestração)
│   └── postprocessing.py       # PostProcessingController (OpenCV)
├── gui/                        # Interface gráfica
│   ├── __init__.py
│   ├── main_window.py          # QMainWindow com abas
│   ├── editor_tab.py           # Aba 1: Editor + Planejamento
│   ├── render_tab.py           # Aba 2: Renderização + Personalização
│   ├── library_tab.py          # Aba 3: Biblioteca Unicode
│   ├── diagnostics_tab.py      # Aba 4: Diagnóstico + Config
│   ├── widgets/
│   │   ├── page_preview.py     # Visualização de página (esquemática)
│   │   ├── fraction_input.py   # Input de frações/fórmulas
│   │   ├── glyph_grid.py       # Grid de glifos com variantes
│   │   └── settings_panel.py   # Painéis de configuração
│   └── styles/                 # QSS themes
├── resources/                  # Assets embutidos
│   ├── paper/                  # D_recycled_fibers.png
│   ├── baselines/              # baseline_positions.json
│   └── fonts/                  # Pisho_Merged.ttf (fallback)
└── scripts/                    # Scripts legados (mantidos para compat)
```

### B.3 Comunicação Interface ↔ Motores

**Padrão:** **Command + Observer** com sinais Qt

```python
# Exemplo: DocumentPlanner emite sinais, GUI conecta slots
class DocumentPlanner(QObject):
    plan_updated = Signal(dict)           # {pages, lines, elements}
    fraction_detected = Signal(str, str)  # numerator, denominator
    
    def plan(self, text: str) -> DocumentPlan:
        # Lógica pura (sem GUI, sem PNGs reais)
        plan = self._calculate_layout(text)
        self.plan_updated.emit(plan.to_dict())
        return plan

class RenderingController(QObject):
    progress = Signal(int, str)           # %, message
    page_rendered = Signal(int, QImage)   # page_num, preview
    finished = Signal(list)               # [output_paths]
    
    def render_async(self, plan: DocumentPlan, settings: RenderSettings):
        # Executa em QThreadPool / QRunnable
        pass
```

**Vantagens:**
- GUI nunca bloqueia (renderização em background)
- Motores puros (testáveis unitariamente sem Qt)
- Estado do documento centralizado em `Document` model
- Undo/Redo via `QUndoStack` no `Document`

### B.4 Estratégia de Estado do Documento

```python
@dataclass
class Document:
    """Estado único da verdade (Single Source of Truth)."""
    raw_text: str                    # Texto bruto do editor
    structured: DocumentStructure    # Parágrafos, títulos, math, fractions
    plan: Optional[DocumentPlan]     # Resultado do planner
    render_settings: RenderSettings  # Configs da aba 2
    output_pages: List[OutputPage]   # Resultados da renderização
    modified: bool                   # Dirty flag
    
    # Serialização
    def to_json(self) -> str: ...
    @classmethod
    def from_json(cls, data: str) -> 'Document': ...
```

### B.5 Sincronização Unicode (Glyph Library)

```python
class GlyphLibraryManager(QObject):
    """Sincroniza com glyph_library/input/Organizados/ em tempo real."""
    
    library_changed = Signal()  # Novo arquivo detectado
    
    def __init__(self):
        self.organized_dir = Path("D:/Github/Fonts/PishoStudio/glyph_library/input/Organizados")
        self._index: Dict[str, List[GlyphVariant]] = {}
        self._watcher = QFileSystemWatcher([str(self.organized_dir)])
        self._watcher.directoryChanged.connect(self._rescan)
        self._rescan()
    
    def _rescan(self):
        # Re-lê apenas arquivos novos/modificados
        # Atualiza _index
        self.library_changed.emit()
    
    def get_variants(self, char: str) -> List[GlyphVariant]: ...
    def is_available(self, char: str) -> bool: ...
```

### B.6 Estratégia de Renderização (Lazy + Preview)

| Etapa | O que acontece | Thread |
|-------|----------------|--------|
| **Planejar** | Parser → estrutura → cálculo de linhas/páginas → preview esquemático | Main (rápido, ~ms) |
| **Pré-visualizar** | Renderiza com fonte sistema (não glifos reais) para layout | Main |
| **Renderizar** | Carrega glifos reais → compõe → tinta → papel → naturalização → OpenCV | Background (QRunnable) |
| **Exportar** | Salva PNG/PDF final | Background |

---

## C. ESPECIFICAÇÃO DAS TELAS (ABAS)

### Aba 1 — EDITOR (Principal)

```
┌─────────────────────────────────────────────────────────────────┐
│ Pisho Studio                                    [Renderizar ▼]  │
├──────────────────────────┬──────────────────────────────────────┤
│ EDITOR DE TEXTO          │ PLANEJAMENTO AUTOMÁTICO              │
│ ┌──────────────────────┐ │ ┌──────────────────────────────────┐ │
│ │ 4.4 CUBO DA DIFERENÇA│ │ │ 📄 Página 1 de 3                  │ │
│ │ Fórmula: (a-b)³ = ...│ │ │ ┌────────────────────────────────┐ │
│ │                        │ │ │ │ Linha 1: 4.4 CUBO DA DIFER... │ │
│ │ j) (x-2)³            │ │ │ │ Linha 2: Fórmula: (a-b)³ = ... │ │
│ │ a = x  b = 2         │ │ │ │ Linha 3: j) (x-2)³            │ │
│ │ = x³ - 3x²2 + ...    │ │ │ │  ████ FRAÇÃO 1/2               │ │
│ │                        │ │ │ │ Linha 4: ...                 │ │
│ └──────────────────────┘ │ │ └────────────────────────────────┘ │
│                          │ │ 📄 Página 2 de 3                  │ │
│ [Inserir Fração] [Fórmula]│ │ ┌────────────────────────────────┐ │
│                          │ │ │ Linha 1: k) (2x-9y)³           │ │
│                          │ │ │ ...                             │ │
│                          │ │ └────────────────────────────────┘ │
│                          │ │ 📄 Página 3 de 3                  │ │
│                          │ │ ┌────────────────────────────────┐ │
│                          │ │ │ Linha 1: 5) SIMPLIFIQUE...     │ │
│                          │ │ └────────────────────────────────┘ │
│                          │ │                                    │ │
│                          │ │ [Configurações do Documento ▼]     │ │
│                          │ │  Tamanho: [110%]  Espaçamento: [8] │ │
│                          │ │  Variação: [●] Natural [ ] Mínima  │ │
└──────────────────────────┴──────────────────────────────────────┘
```

**Comportamento:**
- Editor: `QPlainTextEdit` com syntax highlighting para math (`1/2`, `x²`, `√`)
- Digitação → debounce 300ms → `DocumentPlanner.plan()` → atualiza painel direito
- **NÃO** renderiza glifos reais no planejamento
- Botão "Renderizar" → abre dialog de confirmação → dispara `RenderingController`

### Aba 2 — RENDERIZAÇÃO E PERSONALIZAÇÃO

```
┌─────────────────────────────────────────────────────────────────┐
│ ESCRITA                    MATEMÁTICA              PAPEL E TINTA │
│ ┌────────────────────┐   ┌────────────────────┐  ┌────────────┐ │
│ │ Escala geral: [110%]│  │ Frações: [●] Ativas  │  │ Perfil: [C │
│ │ Espaç. chars: [8]   │  │ Potências: [●]      │  │  natural]  │
│ │ Espaç. palavras:[40]│  │ Raízes: [ ]         │  │  [A orig.] │
│ │ Variação tamanho:☑  │  │ Operadores: [× ÷]   │  │  [B sutil] │
│ │ Variação baseline:☑ │  │ Auto-fração: [●]    │  │  [D intenso]│
│ │ Rotação: [±0.3°]    │  │                      │  │            │
│ └────────────────────┘   └────────────────────┘  └────────────┘ │
│                                                                   │
│ PÓS-PROCESSAMENTO (OpenCV)                                       │
│ ┌──────────────────────────────────────────────────────────────┐ │
│ │ [ ] Fisheye    Intensidade: [0.1]  Direção: [Centro]        │ │
│ │ [ ] Redimensionar   Modo: [Fit ▼]  Alvo: [1017×1582]        │ │
│ │ [ ] Perspectiva     Suave: [●]                                │ │
│ └──────────────────────────────────────────────────────────────┘ │
│                                                                   │
│ [Renderizar Documento]                    [Exportar: PNG ▼ PDF]  │
└─────────────────────────────────────────────────────────────────┘
```

### Aba 3 — BIBLIOTECA UNICODE

```
┌─────────────────────────────────────────────────────────────────┐
│ [🔍 Buscar: U+0041]  [Categoria: Maiúsculas ▼]  [Sincronizar]  │
├─────────────────────┬───────────────────────────────────────────┤
│ LISTA               │ DETALHE DO CARACTERE                       │
│ ┌─────────────────┐ │ ┌───────────────────────────────────────┐ │
│ │ A  U+0041  2 var│ │ │          [Imagem real 100×180]        │ │
│ │ B  U+0042  2 var│ │ │ Char: A        Unicode: U+0041        │ │
│ │ C  U+0043  2 var│ │ │ Variantes: 2    Categoria: Maiúscula  │ │
│ │ ...             │ │ │ Status: ✅ Validado                    │ │
│ │ a  U+0061  1 var│ │ │ Arquivo: U+0041.png                   │ │
│ │ b  U+0062  1 var│ │ │ Dimensões: 70×86 px (bbox)            │ │
│ └─────────────────┘ │ │ Bearing: L=18, R=12   Advance: 100    │ │
│                     │ │ ┌───────────────────────────────────┐  │ │
│ [Faltando: 12]      │ │ │ Variante 0  │ Variante 1          │  │ │
│ [Duplicadas: 0]     │ │ │ [img]       │ [img]               │  │ │
│                     │ │ └───────────────────────────────────┘  │ │
└─────────────────────┴───────────────────────────────────────────┘
```

**Sincronização:** `QFileSystemWatcher` em `glyph_library/input/Organizados/` → auto-refresh.

### Aba 4 — DIAGNÓSTICO E CONFIGURAÇÕES

```
┌─────────────────────────────────────────────────────────────────┐
│ SISTEMA                    MOTORES                    RECURSOS  │
│ ┌────────────────────┐   ┌────────────────────┐  ┌───────────┐ │
│ │ Projeto: D:\...    │   │ TTF Renderer: ✅     │  │ Papel: ✅ │
│ │ Python: 3.14.9     │   │ Ink Compositor: ✅   │  │ Baselines:✅│
│ │ OpenCV: 5.1.0      │   │ Paper Nat.: ✅       │  │ Glifos: 121│
│ │ PySide6: 6.8.x     │   │ Fraction Rend.: ✅   │  │ Variants: 4│
│ │ Threads: 8         │   │ OpenCV: ✅           │  │ TTF: ✅    │
│ └────────────────────┘   └────────────────────┘  └───────────┘ │
│                                                                   │
│ LOGS E RELATÓRIOS                                                 │
│ ┌──────────────────────────────────────────────────────────────┐ │
│ │ [Abrir pasta output]  [Abrir relatórios]  [Exportar diagnóstico]│ │
│ └──────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

---

## D. FLUXO DE DADOS

```
┌─────────────┐     ┌──────────────┐     ┌─────────────┐     ┌──────────────┐
│   EDITOR    │────▶│  PLANNER     │────▶│  MATH       │────▶│  RENDERER    │
│  (Texto)    │     │  (Páginas,   │     │  LAYOUT     │     │  (Glifos +   │
│             │     │   Linhas,    │     │  (Frações,  │     │   Tinta +    │
│             │     │   Quebras)   │     │   Operadores)│    │   Papel)     │
└─────────────┘     └──────────────┘     └─────────────┘     └──────────────┘
      │                   │                   │                   │
      │ raw_text          │ plan              │ math_elements     │ pages[]
      │                   │                   │                   │
      ▼                   ▼                   ▼                   ▼
┌─────────────┐     ┌──────────────┐     ┌─────────────┐     ┌──────────────┐
│ Document    │     │ Preview      │     │ Glyph       │     │ Export       │
│ Model       │     │ (Esquemático)│     │ Library     │     │ PNG/PDF      │
└─────────────┘     └──────────────┘     └─────────────┘     └──────────────┘
```

**Detalhamento:**

1. **Editor → Planner:** Texto bruto → Parser identifica parágrafos, títulos, math (`1/2`, `x²`), frações
2. **Planner → Math Layout:** Elementos math detectados → `FractionRenderer.compose_fraction()` para métricas (largura, altura)
3. **Planner → Preview:** Calcula linhas/páginas usando métricas aproximadas (fonte sistema), mostra esquema
4. **Usuário ajusta configs → Renderer:** Carrega glifos reais → compõe frações → aplica tinta → papel → naturalização → OpenCV
5. **Renderer → Export:** Salva PNG 300 DPI + metadata JSON

---

## E. FUNCIONALIDADES AUSENTES (OBRIGATÓRIAS)

| # | Funcionalidade | Prioridade | Esforço | Dependências |
|---|----------------|------------|---------|--------------|
| 1 | **Editor de texto com syntax highlighting math** | Crítica | Médio | PySide6 `QSyntaxHighlighter` |
| 2 | **DocumentPlanner (cálculo páginas/linhas)** | Crítica | Alto | Métricas da glyph library |
| 3 | **MathematicalLayoutEngine (além de frações)** | Crítica | Alto | FractionRenderer + operadores |
| 4 | **RenderingController (orquestração async)** | Crítica | Alto | Todos motores + QRunnable |
| 5 | **Interface PySide6 (4 abas + widgets)** | Crítica | Muito Alto | PySide6, core modules |
| 6 | **GlyphLibraryManager (sync tempo real)** | Alta | Médio | QFileSystemWatcher |
| 6 | **Preview esquemático de páginas** | Alta | Médio | QGraphicsView / QPainter |
| 7 | **Exportação PDF validada** | Média | Médio | reportlab / fpdf2 |
| 8 | **Empacotamento executável (PyInstaller)** | Alta | Médio | Spec file, recursos externos |
| 9 | **Sistema de configurações persistentes** | Média | Baixo | QSettings / JSON |
| 10 | **Undo/Redo no editor** | Média | Baixo | QUndoStack |

### Melhorias Futuras (Pós-MVP)
- Múltiplos documentos (tabs)
- Templates de documentos
- Biblioteca de exercícios pré-definidos
- OCR para importar PDFs existentes
- Sincronização em nuvem da glyph library

---

## F. PLANO DE IMPLEMENTAÇÃO (FASES CURTAS)

### Fase 1 — Fundação (Semanas 1-2)
| Task | Entregável | Critério |
|------|------------|----------|
| 1.1 Setup PySide6 + projeto estrutura | `pishostudio_app/` compila | `python -m pishostudio_app` abre janela vazia |
| 1.2 Core config + Document model | `core/config.py`, `core/document.py` | Testes unitários passam |
| 1.3 GlyphLibraryManager + sync | `core/glyph_library.py` | Detecta arquivo novo em Organizados/ |
| 1.4 Settings persistentes (QSettings) | `core/settings.py` | Configs sobrevivem restart |

### Fase 2 — Editor + Planner (Semanas 3-4)
| Task | Entregável | Critério |
|------|------------|----------|
| 2.1 Editor com syntax highlighting math | `gui/editor_tab.py` | `1/2`, `x²`, `√49` destacados |
| 2.2 DocumentPlanner (linhas/páginas) | `core/planner.py` | Texto de 50 linhas → 3 páginas corretas |
| 2.3 Preview esquemático páginas | `gui/widgets/page_preview.py` | Mostra "Página 1: Linhas 1-21" |
| 2.4 Integração Editor ↔ Planner (debounce) | Conexão sinais | Digitar → preview atualiza em <300ms |

### Fase 3 — Math Layout + Frações (Semana 5)
| Task | Entregável | Critério |
|------|------------|----------|
| 3.1 MathematicalLayoutEngine | `core/math_layout.py` | `1/2 + 1/4 = 3/4` → elementos posicionados |
| 3.2 Integração FractionRenderer | Reusa `fraction_renderer.py` | Frações no planner têm largura/altura corretas |
| 3.3 Input de frações no editor | `gui/widgets/fraction_input.py` | `Ctrl+F` abre dialog → insere `½` ou `1/2` |

### Fase 4 — Renderização + Controle (Semanas 6-7)
| Task | Entregável | Critério |
|------|------------|----------|
| 4.1 RenderingController (async) | `core/rendering.py` | Renderiza 8 páginas em background, GUI não trava |
| 4.2 Pipeline completo (glifos→tinta→papel→nat→OpenCV) | Integra motores | `complete_test_page.png` idêntico ao script atual |
| 4.3 Aba Renderização com controles | `gui/render_tab.py` | Perfis papel, fisheye, export PNG |

### Fase 5 — Interface Completa + Polish (Semana 8)
| Task | Entregável | Critério |
|------|------------|----------|
| 5.1 MainWindow + 4 abas | `gui/main_window.py` | Navegação fluida, estado preservado |
| 5.2 Aba Biblioteca Unicode | `gui/library_tab.py` | Grid com 121 chars, variantes clicáveis |
| 5.3 Aba Diagnóstico | `gui/diagnostics_tab.py` | Versões, status motores, abrir pastas |
| 5.4 Exportação PNG + PDF | `core/export.py` | PDF válido aberto no Adobe Reader |

### Fase 6 — Empacotamento + Entrega (Semana 9)
| Task | Entregável | Critério |
|------|------------|----------|
| 6.1 PyInstaller spec otimizado | `PishoStudio.spec` | Executável < 200MB, inicia < 5s |
| 6.2 Estrutura de instalação | `dist/PishoStudio/` | Recursos externos acessíveis |
| 6.3 Instalador (NSIS/Inno Setup) | `PishoStudio_Setup.exe` | Instala em `Program Files`, cria atalho |
| 6.4 Testes de aceitação | Checklist | Todos critérios do usuário atendidos |

---

## G. EMPACOTAMENTO — ESTRATÉGIA

### G.1 PyInstaller (Recomendado)

**Arquivo `PishoStudio.spec` otimizado:**
```python
# -*- mode: python -*-
block_cipher = None

# Coletar dados não-Python
datas = [
    ('D:/Github/Fonts/PishoStudio/output/phase3_3_paper_variants/D_recycled_fibers.png', 'assets/paper'),
    ('D:/Github/Fonts/PishoStudio/output/phase3_5_2_baseline_calibration/baseline_positions.json', 'assets/baselines'),
    ('D:/Github/Fonts/Usable/Pisho_Merged.ttf', 'assets/fonts'),
    ('D:/Github/Fonts/PishoStudio/glyph_library/input/Organizados', 'glyph_library/input/Organizados'),
    ('D:/Github/Fonts/PishoStudio/glyph_library/manifest.json', 'glyph_library'),
    ('D:/Github/Fonts/PishoStudio/glyph_library/index.json', 'glyph_library'),
    ('D:/Github/Fonts/PishoStudio/reports/fraction_composition_rules.md', 'reports'),
]

# Hidden imports para OpenCV, fontTools, etc.
hiddenimports = [
    'cv2', 'numpy', 'PIL', 'fontTools', 'PIL._imaging',
    'PySide6.QtCore', 'PySide6.QtGui', 'PySide6.QtWidgets',
    'PySide6.QtSvg', 'PySide6.QtPrintSupport',
]

a = Analysis(
    ['main.py'],
    pathex=['D:/Github/Fonts/PishoStudio/pishostudio_app'],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=['tkinter', 'matplotlib', 'pytest', 'notebook'],
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name='PishoStudio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,  # GUI app
    disable_windowed_traceback=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon='assets/icon.ico',
)
```

### G.2 Estrutura de Instalação (Runtime)

```
PishoStudio/
├── PishoStudio.exe              # ~50-80 MB (com UPX)
├── _internal/                   # PyInstaller runtime
├── assets/
│   ├── paper/D_recycled_fibers.png
│   ├── baselines/baseline_positions.json
│   └── fonts/Pisho_Merged.ttf
├── glyph_library/
│   ├── input/Organizados/       # 125 PNGs (sincronizável pelo usuário)
│   ├── manifest.json
│   └── index.json
├── config/
│   └── settings.json            # QSettings exportado
├── output/                      # Pasta padrão de saída
└── logs/
```

### G.3 Acesso a Recursos Externos (Crítico)

```python
# core/config.py — resolve paths em tempo de execução
import sys
from pathlib import Path

def get_app_root() -> Path:
    """Funciona tanto no script quanto no executável PyInstaller."""
    if getattr(sys, 'frozen', False):
        # Executável: sys._MEIPASS (temp) ou pasta do exe
        return Path(sys.executable).parent
    return Path(__file__).parent.parent

APP_ROOT = get_app_root()
ASSETS_DIR = APP_ROOT / 'assets'
GLYPH_LIBRARY_DIR = APP_ROOT / 'glyph_library'
OUTPUT_DIR = APP_ROOT / 'output'

# GlyphLibraryManager usa GLYPH_LIBRARY_DIR (não embutido!)
# Permite ao usuário adicionar PNGs em Organizados/ sem recompilar
```

### G.4 Atualizações Futuras

| Estratégia | Descrição |
|------------|-----------|
| **Auto-update** | Verifica GitHub Releases na inicialização, baixa novo `.exe` |
| **Glyph library sync** | Usuário gerencia `glyph_library/input/Organizados/` manualmente |
| **Config migration** | `settings.json` com versioning, migração automática |

---

## H. CRITÉRIOS DE CONCLUSÃO DA AUDITORIA

| # | Pergunta | Resposta |
|---|----------|----------|
| 1 | Como o Pisho Studio funciona atualmente? | Pipeline: Texto → Planner (ausente) → FractionRenderer + InkCompositor + PaperNaturalization → PNG 300 DPI. Motores isolados, scripts manuais. |
| 2 | Quais motores estão implementados? | 11 motores, 8 validados visualmente (TTF, Ink, Paper Nat, Procedural Paper, Raster Glyph, Fraction, OpenCV, Sheet Ingestion). 3 experimentais (Photo, Camera, Template). |
| 3 | Quais funções podem ser chamadas diretamente? | `FractionRenderer.compose_fraction()`, `InkCompositor.render_texto()`, `PaperNaturalizationEngine.naturalize_profile()`, `GlyphLibrary.import_all()`, `cv2` ops. |
| 4 | Como cada motor recebe/devolve dados? | Inputs: paths, strings, configs, seeds. Outputs: `PIL.Image`, `np.ndarray`, `List[dict]` metadata, arquivos PNG+JSON. |
| 5 | Como o editor planejará páginas sem renderizar glifos? | Usa métricas aproximadas (bbox médio da glyph library) + fonte sistema para preview esquemático. Glifos reais só no `RenderingController`. |
| 6 | Como a biblioteca Unicode será sincronizada? | `QFileSystemWatcher` em `glyph_library/input/Organizados/` → `GlyphLibraryManager._rescan()` → emite `library_changed` → GUI atualiza grid. |
| 7 | Como fórmulas/frações serão representadas? | Parser detecta `num/den` → `MathematicalLayoutEngine` cria `FractionElement` → `FractionRenderer` para métricas exatas → preview usa fonte sistema, render final usa glifos reais. |
| 8 | Como o usuário controlará a renderização? | Aba 2: perfis papel, escala, espaçamento, fisheye, OpenCV. Botão "Renderizar" → async → progress bar → preview pages → export. |
| 9 | Como o sistema será empacotado? | PyInstaller + spec otimizado. Recursos externos (`assets/`, `glyph_library/`) fora do exe. `sys._MEIPASS` para assets, pasta do exe para biblioteca sincronizável. |
| 10 | O que falta para o app completo? | Editor+Planner (crítico), MathLayoutEngine (crítico), RenderingController async (crítico), GUI 4 abas (crítico), PDF export, PyInstaller, testes. ~9 semanas. |

---

## I. PRÓXIMOS PASSOS IMEDIATOS

1. **Aprovação desta arquitetura** pelo usuário
2. **Criar estrutura `pishostudio_app/`** com `core/`, `gui/`, `resources/`
3. **Implementar Fase 1** (Fundação: config, Document, GlyphLibraryManager, Settings)
4. **Validar com usuário** a cada fase concluída

---

**Documento gerado automaticamente pela auditoria técnica.**  
**Não implementar interface sem aprovação prévia deste plano.**