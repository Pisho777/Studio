# PISHO STUDIO — MAPA DE DEPENDÊNCIAS

**Data:** 2026-11-27  
**Escopo:** Dependências reais observadas entre `pishostudio_app/`, `engines/`, recursos externos e bibliotecas de terceiros.

---

## 1. Diagrama de Dependências Reais

```mermaid
flowchart TD
    MAIN["pishostudio_app/main.py"] --> CORE["pishostudio_app/core/__init__.py"]
    MAIN --> GUI["pishostudio_app/gui/"]

    CORE --> CFG["core/config.py"]
    CORE --> DOC["core/document.py"]
    CORE --> SET["core/settings.py"]
    CORE --> GLIB["core/glyph_library.py"]
    CORE --> PLAN["core/planner.py"]
    CORE --> MATH["core/math_layout.py"]
    CORE --> REND["core/rendering.py"]

    PLAN --> CFG
    PLAN --> DOC
    PLAN --> MATH

    MATH --> CFG
    MATH --> DOC
    MATH -.->|"Opcional (não injetado pela GUI)"| FRAC["engines/raster_glyph_compositor/fraction_renderer.py"]

    REND -->|"sys.path hardcoded D:/Github/Fonts/PishoStudio"| RGC["engines/raster_glyph_compositor/"]
    REND --> INK_OLD["engines/ink_compositor/ink_compositor.py (no-op)"]
    REND --> PAPER["engines/paper_naturalization/paper_engine.py"]
    REND --> CAM["engines/camera_simulator.py (PerspectiveSimulator)"]
    REND --> GLIB
    REND --> PLAN
    REND --> MATH

    GUI --> ED["gui/editor_tab.py"]
    GUI --> RT["gui/render_tab.py"]
    GUI --> LT["gui/library_tab.py"]
    GUI --> DT["gui/diagnostics_tab.py"]
    GUI --> PV["gui/widgets/page_preview.py"]
    GUI --> RV["gui/widgets/result_viewer.py"]

    ED --> DOC
    ED --> PLAN
    ED --> MATH
    ED --> REND

    RT --> DOC
    RT --> REND
    RT --> GLIB

    LT --> GLIB
    DT --> CFG
    DT --> GLIB
    DT --> REND
    DT --> MATH
```

---

## 2. Dependências Externas e Bibliotecas

| Biblioteca | Uso declarado | Onde é importada no código real |
|---|---|---|
| `PySide6` | GUI, Sinais, `QThreadPool`, `QSettings`, `QFileSystemWatcher` | `main.py`, `core/settings.py`, `core/glyph_library.py`, `core/rendering.py`, `gui/*` |
| `Pillow` (`PIL`) | Carregamento/composição de PNGs RGBA | `core/rendering.py`, `core/glyph_library.py` (standalone), `engines/*` |
| `numpy` | Arrays de imagem, máscaras e ruído | `core/rendering.py`, `core/glyph_library.py`, `engines/*` |
| `opencv-python` (`cv2`) | Fisheye e redimensionamento | `gui/diagnostics_tab.py`, `test_phase3_10_opencv.py` (**ausente em `core/rendering.py`**) |
| `fontTools` | Métricas TTF (fallback) | `engines/ttf_renderer/ttf_renderer.py` |
| `fpdf2` | Exportação PDF (previsto no `.spec`) | **Não importado** (módulo `export/pdf_exporter.py` inexistente) |
| `pytest` | Suíte de testes | `pishostudio_app/tests/*`, `gui/diagnostics_tab.py` |

---

## 3. Dependências de Recursos e Caminhos Críticos

| Recurso | Caminho oficial no desenvolvimento | Caminho no bundle PyInstaller (`_MEIPASS`) | Observação |
|---|---|---|---|
| Papel oficial | `output/phase3_3_paper_variants/D_recycled_fibers.png` | `_internal/assets/paper/D_recycled_fibers.png` | `config._find_assets_dir()` tem fallback legado que concatena `.../phase3_3_paper_variants/paper/D_recycled_fibers.png` |
| Coordenadas das pautas | `output/phase3_5_2_baseline_calibration/baseline_positions.json` | `_internal/assets/baselines/baseline_positions.json` | 23 coordenadas (21 úteis) |
| Fonte TTF fallback | `D:\Github\Fonts\Usable\Pisho_Merged.ttf` | `_internal/assets/fonts/Pisho_Merged.ttf` | Fora da pasta `PishoStudio/` |
| Biblioteca Unicode | `glyph_library/input/Organizados/*.png` | Externa (via `HKCU\Software\PishoStudio\GlyphLibraryPath` ou `%APPDATA%\PishoStudio\glyph_library`) | 163 PNGs atualmente no repo |
| Ícone | `assets/icon.ico` | Não copiado para `assets/icons/app.ico` | `installer/pishostudio.iss` aponta para `_internal/assets/icons/app.ico` |
