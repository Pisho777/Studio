# PISHO STUDIO — FASE 3.12.1: DIAGNÓSTICO GEOMÉTRICO PARA FRAÇÕES

**Data:** 22/11/2026  
**Projeto:** `D:\Github\Fonts\PishoStudio`  
**Script:** `diagnostic_fraction_geometry.py`

---

## 1. Geometria Oficial da Folha

### 1.1 Pautas (baseline_positions.json)

| Índice | Y Center (px) | Tipo | Espessura (px) |
|--------|--------------|------|----------------|
| 1 | 210 | Boundary superior | 2 |
| 2 | 351 | **Escrita (Linha 1)** | 1 |
| 3 | 492 | **Escrita (Linha 2)** | 1 |
| 4 | 633 | **Escrita (Linha 3)** | 1 |
| 5 | 774 | **Escrita (Linha 4)** | 1 |
| 6 | 915 | **Escrita (Linha 5)** | 1 |
| 7 | 1056 | **Escrita (Linha 6)** | 1 |
| 8 | 1197 | **Escrita (Linha 7)** | 1 |
| 9 | 1337 | **Escrita (Linha 8)** | 1 |
| 10 | 1477 | **Escrita (Linha 9)** | 1 |
| 11 | 1617 | **Escrita (Linha 10)** | 1 |
| 12 | 1757 | **Escrita (Linha 11)** | 1 |
| 13 | 1897 | **Escrita (Linha 12)** | 1 |
| 14 | 2037 | **Escrita (Linha 13)** | 1 |
| 15 | 2177 | **Escrita (Linha 14)** | 1 |
| 16 | 2317 | **Escrita (Linha 15)** | 1 |
| 17 | 2457 | **Escrita (Linha 16)** | 1 |
| 18 | 2597 | **Escrita (Linha 17)** | 1 |
| 19 | 2737 | **Escrita (Linha 18)** | 1 |
| 20 | 2877 | **Escrita (Linha 19)** | 1 |
| 21 | 3017 | **Escrita (Linha 20)** | 1 |
| 22 | 3157 | **Escrita (Linha 21)** | 1 |
| 23 | 3297 | Boundary inferior | 2 |

### 1.2 Espaçamentos entre pautas consecutivas

| De → Para | Espaçamento (px) |
|-----------|-----------------|
| Pauta 1→2 (210→351) | 141 |
| Pauta 2→3 (351→492) | **141** ← primeira linha de escrita |
| Pauta 3→4 (492→633) | **141** |
| Pauta 4→5 (633→774) | **141** |
| Pauta 5→6 (774→915) | **141** |
| Pauta 6→7 (915→1056) | **141** |
| Pauta 7→8 (1056→1197) | **141** |
| Pauta 8→9 (1197→1337) | **140** |
| Pauta 9→10 (1337→1477) | **140** |
| ... | **140** (demais) |
| Pauta 22→23 (3157→3297) | 140 |

**Espaço vertical entre linhas de escrita: 140–141 px**

---

## 2. Inspeção do Divisor U+2500 (BOX DRAWINGS LIGHT HORIZONTAL)

Arquivo: `glyph_library/input/Organizados/U+2500.png`

| Métrica | Valor |
|---------|-------|
| Dimensões da imagem | 100 × 180 px |
| BBox (pixels visíveis) | left=0, right=99, top=112, bottom=127 |
| Tamanho do BBox | **100 × 16 px** |
| Left bearing | 0 px |
| Right bearing | 0 px |
| Centro geométrico | (49.5, 119.5) |
| **Y do traço principal** | **116 px** |
| Espessura do traço | ~8 px |
| Baseline oficial (Y=119) | 119 px |
| Distância centro→baseline | +0.5 px |

### ⚠️ Descoberta Crítica
> **O traço horizontal do U+2500 está em Y=116, ou seja, 3 px ACIMA da baseline oficial Y=119.**

Isso significa que, se posicionarmos a baseline do glifo (Y=119) exatamente na pauta da folha, o traço aparecerá 3 px **acima** da linha da pauta.

---

## 3. Inspeção dos Números 0-9

Todos em `glyph_library/input/Organizados/U+003X.png` (100×180 px cada)

| Dígito | BBox (L×A) | Left Bearing | Right Bearing | Centro Y | Dist. Centro→Baseline (Y=119) |
|--------|------------|--------------|---------------|----------|-------------------------------|
| 0 | 28×54 | 35 | 37 | 92.5 | **-26.5** |
| 1 | 30×65 | 27 | 43 | 88.0 | **-31.0** |
| 2 | 42×57 | 31 | 27 | 93.0 | **-26.0** |
| 3 | 35×55 | 31 | 34 | 95.0 | **-24.0** |
| 4 | 29×58 | 32 | 39 | 91.5 | **-27.5** |
| 5 | 34×60 | 28 | 38 | 92.5 | **-26.5** |
| 6 | 27×59 | 35 | 38 | 93.0 | **-26.0** |
| 7 | 37×59 | 35 | 28 | 91.0 | **-28.0** |
| 8 | 29×61 | 32 | 39 | 90.0 | **-29.0** |
| 9 | 32×63 | 29 | 39 | 91.0 | **-28.0** |

### Resumo Estatístico
| Métrica | Valor |
|---------|-------|
| Altura BBox (mín/máx/média) | 54 / 65 / **59.1 px** |
| Largura BBox (mín/máx/média) | 27 / 42 / **32.3 px** |
| Centro Y (mín/máx/média) | 88.0 / 95.0 / **91.8 px** |
| Distância centro→baseline Y=119 | -31.0 / -24.0 / **-27.2 px** |

### ⚠️ Descoberta Crítica
> **Todos os números têm seu centro geométrico ACIMA da baseline Y=119 (distância média -27.2 px).**  
> O corpo dos números cresce **para cima** a partir da baseline (Y diminui = sobe na tela).  
> O bottom do BBox toca ou passa levemente a baseline (Y=119 a 122).

---

## 4. Espaço Disponível para Frações

Usando a **primeira linha de escrita (Y=351)** como referência:

| Região | Y Inicial | Y Final | Espaço (px) |
|--------|-----------|---------|-------------|
| Boundary superior | 210 | 351 | 141 |
| **Linha 1 (pauta)** | **351** | — | — |
| Espaço para fração | 351 | 492 | **141** |
| Linha 2 (pauta) | 492 | — | — |

### Necessidade Vertical da Fração

```
Divisor (U+2500) na pauta Y=351:
  - Traço real em Y=351 - 3 = 348 (3 px acima da pauta)
  
Numerador (acima do divisor):
  - Baseline do glifo deve ficar ACIMA do divisor
  - Corpo do número cresce para cima (Y diminui)
  - Altura necessária ≈ altura BBox - |distância centro→baseline|
  - ≈ 59.1 - 27.2 = **31.9 px** (mínimo) → usar ~60 px com folga

Denominador (abaixo do divisor):
  - Baseline do glifo deve ficar ABAIXO do divisor  
  - Corpo do número cresce para cima a partir da baseline
  - O número fica ENTRE o divisor e sua baseline
  - Espaço necessário ≈ |distância centro→baseline| = **27.2 px**

Total vertical: ~60 + 8 (traço) + 27 = **~95 px**
Disponível: **141 px** ✅ CABE COM FOLGA
```

---

## 5. Diagnóstico do FractionRenderer Atual

Arquivo: `engines/raster_glyph_compositor/fraction_renderer.py`

### Problemas Identificados

#### 5.1 Posicionamento Invertido do Numerador
**Código atual (linha ~220):**
```python
numerator_y = divisor_y - num_height - VERTICAL_GAP_PX
```
Isso coloca a **baseline do numerador ACIMA** do divisor. Mas:
- A baseline Y=119 significa: **corpo do número está ACIMA da baseline** (Y < 119)
- Se baseline do numerador está acima do divisor → corpo do número fica **ainda mais acima**
- **Resultado:** Numerador flutua muito acima do divisor, sem conexão visual

#### 5.2 Divisor U+2500 Deslocado
**Código atual:** Posiciona divisor com `divisor_y_px = y_divisor` e `div_y = divisor_y - div_h // 2`
- O divisor tem 180px de altura, traço em Y=116 local
- Centralizar verticalmente coloca o traço em `y_divisor - 90 + 116 = y_divisor + 26`
- **Resultado:** Traço aparece **26 px ABAIXO da pauta** em vez de na pauta

#### 5.3 Função `render_text_line()` Inadequada para Frações
- Usa **uma única baseline** para toda a linha
- Frações precisam de **duas baselines diferentes** (numerador e denominador)
- Não permite especificar baseline customizada por glifo

#### 5.4 Centralização Horizontal
- Números têm bearings variados (L=27-35, R=27-43)
- Divisor tem bearing 0 (ocupa toda largura 100px)
- Código centraliza pela largura total da imagem, não pelo centro visual dos números

---

## 6. Correções Necessárias

### 6.1 Posicionamento Vertical Correto

```python
# Divisor U+2500: colocar sua BASELINE (Y=119 local) na pauta
# Traço real ficará em pauta_y - 3 (3 px acima da linha)
divisor_baseline_y = pauta_y  # Y=351
divisor_top_y = divisor_baseline_y - 119  # topo da imagem do divisor

# Numerador: baseline DO GLIFO acima do divisor
# Gap vertical entre divisor e baseline do numerador
numerator_baseline_y = pauta_y - VERTICAL_GAP_PX  # ex: 351 - 12 = 339
# Corpo do número ficará entre Y=339-119=220 e Y=339 (acima do divisor)

# Denominador: baseline DO GLIFO abaixo do divisor
denominator_baseline_y = pauta_y + VERTICAL_GAP_BOTTOM_PX  # ex: 351 + 12 = 363
# Corpo do número ficará entre Y=351 e Y=363 (abaixo do divisor)
```

### 6.2 Nova Função de Renderização para Frações

```python
def render_fraction_part(
    self,
    text: str,
    x_center: int,
    baseline_y: int,        # Baseline DO GLIFO (não da pauta!)
    scale: float,
    letter_spacing_px: int,
) -> Tuple[List[dict], int, int]:
    """Renderiza numerador OU denominador com baseline customizada."""
    # Igual a render_text_line mas aceita baseline_y como parâmetro
    # glyph_top_y = baseline_y - scaled_baseline_y + v_jitter
```

### 6.3 Largura do Divisor
- Esticar U+2500 horizontalmente para: `max(num_width, den_width) + DIVISOR_WIDTH_EXTRA_PX`
- Preservar altura original (16px BBox) ou escalar proporcionalmente

### 6.4 Centralização
- Calcular centro visual dos números (considerando bearings)
- Centro do divisor = centro dos números = centro da fração

---

## 7. Imagem de Diagnóstico Gerada

Arquivo: `output/phase3_12_1_diagnostic_geometry.png`

Mostra:
- ✅ Pautas oficiais (vermelho=boundary, cinza=escrita)
- ✅ Baseline do glifo Y=119 (verde) sobreposta à pauta
- ✅ Área do numerador (azul, acima)
- ✅ Área do denominador (vermelho, abaixo)

---

## 8. JSON com Dados Completos

Arquivo: `output/phase3_12_1_diagnostic_geometry.json`

Contém todas as métricas brutas para uso na correção do FractionRenderer.

---

## 9. Próximos Passos

1. **Corrigir `fraction_renderer.py`** aplicando as correções da seção 6
2. **Testar fração simples 1/2** na primeira pauta
3. **Validar visualmente** alinhamento do divisor com a pauta
4. **Testar frações maiores** (125/256) para centralização
5. **Regerar todos os testes** da Fase 3.12

---

**Status:** Diagnóstico completo. Aguardando aprovação para implementar correções.