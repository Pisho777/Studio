# PISHO STUDIO — RELATÓRIO DE CONFIGURAÇÃO DA BIBLIOTECA DE GLIFOS (Fase 3.6)

## Objetivo

Implementar a infraestrutura para receber e utilizar glifos reais fotografados
da caligrafia do usuário, preparando o caminho para a composição de páginas com
escrita autêntica (não sintética).

## Estrutura de Diretórios Criada

```
glyph_library/
├── manifest.json              # Fonte oficial de metadados (JSON)
├── index.json                 # Índice existente preservado
├── importer.py                # Importador de PNGs RGBA
├── validator.py               # Validador de glifos
├── specimen_generator.py      # Gerador de espécimes visuais
├── input/                     # Pasta de entrada para arquivos brutos do Krita
├── imported/                  # Glifos aprovados, organizados por categoria
│   ├── uppercase/
│   ├── lowercase/
│   ├── numbers/
│   ├── accented/
│   ├── punctuation/
│   ├── mathematical/
│   ├── ligatures/
│   └── words/
├── rejected/                  # Arquivos reprovados com motivo registrado
├── specimens/                 # Folhas de espécimes geradas
└── validation_report.json     # Relatório de validação (gerado após execução)

engines/raster_glyph_compositor/
└── __init__.py                # Estrutura do compositor futuro

reports/
└── glyph_library_setup.md     # Este relatório
```

## Especificação Oficial de Imagem

| Parâmetro | Valor |
|-----------|-------|
| Largura | 100 px |
| Altura | 180 px |
| Baseline | Altura 61 da imagem (eixo Y positivo para baixo) |
| Formato | PNG RGBA |
| Fundo | Transparente |
| Nomeação | `{char}_{unicode}_{variant}.png` (ex: `A_0041_0.png`) |

## Categorias de Glifos

1. **uppercase** — Letras maiúsculas (A-Z)
2. **lowercase** — Letras minúsculas (a-z)
3. **numbers** — Dígitos (0-9)
4. **accented** — Caracteres com acento/diacríticos (Unicode > 127)
5. **punctuation** — Sinais de pontuação
6. **mathematical** — Símbolos matemáticos
7. **ligatures** — Sequências conectadas curtas (2-3 caracteres)
8. **words** — Palavras completas (4+ caracteres)

## Fluxo de Importação

1. O usuário recorta cada caractere no Krita, remove o fundo e exporta PNG RGBA.
2. Coloca os arquivos em `glyph_library/input/`.
3. Executa `python glyph_library/importer.py` para importar.
4. O importador valida (PNG, RGBA, 100×180, não transparente, não vazio, sem duplicatas).
5. Arquivos aprovados vão para `glyph_library/imported/<categoria>/`.
6. Arquivos reprovados vão para `glyph_library/rejected/` com motivo registrado.
7. O `manifest.json` é atualizado com os metadados de cada glifo.

## Metadados por Glifo (manifest.json)

Cada entrada registra:
- ID único (`{char}_{unicode}_{variant}`)
- Caractere Unicode
- Categoria
- Variante
- Caminho do PNG
- Largura, altura
- Bounding box (left, top, right, bottom)
- Baseline relativa ao recorte
- Left bearing, right bearing
- Advance width
- Ascender, descender
- Origem da fotografia
- SHA-256 (para detecção de duplicatas)
- Status de validação
- Data de importação

## Validador (`validator.py`)

Detecta e registra (sem excluir):
- PNG inválido ou corrompido
- Ausência de canal alfa
- Dimensões incorretas (não 100×180)
- Alpha inteiramente transparente
- Recorte vazio
- Excesso de espaço vazio (< 1% de pixels com tinta)
- Caractere cortado (tinta nas bordas)
- Duplicatas por SHA-256
- Colisão de identificadores

## Gerador de Espécimes (`specimen_generator.py`)

Gera:
- `specimen_sheet.png` — Folha com todos os glifos organizados por categoria
- `comparison_{char}.png` — Comparação lado a lado de variantes de um caractere

## Compositor Raster (`engines/raster_glyph_compositor/`)

Estrutura definida com:
- `RasterGlyphCompositor` — Classe principal
- Carregamento de PNGs RGBA
- Índice de glifos por caractere
- Seleção determinística de variantes por seed
- Fallback para `Pisho_Merged.ttf` quando não houver amostra real
- Registro de origem: `REAL_GLYPH`, `TTF_FALLBACK`, `MISSING`

**Nota:** A composição completa de páginas será ativada apenas quando houver
cobertura suficiente de amostras reais na biblioteca.

## Regras Preservadas (Nenhuma Alteração)

- Fonte oficial: `Pisho_Merged.ttf` (não modificada)
- Papel: `D_recycled_fibers.png` (não modificado)
- Geometria: `baseline_positions.json` (23 pautas, não modificado)
- Primeira pauta (Y=210): vazia
- Escrita começa na segunda pauta (Y=351)
- Margem esquerda: 295 px (25 mm)
- Margem direita: 177 px (15 mm)
- Tamanho da fonte: 64 pt
- Deslocamento vertical: +22 px
- Opacidade: 98%, 99%, 100%
- Nenhum caractere sintético será adicionado à biblioteca

## Próximos Passos

1. O usuário deposita fotografias recortadas no Krita em `glyph_library/input/`.
2. Executa o importador para validar e organizar.
3. Executa o validador para verificar qualidade.
4. Executa o gerador de espécimes para revisão visual.
5. Quando houver cobertura suficiente, ativa a composição completa com `RasterGlyphCompositor`.

## Status

**Infraestrutura pronta.** Aguardando as primeiras fotografias reais do usuário.

Nenhum caractere sintético foi adicionado. Nenhum arquivo existente foi excluído.
