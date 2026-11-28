# Pisho Studio — Relatório de Modelos de Papel e Quebra Silábica

## 1. Arquitetura dos Modelos de Papel

O sistema de modelos de folha foi centralizado em `engines/paper_models.py` através da dataclass imutável `PaperModelSpec` e das funções `get_paper_model(model_id)` e `list_paper_models()`.

Cada modelo define em um único ponto:
- Identificador único (`id`), nome (`name`) e descrição;
- Dimensões físicas em mm (`width_mm`, `height_mm`), DPI (`300`) e dimensões raster (`width_px`, `height_px`);
- Cor de fundo (`background_hex`, `background_rgb`);
- Quantidade de pautas (`num_pautas`), coordenadas reais (`all_baselines`, `usable_baselines`), cores e espessuras (`pauta_color_common/boundary`, `pauta_thickness_common/boundary`) e extensão horizontal (`pauta_x_start..pauta_x_end`);
- Margem vertical opcional (`has_vertical_margin_line`, `vertical_margin_x_px`, `vertical_margin_color`, `vertical_margin_thickness`);
- Margens e área de escrita (`writing_area_left/right/top/bottom`), espaçamento padrão de pauta (`default_pauta_distance_px`) e fator de escala proporcional (`writing_scale_multiplier`);
- Parâmetros de naturalização (`uses_external_asset`, `naturalization_scale`, `allow_fibers`, `allow_particles`).

Consumidores integrados sem duplicação de lógica:
- `DocumentPlanner` (`pishostudio_app/domain/planner.py`)
- `RasterComposer` (`engines/raster_composer.py`)
- `PaperNaturalizationEngine` (`engines/paper_naturalization/paper_engine.py`)
- `PageRenderPipeline` (`engines/page_pipeline.py`)
- Exportadores PNG/PDF (`engines/exporters.py`)
- Interface (`MainWindow`, `SettingsDialog`, `PreviewPanel`) e persistência `.pisho` (`RenderSettings.paper_model`).

---

## 2. Especificações Finais dos Dois Modelos

### 2.1. Agenda (`id="agenda"`)
- **Dimensões:** A4 (`210 × 297 mm` @ `300 DPI` = `2480 × 3507 px`).
- **Pautas:** exatamente `23` linhas horizontais seguindo integralmente `baseline_positions.json` (`210, 351, ..., 3297`), sendo linha 1 e linha 23 com espessura `2 px` e cor `(45, 44, 37)` e linhas 2..22 com espessura `1 px` e cor `(57, 56, 49)`.
- **Área útil e limites absolutos:** `21` pautas úteis (`usable_baselines = centers[1:-1]`), margem esquerda `295 px`, margem direita `177 px` (`writing_area_left=295`, `writing_area_right=2303`), limites verticais rígidos em `y=210` (linha 1) e `y=3297` (linha 23) verificados com `ascent_px` e `descent_px` reais sem truncamento.
- **Aparência:** branco levemente quente (`#FAF7F0`), limpo e homogêneo, sem manchas escuras ou aspecto envelhecido.

### 2.2. Caderno Universitário (`id="caderno_universitario"`)
- **Dimensões:** `200 × 275 mm` @ `300 DPI` (`2362 × 3248 px`), referência FNDE.
- **Pautas:** `30` linhas horizontais com espaçamento uniforme de `8 mm` (`~94,49 px`), espessura `2 px`, cor azul-claro `#A9C9DF` (`(169, 201, 223)`).
- **Margens:** esquerda `20 mm` (`236 px`) com linha vertical contínua `#E5A5A5` (`(229, 165, 165)`), direita `10 mm` (`118 px`), superior e inferior `15 mm` (`177 px`).
- **Fundo e textura:** offset branco limpo `#FCFCFA` (`(252, 252, 250)`), praticamente liso (`naturalization_scale=0.18`, `allow_fibers=False`, `allow_particles=False`).

---

## 3. Ativos Criados e Substituídos

- **Substituído (validado):** `output/phase3_3_paper_variants/D_recycled_fibers.png` reconstruído do zero em `2480 × 3507` RGB @ 300 DPI via `engines/paper_naturalization/paper_generator.py` (SHA-256: `196c5e4ea5a7685744cf48d1e978246b5c5f2e3fdfb3ea346e0090d411da9a12`). A cópia de segurança temporária `_backup_D_recycled_fibers_old.png` foi removida após validação final.
- **Ativos oficiais preservados sem alteração:**
  - `D:\Github\Fonts\Usable\Pisho_Merged.ttf`
  - `output/phase3_5_2_baseline_calibration/baseline_positions.json`
  - `glyph_library/input/Organizados/` (163 glifos PNG válidos)

---

## 4. Estratégia de Naturalização

- `PaperNaturalizationEngine` (`engines/paper_naturalization/paper_engine.py`) mantém cache por `(model_id, render_scale)` e protege integralmente pautas horizontais e linha de margem vertical via `pauta_mask`.
- `engines/paper_naturalization/config.py` foi recalibrado para papel limpo (remoção de manchas e partículas excessivas), com seed reproduzível por página (`base_seed + page_number * 10000`).
- Para o Caderno Universitário, a naturalização é atenuada (`naturalization_scale=0.18`) e desativa fibras e partículas, preservando a aparência de folha escolar branca nova.

---

## 5. Implementação da Hifenização

- Implementada em `pishostudio_app/domain/hyphenator.py` (`BrazilianHyphenator`) e integrada no `DocumentPlanner._wrap_units_with_hyphenation`.
- O fluxo executa durante o planejamento textual (antes da composição raster):
  1. Separa pontuação inicial/final preservando acentos, capitalização e caracteres originais.
  2. Mede a largura física real dos glifos (incluindo o hífen `-`, `U+002D`, presente na biblioteca oficial).
  3. Seleciona a maior divisão silábica cujo prefixo com `-` caiba no espaço restante até `model.writing_area_right`.
  4. Move a palavra inteira para a próxima linha quando não há divisão válida que caiba.
  5. Preserva nós matemáticos (`FractionNode`, `PowerNode`, `RootNode`, `SymbolNode`) como unidades atômicas sem hifenização.

---

## 6. Biblioteca Utilizada e Limitações Encontradas

- **Biblioteca:** `pyphen==0.18.1` com dicionário `pt_BR` embutido (100% offline, incluído no `PishoStudio.spec` via `collect_data_files("pyphen")`).
- **Limitações tratadas no código:**
  - Tokens mistos com símbolos internos (ex.: `email@test`) geravam corte após `@` no Pyphen; `BrazilianHyphenator.is_hyphenatable` restringe a hifenização exclusivamente a palavras alfabéticas portuguesas (`len >= 4`) e exclui siglas curtas em maiúsculas (`<= 5` chars) e números.
  - Divisões de 1 caractere nas extremidades são filtradas (`len(left) >= 2` e `len(right) >= 2`) para manter legibilidade manuscrita natural.

---

## 7. Testes Realizados e Resultados

Suíte completa executada após as últimas alterações (`$env:QT_QPA_PLATFORM="offscreen"; .\.venv\Scripts\python.exe -m pytest -v`):
- `test_stage1_foundation.py` (3 testes) — **PASSED**
- `test_stage2a_glyph_store.py` (5 testes) — **PASSED**
- `test_stage2b_domain_planner.py` (7 testes) — **PASSED**
- `test_stage3_1_vertical_spacing.py` (7 testes) — **PASSED**
- `test_stage3_composition.py` (7 testes) — **PASSED**
- `test_stage4_paper_export.py` (3 testes) — **PASSED**
- `test_stage5_app_integration.py` (2 testes) — **PASSED**
- `test_stage6_paper_models_and_hyphenation.py` (5 testes) — **PASSED**

Total: **39/39 testes aprovados** (0 falhas, 0 ignorados).

---

## 8. Problemas Identificados e Corrigidos

1. **Proporcionalidade em pautas de 8 mm:** no Caderno Universitário (`94 px` entre pautas vs `140 px` na Agenda), os limites fixos de ascendente/descendente fariam linhas comuns saltarem pautas. Resolvido com `writing_scale_multiplier` (`~0.6749`) e limites dinâmicos proporcionais a `model.default_pauta_distance_px`.
2. **Sinal deletado ao fechar `MainWindow`:** tratado `RuntimeError` residual em `_PreviewPageTask.run` ao emitir sinais após fechamento rápido da janela.
3. **Teste de expressão mista com bloco vazio:** `create_document_from_text("")` criava bloco `BLANK_LINE`; ajustado no teste para inicializar `PARAGRAPH` antes de injetar `parse_mixed_line_to_inlines`.

---

## 9. Validação Visual Gerada

- `output/paper_models_validation/agenda/validacao_agenda_p001.png` e `agenda.pdf`
- `output/paper_models_validation/caderno_universitario/validacao_caderno_universitario_p001.png` e `caderno_universitario.pdf`
- `output/paper_models_validation/hyphenation/validacao_hifenizacao_p001.png`
- `output/paper_models_validation/ui_caderno_side_by_side.png`

---

## 10. Arquivos Modificados e Criados

- **Criados:**
  - `engines/paper_models.py`
  - `engines/paper_naturalization/paper_generator.py`
  - `pishostudio_app/domain/hyphenator.py`
  - `pishostudio_app/tests/test_stage6_paper_models_and_hyphenation.py`
  - `reports/paper_templates_and_hyphenation_report.md`
- **Atualizados:**
  - `engines/paper_naturalization/config.py`
  - `engines/paper_naturalization/paper_engine.py`
  - `engines/raster_composer.py`
  - `engines/page_pipeline.py`
  - `engines/exporters.py`
  - `pishostudio_app/domain/document.py`
  - `pishostudio_app/domain/planner.py`
  - `pishostudio_app/domain/__init__.py`
  - `pishostudio_app/services/preview_render_service.py`
  - `pishostudio_app/ui/preview_panel.py`
  - `pishostudio_app/ui/main_window.py`
  - `pishostudio_app/ui/settings_dialog.py`
  - `pishostudio_app/tests/test_stage4_paper_export.py`
  - `requirements.txt`
  - `PishoStudio.spec`
  - `output/phase3_3_paper_variants/D_recycled_fibers.png`
