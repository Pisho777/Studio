# Pisho Studio — Relatório Final de Entrega

## 1. Resumo Executivo

A reconstrução completa do **Pisho Studio** foi concluída e validada ponta a ponta em ambiente Windows 11 (`Python 3.14.8`, `.venv` dedicado). O aplicativo agora opera em fluxo contínuo **lado a lado** (Editor textual estilo Word/WordPad à esquerda + Preview manuscrito em tempo real à direita), utilizando um modelo de documento único (`Document`), parser AST matemático recursivo, métricas compartilhadas entre planejamento e composição raster (`LayoutMetricsCalculator` + `DocumentPlanner` + `RasterComposer`), naturalização de papel v2 com proteção das 23 pautas (`PaperNaturalizationEngine`), exportação PNG (300 DPI) e PDF multipágina A4 (`exporters.py`), e empacotamento autônomo via PyInstaller (`dist/PishoStudio/PishoStudio.exe`).

---

## 2. Arquitetura Entregue

- **Domínio puro (zero dependência de Qt):**
  - `pishostudio_app/domain/document.py` (`Document`, `ParagraphBlock`, `BlockType`, `TextRun`, `SymbolNode`, `FractionNode`, `PowerNode`, `RootNode`, `LogicalPosition`, `inlines_plain_text` com preservação de parênteses agrupadores)
  - `pishostudio_app/domain/math_parser.py` (lexer/parser recursive-descent + `parse_mixed_line_to_inlines`)
  - `pishostudio_app/domain/operations.py` (operações puras reversíveis)
  - `pishostudio_app/domain/planner.py` (`DocumentPlanner`, paginação nas 21 pautas úteis com espaçamento vertical dinâmico para frações/potências/raízes e hit-testing)
- **Motores puros (zero dependência de Qt):**
  - `engines/paths.py` (resolução centralizada para dev, PyInstaller `_internal/`, variável `PISHO_GLYPH_LIBRARY_PATH` e Registro do Windows)
  - `engines/glyph_store.py` (carregamento real da biblioteca Unicode e métricas de bbox/bearings)
  - `engines/layout_metrics.py` + `engines/fraction_renderer.py` + `engines/raster_composer.py` (mecanismo único de composição entre preview e exportação final, corrigido também para proporcionalidade em escalas reduzidas de preview)
  - `engines/ink_compositor_fixed.py` (tinta `#173F73` preservando antialiasing e alfa)
  - `engines/paper_naturalization/` (`PaperNaturalizationEngine` v2 com perfis `A_original` a `D_intense`, ruído orgânico de baixa/média frequência, fibras anisotrópicas e proteção de pautas)
  - `engines/postprocess.py` (OpenCV `cv2.fisheye` e redimensionamento preservando o original)
  - `engines/page_pipeline.py` + `engines/exporters.py` (`PageRenderPipeline`, `export_pages_png`, `export_document_pdf` via `fpdf2`)
- **Serviços e Interface PySide6:**
  - `pishostudio_app/services/` (`DocumentService`, `SettingsService`, `LibraryWatcher`, `PreviewRenderService` assíncrono em `QThreadPool` com cache e descarte de solicitações obsoletas)
  - `pishostudio_app/ui/` (`MainWindow`, `EditorPanel`, `PreviewPanel`, `MathInsertDialog`, `LibraryDialog`, `SettingsDialog`, temas `LIGHT_QSS` e `DARK_QSS`)
  - `pishostudio_app/main.py` (ponto de entrada GUI + `--smoke-test` com saída JSON em `%APPDATA%\PishoStudio\logs\smoke_test_result.json`)

---

## 3. Verificação e Testes Executados

### 3.1 Suíte Completa `pytest` (após todas as alterações)
Comando executado:
```powershell
$env:QT_QPA_PLATFORM="offscreen"; .\.venv\Scripts\python.exe -m pytest -v
```
Resultado: **`34 passed in 109.41s (0:01:49)`** (0 falhas, 0 testes ignorados).

Cobertura validada:
- `test_stage1_foundation.py` (3 testes): isolamento sem Qt (subprocesso limpo), preservação de caminhos oficiais e roundtrip JSON do `Document`.
- `test_stage2a_glyph_store.py` (5 testes): isolamento sem Qt, cobertura real (159 caracteres únicos, 163 PNGs válidos), variantes, métricas de espaço e tolerância a arquivos inválidos (`.png~`).
- `test_stage2b_domain_planner.py` (7 testes): isolamento sem Qt, inserção/exclusão/substituição/colagem com undo/redo exato, AST matemática, paginação e hit-testing.
- `test_stage3_1_vertical_spacing.py` (7 testes): manutenção da pauta consecutiva em texto comum, prevenção de colisão em frações simples/consecutivas/aninhadas, potências e raízes.
- `test_stage3_composition.py` (7 testes): isolamento sem Qt, matemática recursiva, determinismo de variantes, paridade Planner/Composer, tinta `#173F73` e OpenCV fisheye.
- `test_stage4_paper_export.py` (3 testes): isolamento sem Qt, `PaperNaturalizationEngine` v2 e exportação real PNG/PDF multipágina.
- `test_stage5_app_integration.py` (2 testes): fluxo GUI ponta a ponta (`MainWindow`, edição, preview assíncrono, undo/redo, clique reverso, salvar/reabrir `.pisho` preservando `(a+b)/(c+d)`, autosave/recovery, exportação PNG/PDF) e `run_smoke_test()`.

### 3.2 Inspeção Visual e Exportações Reais
- `output/final_validation/ui_light_side_by_side.png` e `output/final_validation/ui_dark_side_by_side.png`: tema claro e escuro com contraste nítido em menus, toolbar, editor com realce matemático e status bar; preview manuscrito alinhado ao texto exportado sem sobreposição entre linhas de texto e frações/potências/raízes.
- `output/final_validation/exported_png/Novo_Documento_p001.png` (7.707.237 bytes): página A4 2480×3507 com glifos reais, frações verticais `(a+b)/(c+d)` e `1/2 + 3/4 = 5/4`, potências e raiz `√49` sem colisões.
- `output/final_validation/exported_doc.pdf` (1.857.723 bytes, cabeçalho `%PDF-` verificado).

### 3.3 Empacotamento PyInstaller e Execução Isolada
- Build realizado com `.\.venv\Scripts\pyinstaller.exe PishoStudio.spec --clean --noconfirm` (`PyInstaller 6.22.3`).
- Executável `dist\PishoStudio\PishoStudio.exe` testado a partir de diretório temporário externo (`C:\Users\higor\AppData\Local\Temp\pisho_isolated_test`):
  - `--smoke-test`: código de saída `0`; `smoke_test_result.json` confirmou `"ok": true`, `"frozen": true`, `"unique_chars": 159`, `"total_valid_pngs": 163`, `"pages": 1`, `"real_glyphs": 49`, `"png_ok": true`, `"pdf_ok": true`, com os 6 recursos resolvidos em `dist\PishoStudio\_internal\`.
  - Abertura em modo GUI (sem `--smoke-test`): processo manteve-se ativo após 4 segundos (`GUI_ALIVE_AFTER_4S=True`).

---

## 4. Integridade dos Ativos Oficiais (SHA-256)

- `D:\Github\Fonts\Usable\Pisho_Merged.ttf`: `012123d193c6983b73a271b5eec4fdc14b15490c7161a111857f719467410651` (intacto)
- `output\phase3_3_paper_variants\D_recycled_fibers.png`: `17a09ac7527b8108176fcdae913d671d2ba8090c61cfb8d6b8600f94729ebe83` (intacto)
- `output\phase3_5_2_baseline_calibration\baseline_positions.json`: `c30ce912c3e6dba2fd31e3fbbdf5098601af45f941f1676f6f4600d4342733e0` (intacto)
- `glyph_library\input\Organizados\*.png`: 163 arquivos PNG válidos preservados sem alterações.

---

## 5. Instalador Windows (`PishoStudio_Setup.exe`)

- **Ferramenta instalada:** Inno Setup `6.7.3` (`JRSoftware.InnoSetup`) instalado via `winget` em escopo de usuário (`C:\Users\higor\AppData\Local\Programs\Inno Setup 6\ISCC.exe`), sem necessidade de elevação UAC.
- **Correções aplicadas ao script `installer/pishostudio.iss`:**
  - `OutputDir=..\dist\installer` para gerar o instalador em `dist\installer\PishoStudio_Setup.exe`.
  - Atualização das diretivas de arquitetura do Inno Setup 6.7 (`ArchitecturesInstallIn64BitMode=x64compatible` e `ArchitecturesAllowed=x64compatible`).
  - Inclusão de `PrivilegesRequiredOverridesAllowed=dialog commandline` e `{autodesktop}` permitindo instalação administrativa padrão ou em escopo de usuário (`/CURRENTUSER`).
  - Assinatura correta `CurStepChanged(CurStep: TSetupStep)`.
  - Página opcional `GlyphLibraryPage` posicionada após `wpSelectDir`, assumindo por padrão `{app}\_internal\glyph_library\input\Organizados` (sem gravar valor no Registro e removendo eventual `GlyphLibraryPath` obsoleto), preservando independência total em relação ao diretório de desenvolvimento.
- **Artefato gerado e compilado (`ISCC_EXIT=0`):**
  - `dist\installer\PishoStudio_Setup.exe` (`88.101.985` bytes; SHA-256: `6a221cd55a59dea2eea49b1a7f2868ae0ee09555d333692353dee43cfeca8beb`).
- **Teste ponta a ponta em diretório isolado (`%TEMP%\pisho_installer_e2e`):**
  - Instalação silenciosa (`/CURRENTUSER /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR=...`): código `0`, presença confirmada de `PishoStudio.exe`, `unins000.exe` e dos `163` PNGs em `_internal\glyph_library\input\Organizados\`.
  - Execução isolada (`PishoStudio.exe --smoke-test` com diretório de trabalho em `...\workdir`): código `0`, `"ok": true`, `"frozen": true`, `"unique_chars": 159`, `"total_valid_pngs": 163`, `"pages": 1`, `"real_glyphs": 49`, `"png_ok": true`, `"pdf_ok": true`, com todos os 6 recursos resolvidos sob `<installDir>\_internal\`.
  - Abertura em modo GUI: processo permaneceu ativo sem falha após 4s (`GUI_ALIVE_AFTER_4S=True`).
  - Desinstalação silenciosa (`unins000.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART`): código `0`, diretório de instalação e executável removidos por completo.
