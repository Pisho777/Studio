# PISHO STUDIO — LISTA PRIORIZADA DE FALHAS CRÍTICAS

**Data:** 2026-11-27  
**Legenda de severidade:** `CRÍTICO` (impede execução/entrega), `ALTO` (quebra funcionalidade essencial), `MÉDIO` (inconsistência/manutenção), `BAIXO` (melhoria).

---

## 1. Falhas Críticas (Bloqueadores)

| ID | Localização | Descrição exata verificada | Impacto |
|---|---|---|---|
| **CRIT-01** | `pishostudio_app/main.py:487-496` vs `gui/render_tab.py:785-788` | `MainWindow._setup_render_tab()` passa `writing_settings`, `math_settings` e `render_settings` para `RenderTab.set_document()`, que não aceita esses parâmetros. | `TypeError` imediato na criação da janela principal. |
| **CRIT-02** | `pishostudio_app/main.py:67,522-544,620,651` | `self.current_document` permanece `None` após inicialização e `_load_test_document()`. | `AttributeError` ao salvar (`.to_json()`) ou renderizar (`.render.paper_profile`). |
| **CRIT-03** | `pishostudio_app/core/rendering.py:324` vs `core/glyph_library.py:40` | `RenderWorker._compose_glyphs()` chama `variant.load_glyph_image()`, método ausente em `GlyphVariant`. | `AttributeError` em todo caractere; nenhuma página renderiza. |
| **CRIT-04** | `pishostudio_app/core/rendering.py:698` | `RenderingController._check_completion()` chama `w.isFinished()` em `RenderWorker(QRunnable)`. `QRunnable` não possui `isFinished()`. | `AttributeError` após 500ms do início da renderização; controller nunca conclui. |
| **CRIT-05** | `pishostudio_app/core/rendering.py:437-444` vs `engines/paper_naturalization/paper_engine.py:135-165` | `_naturalize_paper()` converte `ink_page` para `page_arr`, não o utiliza e chama `engine.naturalize(...)`, que sempre parte de `self._original_paper` (papel em branco). | **Toda a escrita renderizada é descartada**, salvando apenas papel em branco. |
| **CRIT-06** | `pishostudio_app/core/rendering.py:387-392` | `RenderWorker._compose_math_element()` retorna `None # Placeholder`. | Frações (`FractionRenderer`), potências e raízes não são renderizadas. |
| **CRIT-07** | `pishostudio_app/core/rendering.py:399-425` | `_apply_ink()` instancia o `InkCompositor` legado (sem `compose_mask`) e retorna `composed_page` intacta. | Textura de tinta `#173F73` (`FixedInkCompositor`) nunca é aplicada. |
| **CRIT-08** | `pishostudio_app/core/rendering.py:448-471` | `_apply_camera_perspective()` usa `PerspectiveSimulator` (não aprovado) e ignora `fisheye_enabled`, `fisheye_strength` e `fisheye_direction`. | Fisheye não funciona na renderização nem gera arquivo derivado. |
| **CRIT-09** | `pishostudio_app/main.py:592,595,649` | `create_document_from_text` e `PageRenderConfig` são usados sem import em `main.py`. | `NameError` ao abrir `.txt` e ao clicar em `RENDERIZAR`. |
| **CRIT-10** | `pishostudio_app/export/pdf_exporter.py` (ausente) e `gui/render_tab.py:773-774` | Módulo de exportação PDF não existe e `_export_pdf()` apenas registra log. | Requisito obrigatório de exportar PDF não implementado. |

---

## 2. Falhas Altas (Funcionalidade / Empacotamento / Testes)

| ID | Localização | Descrição exata verificada | Impacto |
|---|---|---|---|
| **HIGH-01** | Ambiente Python do sistema | Python 3.14.8 / 3.14.7 ativos não possuem `PySide6` nem `cv2` instalados; não há `requirements.txt` nem `.venv` no repo. | Impossível rodar app ou `pytest` direto do código-fonte no ambiente atual. |
| **HIGH-02** | `pytest_early_plugin.py` + `pishostudio_app/tests/test_rendering.py` | Plugin força `sys.frozen = True` e paths de `dist/PishoStudio/_internal`; `test_rendering.py` usa mocks e não testa `RenderWorker.run()` nem `MainWindow`. | Falsa sensação de segurança (151 testes sem validar inicialização ou renderização real). |
| **HIGH-03** | `pishostudio_app/gui/render_tab.py:681,710,720,766` | `_request_render()` passa `glyph_library=None`; `_on_render_started()` usa `QTimer()` com `.elapsed()` (`AttributeError`); `_last_output_dir` nunca é definido. | Crash no progresso e botões quebrados na aba Renderização. |
| **HIGH-04** | `pishostudio_app/core/rendering.py:28` e `engines/*.py` | `sys.path.insert(0, "D:/Github/Fonts/PishoStudio")` e constantes `D:/Github/Fonts/...` hardcoded nos motores. | Quebra portabilidade fora da máquina de desenvolvimento. |
| **HIGH-05** | `installer/pishostudio.iss:23` vs `PishoStudio.spec:141` | `.iss` exige `..\dist\PishoStudio\_internal\assets\icons\app.ico`, inexistente no projeto (só existe `assets/icon.ico`). | Compilação do instalador Inno Setup falha. |
| **HIGH-06** | `pishostudio_app/main.py:601-610` | `_save_document()` grava texto puro mesmo quando `_last_save_path` tem extensão `.pisho` ou `.json`. | Corrompe formato `.pisho` ao salvar alterações após "Salvar como". |

---

## 3. Falhas Médias (Arquitetura / Qualidade / Concorrência)

| ID | Localização | Descrição exata verificada |
|---|---|---|
| **MED-01** | `pishostudio_app/core/document.py` vs `core/settings.py` | Duplicação de `WritingSettings`, `MathSettings`, `RenderSettings` com divergência (`resize_target` vs `resize_target_w/h`). |
| **MED-02** | `pishostudio_app/core/rendering.py:719` | `self._results.append(result)` sem lock em callbacks vindos de threads do `QThreadPool`. |
| **MED-03** | `pishostudio_app/core/rendering.py:238,253,430` | Recarregamento repetido de `D_recycled_fibers.png`, `baseline_positions.json` e `PaperNaturalizationEngine` em cada página. |
| **MED-04** | `pishostudio_app/main.py:485` vs `gui/editor_tab.py` | Dois `RenderingController` independentes criados (`MainWindow` e `EditorTab`). |
| **MED-05** | `pishostudio_app/gui/editor_tab.py:618` | `_sync_document_lines()` instancia novo `DocumentPlanner()` para cada linha do documento. |
| **MED-06** | `pishostudio_app/core/config.py:131-135` | Fallback legado em `_find_assets_dir()` retorna `output/phase3_3_paper_variants`, fazendo `get_paper_path()` montar caminho inválido `.../phase3_3_paper_variants/paper/D_recycled_fibers.png`. |
| **MED-07** | `pishostudio_app/gui/diagnostics_tab.py:577-578` | `_run_test_suite()` executa `sys.executable -m pytest`, incompatível com executável frozen. |
