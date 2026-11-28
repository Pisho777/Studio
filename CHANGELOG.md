# Changelog

Todas as mudanças relevantes do **Pisho Studio** são documentadas neste arquivo, seguindo [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-11-28

### Adicionado
- Editor desktop lado a lado (PySide6) com preview manuscrito em tempo real, temas Claro/Escuro e sincronização bidirecional.
- Biblioteca real de 163 glifos manuscritos (`GlyphStore`) com fallback oficial para `Pisho_Merged.ttf` e tinta `#173F73` (`FixedInkCompositor`).
- Parser AST matemático recursivo com frações verticais, potências, raízes e espaçamento vertical dinâmico.
- Sistema centralizado de modelos de papel (`Agenda` 210×297 mm e `Caderno Universitário` 200×275 mm) com reconstrução limpa da Agenda.
- Quebra automática de palavras por sílabas do português brasileiro (`pt_BR`) via `pyphen`.
- Exportação PNG (`300 DPI`) e PDF multipágina, além de suporte a lente OpenCV Fisheye.
- Sistema centralizado de versão (`pishostudio_app/version.py`), verificador de atualizações via GitHub Releases, fluxo de atualização assistida com validação SHA-256 e workflow `.github/workflows/release.yml`.
