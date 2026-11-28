# PISHO STUDIO — FASE 3.12.3: FRAÇÕES COM DUAS PAUTAS VERTICAIS

**Data:** 22/11/2026 00:53:22

## 1. Conceito: Duas Pautas Verticais

A fração é composta dentro do intervalo entre duas pautas reais consecutivas:

```
Pauta anterior ──────► (distância D)
        │
        │   Numerador (baseline = T)
        │   ┌─────────┐
        │   │   1     │  ← topo da imagem = T - 119
        │   └─────────┘
T = P - D/2 ───────► Divisor U+2500 (traço central em T)
        │   ┌─────────┐
        │   │   2     │  ← topo da imagem = P - 119
        │   └─────────┘
        │
Pauta real (P) ─────► Denominador (baseline = P)
```

Onde:
- **P** = coordenada Y da pauta real inferior (de `baseline_positions.json`)
- **D** = distância entre pauta anterior e atual (140 ou 141 px)
- **T** = P - D/2 = pauta intermediária calculada

## 2. Posicionamento Exato (Fórmulas)

| Elemento | Baseline | Topo da Imagem (Y) |
|----------|----------|-------------------|
| Numerador | T | T - 119 |
| Divisor U+2500 | — | T - 116 (centro do traço em T) |
| Denominador | P | P - 119 |

**Não há redução de escala** — números em 100% (tamanho original).

## 3. Geometria Confirmada

| Métrica | Valor |
|---------|-------|
| Espaçamento D (linhas 1-7) | 141 px |
| Espaçamento D (linhas 8-21) | 140 px |
| Pauta intermediária T | P - 70.5 ou P - 70 |
| Altura média números (BBox) | 59.1 px |
| Espaço por metade | ~70 px |
| Folga vertical | ~11 px por metade ✅ |

## 4. Arquivos Gerados

| Arquivo | Descrição |
|---------|-----------|
| `fractions_simple.png` | 1/2, 1/3, 2/3, 3/4, 5/8 (linhas 1-5) |
| `fractions_large.png` | 12/144, 25/100, 125/256, 345/678 (linhas 6-9) |
| `fraction_expressions_p1.png` | 1/2 + 1/4 = 3/4 (linha 10) |
| `fraction_expressions_p2.png` | 3/4 - 1/2 = 1/4 (linha 11) |
| `fraction_expressions_p3.png` | 2/3 × 3/5 = 2/5 (linha 12) |
| `fraction_expressions_p4.png` | 1/2 + 1/3 + 1/6 = 1 (linha 13) |
| `geometry_comparison.png` | Pautas reais (vermelho) + intermediárias (verde) + frações |
| `complete_fraction_test_page.png` | Todas as frações + expressões distribuídas |
| `metadata.json` | Metadados completos com coordenadas calculadas |

## 5. Testes Executados

### Teste 1 — Frações Simples (5 frações, linhas 1-5)
✅ 1/2, 1/3, 2/3, 3/4, 5/8

### Teste 2 — Frações Maiores (4 frações, linhas 6-9)
✅ 12/144, 25/100, 125/256, 345/678

### Teste 3 — Expressões Matemáticas (4 expressões, linhas 10-13)
✅ 1/2 + 1/4 = 3/4
✅ 3/4 - 1/2 = 1/4
✅ 2/3 × 3/5 = 2/5
✅ 1/2 + 1/3 + 1/6 = 1

### Teste 4 — Comparação Geométrica
✅ Visualização de pautas reais (vermelho) e intermediárias (verde) com frações 1/2 nas linhas 1-5

### Teste 5 — Página Completa
✅ 9 frações + 4 expressões em 13 pautas consecutivas

## 6. Verificações de Conformidade

| Critério | Status | Observação |
|----------|--------|------------|
| Numerador na pauta intermediária T | ✅ | Baseline = T = P - D/2 |
| Divisor U+2500 alinhado a T | ✅ | Traço central (Y=116) em T |
| Denominador na pauta real P | ✅ | Baseline = P |
| Números em escala 100% | ✅ | Sem redução |
| Centralização horizontal | ✅ | Centro compartilhado |
| Divisor acompanha largura | ✅ | max(num, den) + 10px |
| Sem colisão com pautas vizinhas | ✅ | ~70px por metade, números 59px |
| Glifos raster reais | ✅ | Biblioteca Organizados/ apenas |
| Operadores preservados | ✅ | +, -, ×, ÷, = na linha normal |

## 7. Coordenadas Calculadas (Exemplo - Linha 1)

| Parâmetro | Valor |
|-----------|-------|
| P (pauta real) | 351 px |
| D (distância) | 141 px |
| T (intermediária) | 280.5 px |
| Numerador topo | 161.5 px |
| Divisor topo | 164.5 px |
| Denominador topo | 232 px |

## 8. Próximos Passos Sugeridos

1. **Inspeção visual** de `fractions_simple.png` e `geometry_comparison.png`
2. **Verificar** alinhamento do traço U+2500 com a linha verde (intermediária)
3. **Confirmar** que denominador toca a linha vermelha (pauta real)
4. **Avaliar** folga vertical (~11px) — suficiente ou precisa ajuste?
5. **Integrar** no compositor principal de exercícios

---

**Aguardando aprovação visual do usuário.**
