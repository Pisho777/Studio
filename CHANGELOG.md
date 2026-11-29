# Changelog

Todas as mudanças relevantes do **Pisho Studio** são documentadas neste arquivo, seguindo [Semantic Versioning](https://semver.org/).

## [1.2.0] - 2026-11-29

### Adicionado
- **Codec único `.txt` / Editor → AST (`text_codec.py`)**: abrir `.txt`/`.md` ou usar `create_document_from_text` passa pelo mesmo parser do editor (matemática, LaTeX básico, colunas modulares `=== COLUNAS ===` e tabelas explícitas ou implícitas em `\t`/`|`).
- **CLI headless completa no `PishoStudio.exe` e `pishostudio_app.main`**:
  - `--build <txt/glob> -o <pisho/dir> [--paper ...] [--pdf] [--png] [--json]`
  - `--export-pdf <arquivo> -o <saida.pdf>` e `--export-png <arquivo> -o <saida> [--dpi 300]`
  - `--validate <arquivo> [--strict] [--json]` com detecção exata de página para glifos ausentes (`missing_by_page`), colunas não fechadas e excesso de linhas em branco.
  - `--list-glyphs [--json]` para consulta programática da biblioteca real.
- **Documentação e validador para Hermes**: guia [docs/HERMES_GUIDE.md](docs/HERMES_GUIDE.md) e helper [scripts/hermes_validate.py](scripts/hermes_validate.py).
- **Novo glifo manuscrito**: `U+0394.png` (`Δ`) incorporado à biblioteca oficial.

## [1.1.0] - 2026-11-29

### Adicionado
- **Tabelas manuscritas com riscos reais em tinta**: geração de sprites autênticos de caneta (`assets/table_strokes/table_hline_v*.png`, `table_vline_v*.png`) e glifo `U+2502.png` (`│`), com suporte a título opcional, matemática em células (`1/4`, potências, raízes), alinhamento por pautas e quebra automática de página repetindo cabeçalho.
- **Colunas modulares e partes da página**: seções `=== COLUNAS ===` ... `=== FIM COLUNAS ===` configuráveis de 1 a 4 colunas em qualquer região horizontal (`Largura Total`, `Metade Esquerda`, `Metade Direita`, `Centro`, terços ou faixa personalizada `%`), com distribuição automática ou quebra manual (`--- PRÓXIMA COLUNA ---`) e divisória manuscrita opcional.
- **Preview Manuscrito interativo e digitável**: cursor visual (`caret`) na folha, seleção contínua por clique e arraste no manuscrito, digitação/edição direta com foco no preview e acompanhamento automático de rolagem nos dois painéis.
- **Menu de contexto inteligente ("Converter", "Tabela", "Colunas")**: botão direito no editor ou no preview analisa o trecho selecionado (LaTeX `\frac`/`\sqrt`, português matemático, frações ambíguas), sugere equações com prévia manuscrita instantânea e formata seleções tabulares em tabela.

### Corrigido
- Parser matemático ampliado para suportar notação com apóstrofo (`x'`, `x''`), prefixos de item (`a)`, `e)`, `1.2)`), parênteses aninhados (`e)√((9 × 4 - 4)/2)`), expoentes negativos (`16^-3`) e frações algébricas (`x/3`, `6x/36`, `x^2/5`).
- Ajuste automático de escala em expressões longas dentro de colunas estreitas para impedir invasão da coluna vizinha.

## [1.0.1] - 2026-11-29

### Adicionado
- Seleção e restauração da pasta da biblioteca Unicode (`Selecionar Pasta...` e `Restaurar Padrão`) diretamente em **Glifos / Biblioteca de Glifos Reais**, com validação de arquivos `U+*.png` e atualização imediata do preview.

### Corrigido
- Conexão contínua do vínculo superior das raízes (`√`, `∛`, `∜`) utilizando o glifo real `U+2500` e escala vertical em 3 fatias para raízes altas (como frações dentro de raízes).
- Validação segura de caminhos externos no Registro (`HKCU\Software\PishoStudio\GlyphLibraryPath`), ignorando pastas sem glifos válidos.
- Inicialização segura da página de biblioteca do instalador Inno Setup durante atualizações silenciosas.

## [1.0.0] - 2026-11-28

### Adicionado
- Editor desktop lado a lado (PySide6) com preview manuscrito em tempo real, temas Claro/Escuro e sincronização bidirecional.
- Biblioteca real de 163 glifos manuscritos (`GlyphStore`) com fallback oficial para `Pisho_Merged.ttf` e tinta `#173F73` (`FixedInkCompositor`).
- Parser AST matemático recursivo com frações verticais, potências, raízes e espaçamento vertical dinâmico.
- Sistema centralizado de modelos de papel (`Agenda` 210×297 mm e `Caderno Universitário` 200×275 mm) com reconstrução limpa da Agenda.
- Quebra automática de palavras por sílabas do português brasileiro (`pt_BR`) via `pyphen`.
- Exportação PNG (`300 DPI`) e PDF multipágina, além de suporte a lente OpenCV Fisheye.
- Sistema centralizado de versão (`pishostudio_app/version.py`), verificador de atualizações via GitHub Releases, fluxo de atualização assistida com validação SHA-256 e workflow `.github/workflows/release.yml`.
