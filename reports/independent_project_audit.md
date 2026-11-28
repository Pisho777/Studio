# PISHO STUDIO — AUDITORIA TÉCNICA INDEPENDENTE

**Data da auditoria:** 2026-11-27  
**Diretório auditado:** `D:\Github\Fonts\PishoStudio`  
**Escopo:** Inspeção estática integral, análise arquitetural, auditoria de GUI, composição de glifos, matemática, testes, empacotamento PyInstaller e instalador Inno Setup.  
**Regra cumprida:** Nenhum arquivo de código, configuração, recurso ou binário existente foi modificado durante esta auditoria.

---

## 1. Resumo Executivo

O **Pisho Studio** encontra-se atualmente em estado **não funcional como aplicativo desktop**, tanto na execução a partir do código-fonte quanto no executável empacotado (`dist/PishoStudio/PishoStudio.exe`), apesar dos relatórios históricos (Fases 1 a 6) declararem conclusão e 146+ testes aprovados.

Os motores experimentais originais em `engines/` e os scripts de composição da raiz (`compose_exercicios_completos.py`, `naturalize_phase3_8.py`, `test_phase3_10_opencv.py`) contêm lógica funcional e visualmente validada em etapas anteriores. Contudo, a camada de integração `pishostudio_app/` apresenta **falhas estruturais graves** que impedem inicialização, renderização real, composição de tinta/papel/matemática/fisheye, exportação PDF e distribuição independente:

1. **Ambiente Python local sem dependências de GUI/CV/testes:** Os interpretadores disponíveis no sistema (`Python 3.14.8` em `pythoncore-3.14-64` e `Python 3.14.7` em `uv`) não possuem `PySide6` nem `cv2` instalados no momento desta auditoria. A execução de `pytest` falha já no plugin `pytest_early_plugin.py` com `ModuleNotFoundError: No module named 'PySide6'`.
2. **Falhas fatais de inicialização e execução na GUI (`pishostudio_app/main.py`):**
   - `MainWindow._setup_render_tab()` chama `self.render_tab.set_document(..., writing_settings=..., math_settings=..., render_settings=...)`, porém `RenderTab.set_document()` não aceita esses argumentos nomeados (`TypeError` garantido na inicialização da janela principal).
   - `self.current_document` permanece `None` após `_load_test_document()`, causando `AttributeError` ao salvar ou renderizar.
   - `create_document_from_text` e `PageRenderConfig` são chamados em `main.py` sem estarem importados (`NameError`).
3. **Pipeline de renderização quebrado e incompleto (`pishostudio_app/core/rendering.py`):**
   - `RenderWorker._compose_glyphs()` chama `variant.load_glyph_image()`, método **inexistente** em `GlyphVariant` (`pishostudio_app/core/glyph_library.py`), gerando `AttributeError` para todo caractere.
   - `RenderingController._check_completion()` chama `w.isFinished()` em `RenderWorker`, que herda de `QRunnable` (e não `QThread`), gerando `AttributeError`.
   - `RenderWorker._compose_math_element()` é um *stub* que retorna `None # Placeholder`. Frações (`FractionRenderer`), potências e raízes não são renderizadas.
   - `RenderWorker._apply_ink()` instancia o `InkCompositor` legado e retorna `composed_page` sem aplicar textura de tinta nem usar `FixedInkCompositor` (`engines/ink_compositor_fixed.py`).
   - `RenderWorker._naturalize_paper()` chama `engine.naturalize(config, seed=..., page_number=...)` **sem passar a página composta** — o método gera um papel em branco naturalizado e **descarta `ink_page`**.
   - `RenderWorker._apply_camera_perspective()` aplica `PerspectiveSimulator` (homografia 3D, explicitamente não aprovada para uso normal) e **ignora completamente o Fisheye**.
   - `sys.path.insert(0, "D:/Github/Fonts/PishoStudio")` hardcoded na linha 28 de `rendering.py`.
4. **Exportação PDF ausente:** `pishostudio_app/export/pdf_exporter.py` não existe no repositório (está comentado no `PishoStudio.spec`), e `RenderTab._export_pdf()` exibe apenas mensagem de log `"Funcionalidade em desenvolvimento"`.
5. **Testes mascaravam a realidade:** A suíte em `pishostudio_app/tests/` (151 funções `test_*` em 8 arquivos) depende de `pytest_early_plugin.py`, que **injeta `sys.frozen = True` e aponta caminhos para `dist/PishoStudio/_internal`**, além de usar mocks no lugar de `GlyphLibraryManager` e **nunca executar `RenderWorker.run()`, `MainWindow` ou o `.exe`**.

**Conclusão executiva:** O produto pode ser recuperado sem reescrita total, reaproveitando os motores validados (`FractionRenderer`, `FixedInkCompositor`, `PaperNaturalizationEngine` adaptado para aceitar imagem composta, `cv2.fisheye` e `GlyphLibraryManager`), mas exige refatoração estrutural do `pishostudio_app/core/rendering.py`, correção de contratos em `main.py`/`gui/`, eliminação de duplicações (`document.py` vs `settings.py`), remoção de caminhos absolutos e criação de testes de integração reais (inclusive para o executável).

---

## 2. Inventário da Estrutura

Estrutura observada em `D:\Github\Fonts\PishoStudio`:

| Diretório / Arquivo | Natureza | Quantidade / Observações |
|---|---|---|
| `pishostudio_app/` | Aplicativo desktop PySide6 | `main.py`, `core/` (7 módulos), `gui/` (4 abas + 2 widgets), `tests/` (8 arquivos de teste), `resources/` (vazio/sem uso) |
| `engines/` | Motores independentes | 10 subpastas (`glyph_compositor`, `glyph_database`, `ink_compositor`, `paper_naturalization`, `photo_compositor`, `procedural_paper`, `raster_glyph_compositor`, `sheet_ingestion`, `template_generator`, `ttf_renderer`) + 3 arquivos na raiz (`camera_simulator.py`, `ink_compositor_fixed.py`, `lighting_engine.py`) |
| `glyph_library/` | Biblioteca Unicode | `input/Organizados/` com **163 PNGs** (não 125 como em relatórios antigos), `manifest.json`, `index.json`, `importer.py`, `validator.py`, `specimen_generator.py`, `lowercase/`, `rejected/`, `specimens/` |
| `output/` | Saídas experimentais e ativos oficiais | 36 subpastas (`phase3_3_paper_variants/D_recycled_fibers.png`, `phase3_5_2_baseline_calibration/baseline_positions.json`, `exercicios_matematicos_completos/`, etc.) |
| `assets/` | Ícone do instalador/exe | Apenas `icon.ico` |
| `dist/PishoStudio/` | Build PyInstaller anterior | Contém `PishoStudio.exe` e `_internal/` (PySide6, cv2, numpy 2.5.4, PIL, `assets/`, `engines/`, `pishostudio_app/`) |
| `installer/` | Instalador Windows | `pishostudio.iss` (Inno Setup) |
| `tests/` | Scripts de validação das fases 2–4 | 21 scripts legados (`test_phase*.py`, `test_rollback_*.py`, `run_codex_ink_texture_integration.py`) |
| `reports/` | Relatórios históricos | 21 arquivos (inclui `phase6_runtime_resource_fix.md`) |
| Raiz (`*.py`, `*.spec`, `*.ini`) | Scripts legados e config | `compose_exercicios_completos.py`, `compose_phase3_7.py`, `naturalize_phase3_8.py`, `test_phase3_10_opencv.py`, `PishoStudio.spec`, `pytest.ini`, `pytest_early_plugin.py`, `pytest_pisho_plugin.py`, etc. |

---

## 3. Finalidade de Cada Módulo (`pishostudio_app/`)

| Módulo | Finalidade pretendida | Estado real verificado |
|---|---|---|
| `pishostudio_app/main.py` | Ponto de entrada, splash, janela principal com 6 abas | Quebrado no startup (`RenderTab.set_document` kwargs inválidos, `current_document=None`, `NameError` em `create_document_from_text` e `PageRenderConfig`) |
| `pishostudio_app/core/config.py` | Resolução de caminhos (dev/frozen/AppData), constantes oficiais | Parcialmente corrigido na Fase 6 (lazy getters), mas `_find_assets_dir()` tem fallback inconsistente (`output/phase3_3_paper_variants` + `/ "paper"`), `APP_ROOT` é `property` solta no módulo |
| `pishostudio_app/core/document.py` | Modelo único do documento (`Document`, `DocumentLine`, `DocumentPage`, settings) | Funcional como dataclasses, mas `WritingSettings`, `MathSettings` e `RenderSettings` estão duplicados em `settings.py` com campos incompatíveis |
| `pishostudio_app/core/settings.py` | Persistência via `QSettings` + fallback JSON | Funcional isoladamente, porém duplica dataclasses de `document.py` (`resize_target_w/h` vs `resize_target: tuple`) |
| `pishostudio_app/core/glyph_library.py` | Catálogo sincronizado com `Organizados/` via `QFileSystemWatcher` | Funcional no scan, mas **não implementa `GlyphVariant.load_glyph_image()`** exigido por `rendering.py` |
| `pishostudio_app/core/planner.py` | Distribuição esquemática em 21 pautas úteis e 23 coordenadas reais | Funcional para texto e detecção matemática básica, mas estima largura fixa (`32 * global_scale`) e não usa bbox real nem `FractionRenderer` por padrão |
| `pishostudio_app/core/math_layout.py` | Parser e cálculo de layout matemático (frações, potências, raízes) | Parser e métricas funcionais; integração com `FractionRenderer` existe como parâmetro opcional, mas nunca é injetada pela GUI |
| `pishostudio_app/core/rendering.py` | Orquestração assíncrona (`QThreadPool` + `RenderWorker`) | **Inoperante** (6 falhas críticas: `load_glyph_image`, `QRunnable.isFinished`, math stub, ink no-op, paper descarta escrita, fisheye ausente) |
| `pishostudio_app/gui/editor_tab.py` | Editor com syntax highlight, toolbar matemática e debounce de plano | Funcional para edição, mas duplica `RenderingController` próprio e `DocumentPlanner()` a cada sync de linhas |
| `pishostudio_app/gui/render_tab.py` | Painel de parâmetros e disparo/progresso de renderização | Parcial: `glyph_library=None` hardcoded em `_request_render()`, `_export_pdf` é stub, `QTimer.elapsed()` usado incorretamente (linha 720) |
| `pishostudio_app/gui/library_tab.py` | Navegador de glifos Unicode e variantes | Funcional para inspeção básica |
| `pishostudio_app/gui/diagnostics_tab.py` | Diagnóstico de sistema, motores e execução de testes | Funcional para checagem básica, mas `_run_test_suite()` usa `sys.executable` (falharia no `.exe` frozen) |
| `pishostudio_app/gui/widgets/page_preview.py` | Preview esquemático em `QGraphicsView` | Funcional para preview esquemático |
| `pishostudio_app/gui/widgets/result_viewer.py` | Visualizador de PNGs renderizados e toggle Fisheye | Funcional visualmente, mas botão Fisheye nunca habilita porque `camera_path` não gera fisheye |

---

## 4. Fluxo Real de Execução (vs. Fluxo Pretendido)

```mermaid
flowchart TD
    A["Usuário / EditorTab"] -->|raw_text| B["DocumentPlanner.plan_document()"]
    B -->|DocumentPlan 21 linhas/pág| C["PagePreviewWidget (esquemático)"]
    B -->|DocumentPlan| D["RenderingController.render_document()"]
    D -->|QThreadPool.start| E["RenderWorker.run()"]
    E -->|1. Papel base| F["PAPER_PATH -> Image.open (RGBA)"]
    E -->|2. Glifos| G["glyph_library.get_variant() -> FALHA: load_glyph_image() inexistente"]
    E -->|3. Matemática| H["_compose_math_element() -> STUB retorna None"]
    E -->|4. Tinta| I["_apply_ink() -> NO-OP retorna composed_page"]
    E -->|5. Naturalização| J["_naturalize_paper() -> BUG: descarta ink_page e gera papel em branco"]
    E -->|6. Pós-processamento| K["_apply_camera_perspective() -> PerspectiveSimulator (Fisheye ignorado)"]
    D -->|500ms QTimer| L["_check_completion() -> FALHA: QRunnable.isFinished() inexistente"]
    K -->|PNG| M["ResultViewer (sem PDF exporter)"]
```

---

## 5. Arquitetura e Dependências

- **Acoplamento GUI ↔ Core:** `core/glyph_library.py`, `core/settings.py` e `core/rendering.py` dependem diretamente de `PySide6` (`QObject`, `Signal`, `QTimer`, `QRunnable`, `QThreadPool`, `QSettings`).
- **Acoplamento Core ↔ Engines:** `core/rendering.py` depende de `engines/` usando `sys.path.insert(0, "D:/Github/Fonts/PishoStudio")`.
- **Caminhos absolutos nos motores:** `engines/raster_glyph_compositor/__init__.py`, `engines/raster_glyph_compositor/fraction_renderer.py`, `engines/paper_naturalization/config.py`, `engines/ink_compositor/ink_config.py`, `engines/ttf_renderer/ttf_renderer.py` e `engines/glyph_compositor/glyph_compositor.py` possuem constantes `D:/Github/Fonts/PishoStudio/...` no nível de módulo.
- **Modelos duplicados:** `WritingSettings`, `MathSettings` e `RenderSettings` existem em duplicata em `core/document.py` e `core/settings.py`.

(Consulte o mapa completo em [project_dependency_map.md](file:///d:/Github/Fonts/PishoStudio/reports/project_dependency_map.md).)

---

## 6. Estado Verdadeiro das Funcionalidades

| Funcionalidade | Declarado (Fases 1–6) | Estado Real Verificado |
|---|---|---|
| Abrir executável (`PishoStudio.exe`) | Concluído | Quebrado no código-fonte atual (`RenderTab.set_document` kwargs inválidos, `current_document=None`) |
| Digitar/colar texto e calcular páginas | Concluído | Funcional no `EditorTab` + `DocumentPlanner` (com métricas estimadas) |
| Preview esquemático das pautas | Concluído | Funcional em `PagePreviewWidget` |
| Alterar escala e espaçamento | Concluído | Parcial: `main.py` altera `self.current_document` (que é `None`) |
| Frações, potências e raízes na renderização | Concluído | **Não implementado** (`_compose_math_element` retorna `None`) |
| Consultar Unicode e variantes | Concluído | Funcional em `LibraryTab` (163 PNGs em `Organizados/`) |
| Renderizar com glifos reais | Concluído | **Quebrado** (`AttributeError: load_glyph_image`) |
| Textura de tinta (`#173F73`) | Concluído | **Não aplicado** (`_apply_ink` retorna `composed_page` sem `FixedInkCompositor`) |
| Naturalização do papel (perfis A–D) | Concluído | **Quebrado** (`_naturalize_paper` descarta a escrita e retorna papel em branco) |
| Fisheye (OpenCV) | Concluído | **Não implementado** em `RenderWorker` (aplica `PerspectiveSimulator` em vez de `cv2.fisheye`) |
| Exportar PNG | Concluído | Quebrado pelo pipeline de renderização |
| Exportar PDF | Concluído | **Inexistente** (`export/pdf_exporter.py` não existe; botão apenas loga mensagem) |
| Salvar e abrir `.pisho` | Concluído | Quebrado (`_save_document` grava texto puro; `create_document_from_text` não importado) |

---

## 7. Problemas Identificados e 8. Erros Críticos

Os problemas críticos, altos, médios e baixos estão catalogados em detalhe em [project_critical_issues.md](file:///d:/Github/Fonts/PishoStudio/reports/project_critical_issues.md). Os principais bloqueadores são:
- **CRIT-01:** `RenderTab.set_document()` recebe kwargs inexistentes em `main.py:487-496`.
- **CRIT-02:** `self.current_document` é `None` na inicialização em `main.py`.
- **CRIT-03:** `GlyphVariant.load_glyph_image()` inexistente (`rendering.py:324`).
- **CRIT-04:** `QRunnable.isFinished()` inexistente (`rendering.py:698`).
- **CRIT-05:** `_naturalize_paper()` descarta a página escrita (`rendering.py:438-442`).
- **CRIT-06:** `_compose_math_element()` é stub (`rendering.py:387-392`).
- **CRIT-07:** `_apply_ink()` é no-op (`rendering.py:399-425`).
- **CRIT-08:** Fisheye não implementado no pipeline (`rendering.py:448-471`).
- **CRIT-09:** `NameError` em `main.py:592,595` (`create_document_from_text`) e `main.py:649` (`PageRenderConfig`).
- **CRIT-10:** `pishostudio_app/export/pdf_exporter.py` inexistente.

---

## 9. Falhas de Integração

1. **Dois `RenderingController` concorrentes:** `main.py` cria um `RenderingController` e `EditorTab.__init__()` cria outro independente.
2. **`RenderTab._request_render()` passa `glyph_library=None`** (linha 681) e `self._last_output_dir` nunca é atribuído (`_open_output_folder` falha).
3. **`RenderTab._on_render_started()`** instancia `QTimer()` e depois chama `self._render_start_time.elapsed()`, mas `QTimer` não possui `.elapsed()` (`QElapsedTimer` possui) — gera `AttributeError` no primeiro callback de progresso.
4. **`EditorTab._sync_document_lines()`** instancia um novo `DocumentPlanner()` (lendo `baseline_positions.json` do disco) a cada linha digitada após o debounce.
5. **Incompatibilidade de `RenderSettings`:** `document.py` define `resize_target: tuple`, enquanto `settings.py` define `resize_target_w: int` e `resize_target_h: int`.

---

## 10. Análise da GUI

- A estrutura visual das 6 abas (Editor, Renderização, Preview, Resultados, Biblioteca, Diagnóstico) está bem organizada em PySide6.
- Porém, há **desconexão de estado**: `MainWindow` não inicializa `self.current_document = create_empty_document()`, não sincroniza `scale_spin` / `spacing_spin` da barra principal com `RenderTab`, e `DiagnosticsTab._run_test_suite()` tenta rodar `sys.executable -m pytest`, o que falha em executável empacotado.

---

## 11. Análise da Composição de Glifos

Comparando `compose_exercicios_completos.py` / `naturalize_phase3_8.py` (scripts aprovados) com `pishostudio_app/core/rendering.py`:
- **Scripts aprovados:**
  - Calculam `bbox_left`, `bbox_right`, `bbox_top`, `bbox_bottom`, `bbox_width`, `bbox_height` via canal alfa.
  - Usam `global_scale = 1.10`, `letter_spacing_px = 8`, `word_spacing_px = 40`, jitter de posição/baseline/escala/rotação e `OPACITY_LEVELS = [0.98, 0.99, 1.00]`.
  - Aplicam `FixedInkCompositor.compose_mask()` com pigmento aditivo RGB (`#173F73`).
- **Aplicativo atual (`rendering.py`):**
  - Falha ao carregar o PNG (`load_glyph_image()` não existe).
  - Mesmo se carregasse, cola com `paste_x = x + h_jitter` ignorando `left_bearing`/`bbox_left` e não usa seleção sem repetição consecutiva de variantes.
  - Não aplica `FixedInkCompositor`.

---

## 12. Análise Matemática

- `core/math_layout.py` possui parser funcional (`MathExpressionParser`) para frações (`1/2`, `(a+b)/(c+d)`), potências (`x^3`, `x²`), raízes (`√49`, `∛27`) e operadores.
- `engines/raster_glyph_compositor/fraction_renderer.py` implementa corretamente a regra de duas pautas (`T = P - D/2`, numerador em `T`, divisor `U+2500` com centro em `T`, denominador em `P`, escala 100%).
- **Gap:** Na renderização real (`rendering.py`), `_compose_math_element()` retorna `None` e `DocumentPlanner` não recebe `FractionRenderer` por padrão.

---

## 13. Análise de Memória e Desempenho

- **Concorrência insegura em `RenderWorker`:** `page_rng` é local, mas `self._results.append(result)` e leitura de `self.glyph_library` ocorrem em threads do `QThreadPool` sem `QMutex`/`threading.Lock`.
- **Reabertura repetida de arquivos:** `_load_base_paper()` abre `D_recycled_fibers.png` (2480×3507 RGBA) do disco por página; `PaperNaturalizationEngine()` também recarrega o papel e o `baseline_positions.json` dentro de cada worker; `baseline_positions.json` é reaberto em `_compose_glyphs()` e em cada `DocumentPlanner()`.
- **Cache de glifos:** Os 163 PNGs (100×180 RGBA ≈ 72 KB cada em memória ≈ 11,7 MB total) cabem facilmente em cache único em memória, evitando I/O repetido por caractere.

---

## 14. Análise do Empacotamento (PyInstaller e Inno Setup)

- `PishoStudio.spec` inclui `assets/paper/D_recycled_fibers.png`, `assets/baselines/baseline_positions.json` e `D:\Github\Fonts\Usable\Pisho_Merged.ttf` em `assets/fonts`.
- **`pdf_exporter.py` está comentado** no `.spec` porque o arquivo não existe.
- **`fpdf2` está em `hiddenimports`**, mas não há uso no código atual.
- **`config.py` (Fase 6)** já implementa busca em `_internal/assets` e `assets` no `_MEIPASS`, e lê `HKCU\Software\PishoStudio\GlyphLibraryPath` (gravado pelo `installer/pishostudio.iss`).
- **Problemas remanescentes no empacotamento:**
  1. `rendering.py` ainda faz `sys.path.insert(0, "D:/Github/Fonts/PishoStudio")` e os módulos em `engines/` têm caminhos `D:/Github/Fonts/...` hardcoded no topo do arquivo (mesmo quando importados com parâmetros, alguns usam `FONT_PATH` ou `PAPER_PATH` globais).
  2. `installer/pishostudio.iss` referencia `SetupIconFile=..\dist\PishoStudio\_internal\assets\icons\app.ico`, porém no projeto existe apenas `assets/icon.ico` (e não está copiado para `assets/icons/app.ico` no `.spec`).
  3. O executável nunca foi validado por teste automatizado headless pós-build.

---

## 15. Cobertura Real dos Testes

- **Arquivos encontrados em `pishostudio_app/tests/`:** 8 arquivos, totalizando **151 funções `test_*`** (`test_config.py`: 11, `test_document.py`: 22, `test_editor_preview.py`: 20, `test_glyph_library.py`: 11, `test_math_layout.py`: 33, `test_planner.py`: 19, `test_rendering.py`: 13, `test_settings.py`: 22).
- **Por que os testes não impediram as falhas:**
  1. `pytest_early_plugin.py` força `sys.frozen = True` e injeta paths de `dist/PishoStudio/_internal`, mascarando bugs de resolução de caminho em desenvolvimento.
  2. `test_rendering.py` usa `Mock()` para `glyph_library` e nunca executa `RenderWorker.run()` nem `RenderingController.render_document()` com fluxo completo.
  3. Não há nenhum teste instanciando `PishoStudioApp` / `MainWindow` (`main.py` não é testado em nenhum arquivo).
  4. Não há testes visuais automatizados comparando saída do app com os outputs aprovados, nem teste de smoke do `PishoStudio.exe`.
  5. Atualmente a suíte nem executa no Python do sistema por ausência de `PySide6` no interpretador padrão.

---

## 16. Comparação entre Código e Relatórios Anteriores

Os relatórios das Fases 1 a 6 afirmam conclusão integral do editor, matemática, renderização assíncrona, visualização, exportação PDF, empacotamento e correção de runtime. A auditoria demonstra que:
- **Fases 1–3 (`config`, `document`, `settings`, `glyph_library`, `planner`, `math_layout`)** têm base real aproveitável, embora com duplicação de classes entre `document.py` e `settings.py`.
- **Fases 4–5 (`rendering.py`, `main.py`, `render_tab.py`, `export/pdf_exporter.py`)** foram entregues com **placeholders e contratos quebrados** que nunca executaram uma renderização real ponta a ponta.
- **Fase 6 (`phase6_runtime_resource_fix.md`)** resolveu parcialmente o `QPainter` e lazy paths em `config.py`, mas não corrigiu `main.py` nem `rendering.py` nem o ícone do `.iss`.

---

## 17. Recomendações Técnicas e 18. Proposta de Arquitetura Final

1. **Manter PySide6**, pois a UI das 6 abas já está construída e o problema não é o framework, mas os contratos e o pipeline.
2. **Unificar modelos em `core/document.py`**, removendo as classes duplicadas de `core/settings.py`.
3. **Separar `core/` de `PySide6` onde possível:** `GlyphLibraryManager` e `RenderingController` podem manter sinais Qt apenas na camada de adaptador/controller, enquanto o motor de composição (`PageComposer`) deve ser Python puro (PIL + NumPy + OpenCV), 100% testável sem `QApplication`.
4. **Corrigir e unificar o pipeline de renderização:**
   `Document + DocumentPlan` → `PageComposer` (glifos reais de `GlyphLibraryManager` + `FractionRenderer` + potências/raízes) → `FixedInkCompositor.compose_mask()` → `PaperNaturalizationEngine` (aceitando array RGBA já composto, protegendo escrita e pautas) → `cv2.fisheye` opcional (preservando original e gerando derivado `_fisheye.png`) → Exportador PNG/PDF (`Pillow` ou `fpdf2`).
5. **Injetar caminhos via `core/config.py`** em todos os motores (`engines/`), eliminando `D:/Github/Fonts/...` hardcoded.

```mermaid
flowchart LR
    UI["GUI PySide6 (MainWindow + 6 Abas)"] --> DOC["Document Model (SSOT)"]
    DOC --> PLAN["DocumentPlanner + MathLayoutEngine"]
    PLAN --> CTRL["RenderingController (QThreadPool)"]
    CTRL --> COMP["PageComposer (Python Puro: Glifos + Frações + Potências/Raízes)"]
    COMP --> INK["FixedInkCompositor (Pigmento #173F73)"]
    INK --> PAPER["PaperNaturalizationEngine (Perfis A-D sobre página composta)"]
    PAPER --> FISH["FisheyeProcessor (cv2.fisheye opcional, preserva original)"]
    FISH --> EXP["PNG + PDF Exporter"]
```

---

## 19. Plano de Implementação Priorizado

| Fase | Classificação | Objetivo | Arquivos envolvidos | Critério objetivo de conclusão |
|---|---|---|---|---|
| **Fase R0** | Crítico (Ambiente) | Criar `.venv` reproduzível com `PySide6`, `opencv-python`, `pillow`, `numpy`, `fonttools`, `pytest`, `pyinstaller`, `fpdf2` e `requirements.txt` | `requirements.txt` (novo) | `pytest` executa sem `ModuleNotFoundError`; `python -m pishostudio_app` inicia |
| **Fase R1** | Crítico (Startup & Contratos) | Corrigir `main.py`, `RenderTab.set_document`, `QElapsedTimer`, `current_document` inicializado, imports faltantes, unificação de `Settings` e `GlyphVariant.load_glyph_image()` | `pishostudio_app/main.py`, `gui/render_tab.py`, `gui/editor_tab.py`, `core/document.py`, `core/settings.py`, `core/glyph_library.py` | App abre sem exceções; Editar, Salvar `.pisho`, Abrir `.pisho` e Abrir `.txt` funcionam |
| **Fase R2** | Crítico (Pipeline Real) | Reescrever `RenderWorker` usando `PageComposer` real + `FixedInkCompositor` + `PaperNaturalizationEngine` (sobre página composta) + `FractionRenderer` + potências/raízes + `cv2.fisheye` (preservando original) + `QRunnable` completion tracking com `Lock` | `pishostudio_app/core/rendering.py`, `engines/paper_naturalization/paper_engine.py`, `engines/ink_compositor_fixed.py`, `engines/raster_glyph_compositor/fraction_renderer.py` | Renderização gera PNGs 2480×3507 com glifos reais, frações em 2 pautas, tinta `#173F73` com textura e `_fisheye.png` derivado |
| **Fase R3** | Funcionalidade Incompleta | Implementar `export/pdf_exporter.py` e conectar botões `Exportar PNG` / `Exportar PDF` em `RenderTab` e `ResultViewer` | `pishostudio_app/export/pdf_exporter.py` (novo), `gui/render_tab.py`, `PishoStudio.spec` | PDF multipágina A4 300 DPI gerado e validado |
| **Fase R4** | Crítico (Empacotamento) | Remover `D:/Github/Fonts/...` hardcoded, corrigir `SetupIconFile` no `.iss`, remover `pytest_early_plugin.py` hacks, adicionar testes de integração e smoke test do `.exe` fora do repo | `PishoStudio.spec`, `installer/pishostudio.iss`, `pishostudio_app/tests/` | `PishoStudio.exe` executado a partir de pasta isolada renderiza documento completo com biblioteca externa |
