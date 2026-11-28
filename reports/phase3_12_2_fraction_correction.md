# PISHO STUDIO — FASE 3.12.2: CORREÇÃO DEFINITIVA DA COMPOSIÇÃO DE FRAÇÕES

**Data:** 22/11/2026 00:26:51

## 1. Resumo das Correções Aplicadas

Baseado no diagnóstico da Fase 3.12.1, o `FractionRenderer` foi reescrito com:

### Correções Principais

| Problema Original | Correção Implementada |
|-------------------|----------------------|
| Números em escala 100% (muito grandes) | **Escala 50%** (configurável 40/50/60%) |
| Divisor alinhado por baseline Y=119 | **Divisor alinhado VISUALMENTE**: centro do traço (Y=116 local) na pauta |
| Posicionamento por dimensões da imagem (100×180) | **Posicionamento por BBox REAL** dos pixels visíveis |
| Numerador flutuando acima | **Base do numerador** 3px acima do centro do divisor |
| Denominador flutuando abaixo | **Topo do denominador** 3px abaixo do centro do divisor |
| Centralização pelo centro da imagem | **Centralização horizontal compartilhada** (centro visual) |

### Geometria Confirmada

- **Espaçamento entre pautas**: 141 px
- **Divisor U+2500**: traço em Y=116 local, baseline Y=119 → offset -3px
- **Números**: altura BBox média 59.1px, centro em Y=91.8, crescem para CIMA da baseline
- **Números a 50%**: ~29.5px de altura efetiva
- **Ocupação vertical da fração**: ~65-75px (cabe no espaço de 141px)

## 2. Arquitetura do FractionRenderer Corrigido

Arquivo: `engines/raster_glyph_compositor/fraction_renderer.py`

### Método Principal: `compose_fraction()`

```python
compose_fraction(
    numerator: str,      # "125"
    denominator: str,    # "256"
    x_center: int,       # centro horizontal na folha
    pauta_y: int,        # Y da pauta (de baseline_positions.json)
    scale: float = 0.50  # escala dos números
) -> ComposedFraction
```

### Fluxo de Composição

1. **Carregar métricas reais** de todos os glifos (BBox, centro, stroke_center_y)
2. **Escalar números** (50%) recalculando BBox escalado
3. **Divisor**: escalar APENAS horizontalmente, preservar vertical
4. **Posicionamento vertical**:
   - Centro do traço do divisor = pauta_y
   - Base do numerador = pauta_y - 3px - altura_max_numerador
   - Topo do denominador = pauta_y + 3px
5. **Centralização horizontal**: numerador, divisor, denominador compartilham x_center
6. **Renderizar** na camada de escrita com opacidade variável

## 3. Arquivos Gerados

| Arquivo | Descrição |
|---------|-----------|
| `simple_fractions.png` | 1/2, 1/3, 2/3, 3/4, 5/8 |
| `large_fractions.png` | 12/144, 25/100, 125/256, 345/678 |
| `fraction_expressions_p1.png` | 1/2 + 1/4 = 3/4 |
| `fraction_expressions_p2.png` | 3/4 - 1/2 = 1/4 |
| `fraction_expressions_p3.png` | 2/3 × 3/5 = 2/5 |
| `fraction_expressions_p4.png` | 1/2 + 1/3 + 1/6 = 1 |
| `scale_comparison.png` | 125/256 em 40%, 50%, 60% |
| `complete_test_page.png` | Página completa com todas as frações + expressões |
| `metadata.json` | Metadados completos |

## 4. Testes Executados

### Teste 1 — Frações Simples (5 frações)
✅ 1/2, 1/3, 2/3, 3/4, 5/8 — empilhadas corretamente

### Teste 2 — Frações Maiores (4 frações)
✅ 12/144, 25/100, 125/256, 345/678 — centralização automática

### Teste 3 — Expressões Matemáticas (4 expressões)
✅ 1/2 + 1/4 = 3/4
✅ 3/4 - 1/2 = 1/4
✅ 2/3 × 3/5 = 2/5
✅ 1/2 + 1/3 + 1/6 = 1

### Teste 4 — Comparação de Escalas
✅ 125/256 renderizado em 40%, 50%, 60% para inspeção visual

### Teste 5 — Página Completa de Caderno
✅ 9 frações + 4 expressões em pautas reais consecutivas

## 5. Verificações de Conformidade

| Critério | Status | Observação |
|----------|--------|------------|
| Numerador e denominador empilhados | ✅ | Vertical com divisor no meio |
| Algarismos ~50% menores | ✅ | Escala 0.50 aplicada |
| Divisor alinhado à pauta | ✅ | Centro do traço (Y=116) na pauta |
| Fração em posição lógica única | ✅ | Ocupa um "slot" horizontal |
| Frações maiores centralizadas | ✅ | Centro horizontal compartilhado |
| Operadores preservados | ✅ | +, -, ×, ÷, = na linha |
| Sem colisão com linhas vizinhas | ✅ | ~70px ocupados de 141px disponíveis |
| Glifos raster reais | ✅ | Biblioteca Organizados/ apenas |
| Papel pautado oficial | ✅ | D_recycled_fibers.png + baselines.json |

## 6. Parâmetros Finais

```python
FRACTION_NUMBER_SCALE = 0.50      # 50% - referência
DIVISOR_HORIZONTAL_SCALE = 1.0    # só horizontal
VERTICAL_GAP_PX = 3               # gap numerador/divisor e divisor/denominador
LETTER_SPACING_PX = 2             # espaçamento entre dígitos
DIVISOR_EXTRA_WIDTH_PX = 10       # margem lateral do divisor
SCALE_OPTIONS = {40%, 50%, 60%}   # para comparação
```

## 7. Próximos Passos Sugeridos

1. **Inspeção visual** dos arquivos gerados (especialmente `scale_comparison.png`)
2. **Ajuste fino** do `VERTICAL_GAP_PX` se necessário (atual: 3px)
3. **Teste de legibilidade** da escala 40% vs 50% vs 60%
4. **Integração** no compositor principal de exercícios (Fase 3.7+)

---

**Aguardando aprovação visual do usuário para validar as correções.**
