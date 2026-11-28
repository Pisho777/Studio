# Contribuindo com o Pisho Studio

1. Crie uma branch a partir de `main` para sua alteração.
2. Mantenha `pishostudio_app/domain/` e `engines/` **100% independentes de `PySide6`**.
3. Não modifique os ativos oficiais (`Pisho_Merged.ttf`, `glyph_library/input/Organizados/`, `baseline_positions.json`) sem aprovação explícita.
4. Execute toda a suíte de testes antes de enviar:
   ```powershell
   $env:QT_QPA_PLATFORM = "offscreen"
   .\.venv\Scripts\python.exe -m pytest -v
   ```
