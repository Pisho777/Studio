# PISHO STUDIO — INVENTÁRIO DE FUNÇÕES E MOTORES

**Data:** 2026-11-27  
**Escopo:** Mapeamento real das classes, funções públicas e motores existentes em `pishostudio_app/` e `engines/`.

---

## 1. Aplicativo Desktop (`pishostudio_app/`)

### `pishostudio_app/main.py`
- `PishoStudioApp`: `initialize()`, `_setup_fonts()`, `_show_splash()`, `_init_glyph_library()`, `_on_glyph_scan_finished()`, `_on_glyph_error()`, `_create_main_window()`, `_show_missing_resources_warning()`, `run()`.
- `main()`.

### `pishostudio_app/core/config.py`
- Funções de caminho: `get_bundle_root()`, `get_app_dir()`, `get_user_data_dir()`, `get_project_root()`, `get_paper_path()`, `get_baseline_path()`, `get_font_ttf_path()`, `get_glyph_library_dir()`, `get_glyph_organized_dir()`, `get_glyph_manifest_path()`, `get_glyph_index_path()`, `get_glyph_imported_dir()`, `get_glyph_rejected_dir()`, `get_output_dir()`, `get_config_dir()`, `get_logs_dir()`, `get_temp_dir()`.
- Utilitários: `ensure_dirs()`, `get_output_path()`, `get_config_path()`, `get_log_path()`, `get_glyph_library_path()`, `validate_critical_paths()`, `__getattr__()`.
- Constantes: `PAGE_W_PX=2480`, `PAGE_H_PX=3507`, `DPI=300`, `MARGIN_LEFT_PX=295`, `MARGIN_RIGHT_PX=177`, `SPEC_BASELINE_Y=119`, `SPEC_WIDTH=100`, `SPEC_HEIGHT=180`, `INK_COLOR=(23, 63, 115)`, `OPACITY_LEVELS`, `DEFAULT_SEED`, `WRITING_CONFIG`, `FRACTION_CONFIG`, `PAPER_PROFILES`.

### `pishostudio_app/core/document.py`
- Enums/Dataclasses: `DocumentElementType`, `MathElementType`, `MathElement`, `DocumentLine`, `DocumentPage`, `WritingSettings`, `MathSettings`, `RenderSettings`, `Document`.
- Fábricas: `create_empty_document()`, `create_document_from_text()`.

### `pishostudio_app/core/settings.py`
- Classes: `SettingsKey`, `PathSettings`, `WritingSettings` (duplicada), `MathSettings` (duplicada), `RenderSettings` (duplicada), `UISettings`, `SettingsManager`.
- Funções: `get_settings()`, `init_settings()`.

### `pishostudio_app/core/glyph_library.py`
- Classes: `GlyphCategory`, `GlyphVariant` (**falta `load_glyph_image()`**), `GlyphEntry`, `LibraryChangeType`, `LibraryChange`, `GlyphLibraryManager(QObject)`.
- API `GlyphLibraryManager`: `get_glyph()`, `get_variant()`, `is_available()`, `get_all_chars()`, `get_chars_by_category()`, `get_missing_chars()`, `get_coverage_stats()`, `manual_rescan()`, `get_manifest_data()`, `get_file_path()`.
- Standalone: `scan_glyph_library_standalone()`.

### `pishostudio_app/core/planner.py`
- Dataclasses: `LayoutElementType`, `LayoutElement`, `PlannedLine`, `PlannedPage`, `DocumentPlan`.
- `DocumentPlanner`: `get_char_metrics()`, `estimate_text_width()`, `parse_math_elements()`, `plan_document()`, `get_page_preview_data()`.
- Fábrica: `create_planner()`.

### `pishostudio_app/core/math_layout.py`
- Dataclasses: `MathLayoutElementType`, `MathLayoutMetrics`, `MathLayoutElement`, `MathExpression`, `MathLayoutResult`.
- `MathExpressionParser`: `parse_line()`.
- `MathMetricsCalculator`: `calculate_metrics()`.
- `MathematicalLayoutEngine`: `layout_line()`, `layout_text()`.
- Fábrica: `create_math_layout_engine()`.

### `pishostudio_app/core/rendering.py`
- Enums/Dataclasses: `RenderStage`, `RenderStatus`, `PageRenderConfig`, `PageRenderResult`, `DocumentRenderResult`.
- `RenderWorker(QRunnable)`: `cancel()`, `run()`, `_load_base_paper()`, `_compose_glyphs()`, `_compose_math_element()` (stub), `_compose_page()`, `_apply_ink()` (no-op), `_naturalize_paper()` (descarta escrita), `_apply_camera_perspective()` (sem fisheye), `_save_outputs()`.
- `RenderingController(QObject)`: `render_document()`, `cancel()`, `get_results()`, `is_rendering()`.
- Fábrica: `create_rendering_controller()`.

### `pishostudio_app/gui/`
- `EditorTab` (`editor_tab.py`): `set_document()`, `get_document()`, `get_plan()`, `trigger_plan_update()`, `get_plain_text()`, `set_plain_text()`.
- `RenderTab` (`render_tab.py`): `set_document()`, `update_plan()`.
- `LibraryTab` (`library_tab.py`): `set_glyph_library()`.
- `DiagnosticsTab` (`diagnostics_tab.py`): `set_glyph_library()`.
- `PagePreviewWidget` (`widgets/page_preview.py`): `set_plan()`, `zoom_in()`, `zoom_out()`, `reset_zoom()`.
- `ResultViewer` (`widgets/result_viewer.py`): `set_results()`, `get_results()`, `get_document_result()`, `has_results()`, `get_current_page()`.

---

## 2. Motores Existentes (`engines/`)

| Motor / Arquivo | Classe / Função Principal | Estado / Utilidade para o Produto |
|---|---|---|
| `engines/raster_glyph_compositor/__init__.py` | `RasterGlyphCompositor`, `GlyphMetric`, `PlacedGlyph` | Estrutura inicial; lê `manifest.json` com paths hardcoded |
| `engines/raster_glyph_compositor/fraction_renderer.py` | `FractionRenderer`, `compose_fraction()` | **Aprovado** — regra das duas pautas (`T = P - D/2`, U+2500); paths hardcoded precisam injeção |
| `engines/ink_compositor_fixed.py` | `FixedInkCompositor.compose_mask()` | **Aprovado (v2)** — aplica pigmento RGB aditivo (`#173F73`) sobre máscara alfa |
| `engines/ink_compositor/ink_compositor.py` | `InkCompositor.render_texto()` | Legado (baseado em TTF); não aplicável diretamente sobre camada raster |
| `engines/paper_naturalization/paper_engine.py` | `PaperNaturalizationEngine.naturalize()` | **Aprovado**, mas opera apenas sobre `_original_paper`; precisa aceitar imagem RGBA já composta |
| `engines/camera_simulator.py` | `PerspectiveSimulator.simulate_photo()` | Homografia 3D — **não aprovado para uso normal** segundo requisitos |
| `engines/lighting_engine.py` | Simulação de flash/iluminação | Experimental |
| `engines/ttf_renderer/ttf_renderer.py` | `TTFGlyphRenderer` | Fallback TTF para caracteres ausentes |
| `engines/glyph_compositor/glyph_compositor.py` | `GlyphLibrary` | Legado anterior à organização `U+XXXX.png` |
| `engines/procedural_paper/` | Geração procedural de papel | Legado (substituído pelo PNG oficial `D_recycled_fibers.png`) |
| `engines/photo_compositor/` | Composição fotográfica | Experimental / legado |
| `engines/sheet_ingestion/` | Segmentação de folhas digitalizadas | Ferramenta de ingestão, não runtime do editor |
| `engines/template_generator/` | Geração de folhas-modelo de captura | Ferramenta auxiliar |
| `engines/glyph_database/` | Estrutura auxiliar de banco de glifos | Auxiliar / legado |

---

## 3. Scripts de Referência na Raiz e `tests/`

- `compose_exercicios_completos.py`: Script de referência que compõe texto + frações + potências com `bbox` real e jitter (versão C).
- `naturalize_phase3_8.py`: Referência da naturalização da escrita (versões A/B/C).
- `test_phase3_10_opencv.py`: Referência funcional de `cv2.fisheye.initUndistortRectifyMap` + `cv2.remap`.
- `glyph_library/importer.py`, `validator.py`, `specimen_generator.py`: Utilitários da biblioteca de glifos.
