# PISHO STUDIO — REGRAS PERMANENTES: COMPOSIÇÃO DE FRAÇÕES (DUAS PAUTAS VERTICAIS)

**Projeto:** `D:\Github\Fonts\PishoStudio`  
**Versão:** 1.0 (Fase 3.12.3)  
**Status:** Regras oficiais — não alterar sem revisão visual

---

## 1. Conceito

Uma fração é composta dentro do intervalo entre duas pautas reais consecutivas, utilizando **duas posições de escrita distintas**:

```
                    ┌─────────┐
                    │   num   │  ← numerador (baseline = T)
T = P − D/2 ───────►┤    ─    │  ← divisor U+2500 (traço central em T)
                    │   den   │  ← denominador (baseline = P)
                    └─────────┘
```

O divisor U+2500 funciona como uma **pauta intermediária visual**, não como uma linha desenhada programaticamente.

---

## 2. Parâmetros Fixos

| Parâmetro | Valor | Descrição |
|-----------|-------|-----------|
| `FRACTION_NUMBER_SCALE` | `1.0` (100%) | Escala dos números — **sem redução** |
| `DIVISOR_HORIZONTAL_SCALE` | `1.0` | Divisor escala apenas horizontalmente |
| `VERTICAL_GAP_PX` | `0` | Sem gap extra — fórmulas exatas |
| `LETTER_SPACING_PX` | `4` | Espaçamento entre dígitos (escala original) |
| `DIVISOR_EXTRA_WIDTH_PX` | `10` | Margem lateral extra do divisor |
| `DIVISOR_H_OFFSET_PX` | `30` | Deslocamento horizontal do divisor para a direita |
| `SPEC_BASELINE_Y` | `119` | Baseline oficial dos glifos (local) |
| `DIVISOR_STROKE_CENTER_Y` | `116` | Centro visual do traço do U+2500 (local) |

---

## 3. Geometria da Folha

- Dimensões: `2480 × 3507 px` (300 DPI)
- Margem esquerda: `295 px`
- Margem direita: `177 px`
- Pautas: `baseline_positions.json` (23 pautas, índices 0–22)
- Pautas de escrita: índices 1–21 (primeira e última vazias)
- Espaçamento D: `141 px` (linhas 1–7), `140 px` (linhas 8–21)

---

## 4. Fórmulas de Posicionamento

Para uma fração na pauta real inferior `P` (índice `i` no `writing_centers`):

```
D  = pauta_spacings[i]      # distância da pauta anterior (140 ou 141)
P  = writing_centers[i]     # pauta real inferior
T  = P − D / 2              # pauta intermediária (fração de pixel possível)
```

| Elemento | Baseline | Topo da Imagem (Y) |
|----------|----------|-------------------|
| **Numerador** | `T` | `T − 119` |
| **Divisor U+2500** | — | `T − 116` (traço central alinha com T) |
| **Denominador** | `P` | `P − 119` |

> ⚠️ **Não utilizar o centro da imagem de 180 px** como referência. Usar exclusivamente `SPEC_BASELINE_Y = 119` (números) e `DIVISOR_STROKE_CENTER_Y = 116` (divisor).

---

## 5. Centralização Horizontal

Numerador, divisor e denominador compartilham o mesmo centro horizontal `x_center`.

```
x_num_start  = x_center − num_total_width / 2
x_den_start  = x_center − den_total_width / 2
x_div_start  = x_center − div_new_width / 2 + DIVISOR_H_OFFSET_PX
```

Larguras calculadas a partir dos **Bounding Boxes reais** dos pixels visíveis (não os 100 px transparentes do PNG).

---

## 6. Largura do Divisor

```
content_width = max(num_total_width, den_total_width)
divisor_target_width = content_width + DIVISOR_EXTRA_WIDTH_PX
```

O divisor U+2500 é escalado **apenas horizontalmente** para `divisor_target_width`, preservando:
- Espessura vertical do traço (8 px)
- Posição vertical do traço (Y=116 local)
- Pixels originais do desenho

> ⚠️ **Não redesenhar o divisor.** Usar o PNG real da biblioteca `Organizados/U+2500.png`.

---

## 7. Opacidade

Cada glifo recebe opacidade aleatória de `[0.98, 0.99, 1.00]` para variação natural de tinta.

---

## 8. Implementação

Arquivo principal: `engines/raster_glyph_compositor/fraction_renderer.py`

Método chave: `compose_fraction(numerator, denominator, x_center, pauta_index, scale=1.0)`

---

## 9. Restrições

- Não alterar os PNGs originais da biblioteca
- Não modificar `baseline_positions.json`
- Não reduzir os números para 50% (usar 100%)
- Não redesenhar U+2500 programaticamente
- Não criar pautas artificiais adicionais
- Não utilizar TTF para substituir glifos raster disponíveis
- Primeira e última pauta permanecem vazias

---

## 10. Critério de Aprovação Visual

Uma fração 1/2 aprovada deve apresentar:

1. ✅ Numerador com baseline na pauta intermediária T
2. ✅ Divisor U+2500 com traço central alinhado a T
3. ✅ Denominador com baseline na pauta real P
4. ✅ Números em escala 100% (tamanho original)
5. ✅ Centralização horizontal compartilhada
6. ✅ Deslocamento do divisor 30 px para a direita
7. ✅ Sem colisão com pautas vizinhas (~70 px por metade, números ~59 px)

---

**Regras assinadas:** Fase 3.12.3 — Pisho Studio  
**Arquivo:** `reports/fraction_composition_rules.md`