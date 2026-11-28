# PISHO STUDIO — ETAPA 1: ORGANIZAÇÃO E LIMPEZA

**Data:** 2026-11-27  
**Diretório:** `D:\Github\Fonts\PishoStudio`  
**Status:** ✅ Concluída (nenhuma exclusão irreversível foi realizada; todos os itens legados foram movidos para `archive/`)

---

## 1. Diagnóstico e Classificação dos Arquivos

Com base na inspeção integral do repositório e nos relatórios da auditoria ([independent_project_audit.md](file:///d:/Github/Fonts/PishoStudio/reports/independent_project_audit.md), [project_dependency_map.md](file:///d:/Github/Fonts/PishoStudio/reports/project_dependency_map.md), [project_function_inventory.md](file:///d:/Github/Fonts/PishoStudio/reports/project_function_inventory.md) e [project_critical_issues.md](file:///d:/Github/Fonts/PishoStudio/reports/project_critical_issues.md)), os ativos do projeto foram classificados em sete categorias:

| Categoria | Itens | Situação |
|---|---|---|
| **1. Essenciais e funcionais** | `pishostudio_app/core/document.py`, `core/planner.py`, `core/math_layout.py`, `core/glyph_library.py` (exceto `load_glyph_image`), `engines/raster_glyph_compositor/fraction_renderer.py`, `engines/ink_compositor_fixed.py`, `engines/ink_compositor/{ink_config,ink_mask,ink_texture,ink_variation}.py` | Preservados no caminho ativo |
| **2. Essenciais, mas precisam de refatoração** | `pishostudio_app/main.py`, `core/config.py`, `core/settings.py`, `core/rendering.py`, `gui/*`, `engines/paper_naturalization/`, `engines/ttf_renderer/`, `PishoStudio.spec`, `installer/pishostudio.iss`, `pytest.ini`, `pytest_early_plugin.py` | Preservados para refatoração na Etapa 2+ |
| **3. Experimentais** | `engines/camera_simulator.py` (homografia 3D — mantido temporariamente em `engines/` porque `rendering.py` ainda o importa), `engines/lighting_engine.py`, `engines/photo_compositor/` | `lighting_engine.py` e `photo_compositor/` arquivados; `camera_simulator.py` aguardará remoção do import na Etapa 2 |
| **4. Obsoletos ou duplicados** | `engines/glyph_compositor/`, `engines/glyph_database/`, `engines/procedural_paper/`, `engines/sheet_ingestion/`, `engines/template_generator/`, `pytest_pisho_plugin.py`, scripts avulsos da raiz (`compose_*.py`, `gerar_*.py`, `naturalize_phase3_8.py`, `organize_glyphs.py`, `diagnostic_fraction_geometry.py`, `inventory_phase3_7.py`, `alfabeto_AZ.pdf`), docs de planejamento antigos (`FASE2_RELATORIO.md`, `RELATORIO_PROGRESSO.md`, `findings.md`, `progress.md`, `task_plan.md`) | Movidos para `archive/` |
| **5. Testes antigos ou inválidos** | Todos os 24 scripts em `tests/` na raiz (`test_phase*.py`, `test_rollback_*.py`, `test_d_comparison.py`, `run_codex_ink_texture_integration.py`) e `test_phase3_*.py` na raiz | Movidos para `archive/legacy_tests/` e `archive/legacy_scripts/` |
| **6. Recursos oficiais** | `glyph_library/input/Organizados/` (163 PNGs), `glyph_library/manifest.json`, `glyph_library/index.json`, `output/phase3_3_paper_variants/D_recycled_fibers.png`, `output/phase3_5_2_baseline_calibration/baseline_positions.json`, `assets/icon.ico`, `paper/`, `source_samples/`, `D:\Github\Fonts\Usable\Pisho_Merged.ttf` | 100% preservados |
| **7. Saídas e artefatos temporários** | `output/` (36 subpastas de referência visual), `dist/`, `build/`, `backups/phase4_before_rollback/` | `output/` preservado; `backups/` consolidado em `archive/backups/` |

---

## 2. Nova Estrutura de Diretórios (Pós-Limpeza)

```text
D:\Github\Fonts\PishoStudio\
├── pishostudio_app/           # Aplicativo desktop PySide6 (a ser refatorado)
│   ├── main.py
│   ├── core/                  # config, document, settings, glyph_library, planner, math_layout, rendering
│   ├── gui/                   # editor_tab, render_tab, library_tab, diagnostics_tab, widgets/
│   └── tests/                 # Suíte pytest (8 arquivos, 151 testes)
├── engines/                   # Apenas motores ativos/em refatoração
│   ├── ink_compositor/        # Base de configuração, máscara e textura de pigmento
│   ├── ink_compositor_fixed.py# Compositor v2 aprovado (#173F73)
│   ├── paper_naturalization/  # Motor de naturalização de papel (a evoluir na Etapa 5)
│   ├── raster_glyph_compositor/ # FractionRenderer (2 pautas) + estrutura raster
│   ├── ttf_renderer/          # Fallback TTF
│   └── camera_simulator.py    # Temporário até remoção do import em rendering.py
├── glyph_library/             # Biblioteca Unicode externa e editável (163 PNGs em Organizados/)
├── output/                    # Saídas experimentais e referências visuais (inclui D_recycled_fibers.png e baseline_positions.json)
├── assets/                    # icon.ico
├── source_samples/            # Folhas de captura e amostras originais
├── paper/                     # Amostra original Paper 1.jpeg
├── installer/                 # pishostudio.iss
├── reports/                   # Relatórios técnicos e auditoria
├── dist/ & build/             # Artefatos do build anterior
├── archive/                   # Arquivo morto reversível (fora do caminho de execução)
│   ├── backups/               # phase4_before_rollback/
│   ├── legacy_docs/           # FASE2_RELATORIO.md, RELATORIO_PROGRESSO.md, findings.md, progress.md, task_plan.md
│   ├── legacy_engines/        # lighting_engine.py, glyph_compositor, glyph_database, photo_compositor, procedural_paper, sheet_ingestion, template_generator
│   ├── legacy_pytest/         # pytest_pisho_plugin.py
│   ├── legacy_scripts/        # 15 scripts avulsos da raiz + alfabeto_AZ.pdf
│   └── legacy_tests/          # 24 scripts legados de testes de fase/rollback
├── PishoStudio.spec
├── pytest.ini
├── pytest_early_plugin.py     # Mantido temporariamente por referência em pytest.ini
├── LICENSE.txt
└── README.md
```

---

## 3. Lista de Arquivos Arquivados e Justificativas

Nenhum arquivo foi apagado permanentemente (apenas os diretórios `tests/` e `backups/` vazios após a movimentação foram removidos).

| Destino em `archive/` | Quantidade / Itens | Justificativa |
|---|---|---|
| `archive/legacy_scripts/` | 16 arquivos (`compose_exercicios_completos.py`, `compose_phase3_7.py`, `compose_phase3_7.cpython-314.pyc`, `diagnostic_fraction_geometry.py`, `generate_exercicios_naturalizado.py`, `gerar_alfabeto.py`, `gerar_modelo_final.py`, `inventory_phase3_7.py`, `naturalize_phase3_8.py`, `organize_glyphs.py`, `test_phase3_9_paper_naturalization.py`, `test_phase3_10_opencv.py`, `test_phase3_12_fractions.py`, `test_phase3_12_2_fractions.py`, `test_phase3_12_3_fractions.py`, `alfabeto_AZ.pdf`) | Scripts avulsos de experimentação das Fases 2–3 que poluíam a raiz; preservados como referência histórica. |
| `archive/legacy_docs/` | 5 arquivos (`FASE2_RELATORIO.md`, `RELATORIO_PROGRESSO.md`, `findings.md`, `progress.md`, `task_plan.md`) | Documentos temporários de progresso de sessões anteriores. |
| `archive/legacy_pytest/` | `pytest_pisho_plugin.py` | Plugin antigo e não referenciado por `pytest.ini`. |
| `archive/legacy_tests/` | 24 arquivos (`test_phase*.py`, `test_rollback_*.py`, `test_d_comparison.py`, `run_codex_ink_texture_integration.py`) | Scripts manuais das Fases 2–4 sem integração com a suíte atual do app. |
| `archive/legacy_engines/` | `lighting_engine.py`, `glyph_compositor/`, `glyph_database/`, `photo_compositor/`, `procedural_paper/`, `sheet_ingestion/`, `template_generator/` | Verificado via busca em todo o código que **não são importados por `pishostudio_app/` nem pelos motores ativos**. |
| `archive/backups/` | `phase4_before_rollback/` | Backup histórico consolidado dentro de `archive/`. |

---

## 4. Mapa Atualizado de Dependências

```mermaid
flowchart TD
    APP["pishostudio_app/main.py"] --> CORE["pishostudio_app/core/"]
    APP --> GUI["pishostudio_app/gui/"]
    CORE --> RGC["engines/raster_glyph_compositor/ (FractionRenderer)"]
    CORE --> INK_OLD["engines/ink_compositor/ (legado - substituir por ink_compositor_fixed.py)"]
    CORE --> PAPER["engines/paper_naturalization/ (adaptar para imagem composta)"]
    CORE --> CAM["engines/camera_simulator.py (remover na Etapa 2)"]
    INK_FIX["engines/ink_compositor_fixed.py"] --> INK_BASE["engines/ink_compositor/ (config, mask, texture)"]
    CORE -.-> TTF["engines/ttf_renderer/ (fallback)"]
```

---

## 5. Funcionalidades Reaproveitáveis vs. Reconstruídas

### 5.1 Reaproveitáveis (com ajustes de integração/caminhos)
- **`GlyphLibraryManager`** (`core/glyph_library.py`): varredura de `Organizados/`, leitura de `manifest.json`, `QFileSystemWatcher` e suporte a variantes (adicionar `load_glyph_image()` e cache em memória).
- **`DocumentPlanner`** (`core/planner.py`) e **`MathematicalLayoutEngine`** (`core/math_layout.py`): distribuição nas 21 pautas úteis (`baseline_positions.json`) e parser de frações/potências/raízes.
- **`FractionRenderer`** (`engines/raster_glyph_compositor/fraction_renderer.py`): geometria validada das duas pautas (`T = P - D/2`, divisor `U+2500`, escala 100%).
- **`FixedInkCompositor`** (`engines/ink_compositor_fixed.py`): aplicação de pigmento RGB aditivo (`#173F73`).
- **`LibraryTab` e `ResultViewer`** (`gui/`): base visual aproveitável após conexão correta com o novo modelo/pipeline.
- **Lógica OpenCV Fisheye** (referenciada em `archive/legacy_scripts/test_phase3_10_opencv.py`): `cv2.fisheye.initUndistortRectifyMap` + `cv2.remap`.

### 5.2 Precisam ser Reconstruídas
- **Experiência principal de Editor tipo Word (`MainWindow` + editor visual + preview manuscrito em tempo real):** substituir a estrutura fragmentada de abas técnicas desconectadas por um fluxo unificado de documento com atualização em tempo real usando glifos reais.
- **Modelo de Documento único (`Document` + `Settings`):** eliminar duplicação entre `document.py` e `settings.py` e corrigir inicialização no startup.
- **Sistema tipográfico raster e pipeline de renderização (`core/rendering.py` + `PageComposer`):** separar métricas tipográficas da posição física, implementar composição real de glifos + frações + potências + raízes + tinta (`FixedInkCompositor`) + fisheye opcional (sem `PerspectiveSimulator`).
- **Motor de Naturalização do Papel (`engines/paper_naturalization/`):** evoluir para gerar textura orgânica realista por página (sem parecer ruído digital, protegendo pautas e escrita, aceitando a página já composta).
- **Exportação PDF (`export/pdf_exporter.py`):** implementar do zero (atualmente inexistente).
- **Suíte de testes e empacotamento limpo:** remover dependência do `pytest_early_plugin.py`, criar `.venv` reproduzível e adicionar testes de integração reais sem mocks no pipeline principal.

---

**Próxima etapa aguardando aprovação:** **Etapa 2 — Nova Arquitetura** (definição de módulos, interfaces, fluxo de dados e layout da experiência de editor antes de escrever o novo código).
