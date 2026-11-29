# PishoStudio PyInstaller Spec (PyInstaller 6.x onedir)
# Empacotamento completo da arquitetura reconstruida (domain / services / ui / engines)

block_cipher = None

import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files

PROJECT_ROOT = Path(os.getcwd())

# ─── Arquivos de dados oficiais e recursos essenciais ───
datas = [
    (str(PROJECT_ROOT / "output" / "phase3_3_paper_variants" / "D_recycled_fibers.png"), "assets/paper"),
    (str(PROJECT_ROOT / "output" / "phase3_5_2_baseline_calibration" / "baseline_positions.json"), "assets/baselines"),
    (str(PROJECT_ROOT / "assets" / "fonts" / "Pisho_Merged.ttf"), "assets/fonts"),
    (str(PROJECT_ROOT / "assets" / "table_strokes" / "*.png"), "assets/table_strokes"),
    (str(PROJECT_ROOT / "assets" / "icon.ico"), "assets/icons"),
    (str(PROJECT_ROOT / "glyph_library" / "input" / "Organizados" / "*.png"), "glyph_library/input/Organizados"),
    (str(PROJECT_ROOT / "glyph_library" / "manifest.json"), "glyph_library"),
    (str(PROJECT_ROOT / "glyph_library" / "index.json"), "glyph_library"),
] + collect_data_files("pyphen")

# ─── Importações ocultas reais do aplicativo ───
hiddenimports = [
    "cv2",
    "numpy",
    "PIL",
    "PIL.Image",
    "PIL.ImageDraw",
    "PIL.ImageFont",
    "PIL.ImageFilter",
    "PIL.ImageOps",
    "PIL.ImageChops",
    "fpdf",
    "fontTools",
    "pyphen",
    "PySide6",
    "PySide6.QtCore",
    "PySide6.QtGui",
    "PySide6.QtWidgets",
    "PySide6.QtPrintSupport",
    "engines.paths",
    "engines.glyph_store",
    "engines.layout_metrics",
    "engines.fraction_renderer",
    "engines.raster_composer",
    "engines.ink_compositor_fixed",
    "engines.ink_compositor",
    "engines.ink_compositor.ink_config",
    "engines.ink_compositor.ink_mask",
    "engines.ink_compositor.ink_texture",
    "engines.ink_compositor.ink_variation",
    "engines.paper_models",
    "engines.paper_naturalization",
    "engines.paper_naturalization.config",
    "engines.paper_naturalization.noise_generator",
    "engines.paper_naturalization.fiber_variation",
    "engines.paper_naturalization.particle_generator",
    "engines.paper_naturalization.surface_variation",
    "engines.paper_naturalization.tonal_variation",
    "engines.paper_naturalization.paper_generator",
    "engines.paper_naturalization.paper_engine",
    "engines.postprocess",
    "engines.page_pipeline",
    "engines.exporters",
    "pishostudio_app",
    "pishostudio_app.version",
    "pishostudio_app.cli",
    "pishostudio_app.main",
    "pishostudio_app.domain",
    "pishostudio_app.domain.document",
    "pishostudio_app.domain.hyphenator",
    "pishostudio_app.domain.math_converter",
    "pishostudio_app.domain.math_parser",
    "pishostudio_app.domain.operations",
    "pishostudio_app.domain.planner",
    "pishostudio_app.domain.text_codec",
    "pishostudio_app.services",
    "pishostudio_app.services.document_service",
    "pishostudio_app.services.settings_service",
    "pishostudio_app.services.library_watcher",
    "pishostudio_app.services.preview_render_service",
    "pishostudio_app.services.updater_service",
    "pishostudio_app.ui",
    "pishostudio_app.ui.theme",
    "pishostudio_app.ui.format_dialogs",
    "pishostudio_app.ui.math_dialogs",
    "pishostudio_app.ui.editor_panel",
    "pishostudio_app.ui.preview_panel",
    "pishostudio_app.ui.library_dialog",
    "pishostudio_app.ui.settings_dialog",
    "pishostudio_app.ui.update_dialog",
    "pishostudio_app.ui.main_window",
]

excludes = [
    "tkinter",
    "matplotlib",
    "pytest",
    "IPython",
    "jupyter",
    "notebook",
    "sphinx",
    "docutils",
]

a = Analysis(
    ["pishostudio_app/main.py"],
    pathex=[str(PROJECT_ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PishoStudio",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(PROJECT_ROOT / "assets" / "icon.ico") if (PROJECT_ROOT / "assets" / "icon.ico").exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="PishoStudio",
)
