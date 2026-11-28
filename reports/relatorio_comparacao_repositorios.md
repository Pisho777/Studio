# RELATÓRIO TÉCNICO — COMPARAÇÃO DE REPOSITÓRIOS DE GERAÇÃO DE CALIGRAFIA

## Projetos Auditados

| Projeto | URL | Licença | Linguagem | Stack Principal |
|---------|-----|---------|-----------|-----------------|
| **smolkapps/handwriting-generator** | github.com/smolkapps/handwriting-generator | MIT (código) / OFL (fonte) | Python | Pillow, fontTools |
| **dixonSolutions/WriteUP** | github.com/dixonSolutions/WriteUP | MIT (código) / OFL (fontes) | Python + Svelte | FastAPI, OpenCV, NumPy, Pillow |
| **ogdaastra/text_to_handwriting** | github.com/ogdaastra/text_to_handwriting | MIT | Python | Pillow, NumPy |
| **bO-05/handwritten** | github.com/bO-05/handwritten | Grátis uso comercial | Python | OpenCV, fontTools, ttfautohint, Pillow, NumPy |

---

## 1. smolkapps/handwriting-generator

### Abordagem
Renderização tipográfica (font-rendering), **não** ML. Desenha glyph-by-glyph usando uma fonte TTF e aplica randomização por glifo (baseline wander, rotação leve, variação de tamanho) para simular caligrafia.

### Características Técnicas
- **Per-glyph randomization:** baseline wander, slight rotation, size wobble
- **Seed determinística:** mesmo texto + seed + settings = PNG byte-identêntico
- **Wrapper de papel:** blank, lined, none (transparente)
- **Quebra de linha:** word-wrap por largura em px
- **Dependências:** Pillow >= 9.1.0 (apenas runtime)
- **CLI:** `--font`, `--size`, `--color`, `--width`, `--jitter`, `--line-spacing`, `--paper`, `--margin`, `--seed`

### Limitações
- Usa apenas uma fonte TTF (não múltiplas amostras por caractere)
- Não detetecta papel real
- Não aplica perspectiva fotográfica
- Não mescla tinta com textura de papel físico

---

## 2. dixonSolutions/WriteUP

### Abordagem
Conversão de texto em página manuscrita realista usando **foto de papel real** como base. Visão computacional para detetar a página na foto, layout de texto com física de caligrafia real, e blend de tinta na perspectiva, iluminação e grão do papel.

### Características Técnicas
- **CV page detection:** deteção de quad + homografia a partir de fotos reais
- **Style learning:** aprende estilo de caligrafia a partir de amostras
- **Per-glyph jittered renderer:** com blend de multiplicação consciente de perspetiva
- **Ink color:** extraída dos 40% pixels mais escuros (núcleos do traço)
- **Deskew baselines:** antes de slant/pitch/wander (fotos de celular estão rotacionadas)
- **Page detection parâmetros:** MIN_AREA_FRACTION 0.08, rejeita quads degenerados/não-convexos, clipping aos bounds, ordenação por centroide angular
- **Style learning:** máscara de glifo limpa com filtros de aspecto + área + contraste local
- **Stack:** FastAPI backend, Svelte 5 + Tailwind 4 + shadcn-svelte frontend, SQLite
- **API:** /api/papers, /api/styles, /api/render, /api/renders, /api/files

### Limitações
- Requer Python 3.11+, Node 20+
- Frontend complexo (Svelte + Vite)
- Não é um módulo Python simples; é uma aplicação completa

---

## 3. ogdaastra/text_to_handwriting

### Abordagem
Texto para caligrafia usando fonte TTF customizada + textura de papel. Efeitos realistas de pressão de caneta, acúmulo de tinta, desfoque por caractere, smudge, sombreamento, distorção, ghosting.

### Características Técnicas
- **Custom handwriting font:** .ttf criada via Calligraphr (template preenchido à mão)
- **Paper texture:** sobreposição de região aleatória de arquivo de textura de papel
- **Efeitos:** pressão de caneta (variação de opacidade), pooling de tinta (finais de traço mais escuros), blur por caractere, smudge aleatório, ghosting (repetição sutil), crinkle (distorção de papel amassado)
- **Configuração:** words_per_line, line_spacing, base_font_size, margin_x, margin_y, blur_strength, shading_strength, crinkle_strength, pen_thickness
- **Múltiplas fontes:** alternância aleatória entre fontes para variação de estilo
- **Dependências:** Pillow, NumPy

### Limitações
- Não detecta papel real (usa textura estática)
- Não aplica perspectiva fotográfica
- Não aprende estilo de amostras reais (usa fonte TTF gerada externamente)

---

## 4. bO-05/handwritten

### Abordagem
Pipeline completo para converter uma folha digitalizada de caligrafia em arquivos de fonte TTF/WOFF/WOFF2.

### Características Técnicas
- **6 fases:** Pré-processamento de imagem → Segmentação de caracteres → Vetorização → Engenharia de métricas → Montagem da fonte → Página de espécime
- **Pré-processamento:** Thresholding adaptativo, remoção de linhas de borda, limpeza morfológica de ruído
- **Segmentação:** Detecção de linha por perfil de projeção, isolamento de caractere por contornos com corte inteligente de artefatos
- **Vetorização:** Detecção de contornos OpenCV com aproximação poligonal (approxPolyDP)
- **Métricas:** Cap height e x-height medidos dos dados reais do glifo; espaçamento normalizado UPM
- **Montagem:** fontTools FontBuilder com 61 pares de kerning, auto-hinting via ttfautohint, exportação multi-formato
- **Heurísticas:** Algoritmo de retenção de ponto (para i, j, ?, !), ancoragem de baseline local robusta, mapeamento preciso de símbolos

### Limitações
- Produz uma fonte TTF (não múltiplas amostras por caractere)
- Não renderiza texto diretamente; produz arquivos de fonte
- Não detetecta papel real
- Não aplica perspectiva fotográfica

---

## Matriz Comparativa

| Recurso | smolkapps | WriteUP | ogdaastra | bO-05 |
|---------|-----------|---------|-----------|-------|
| Renderização por glifo | ✅ | ✅ | ✅ | ❌ (produz fonte) |
| Múltiplas amostras por caractere | ❌ | ✅ (style learning) | ❌ | ❌ |
| Detecção de papel real | ❌ | ✅ (CV + homografia) | ❌ | ❌ |
| Transformação de perspectiva | ❌ | ✅ | ❌ | ❌ |
| Composição de tinta com papel | ❌ | ✅ (multiply blend) | ❌ (textura estática) | ❌ |
| Variação de tamanho por caractere | ✅ | ✅ | ❌ | ❌ |
| Baseline wander | ✅ | ✅ | ❌ | ❌ |
| Determinístico por seed | ✅ | ✅ | ❌ | ❌ |
| Pipeline de criação de fonte | ❌ | ❌ | ❌ | ✅ |
| Dependências mínimas | Pillow | OpenCV, NumPy, FastAPI | Pillow, NumPy | OpenCV, fontTools, ttfautohint |

---

## Recomendações para o Pisho Studio

1. **TTF Renderer (Teste A):** Basear-se no `smolkapps/handwriting-generator` para renderização por glifo com variação de escala, posição, rotação e tinta. Manter a fonte Pisho_Merged.ttf.

2. **Glyph Library (Teste B):** Basear-se no `bO-05/handwritten` para segmentação de caracteres de folhas digitalizadas, mas adaptar para armazenar múltiplas amostras por caractere (não gerar fonte TTF). Usar OpenCV para detecção de contornos e recorte.

3. **Photo Compositor (Teste C):** Basear-se no `dixonSolutions/WriteUP` para detecção de página via CV + homografia e blend de tinta na perspectiva do papel. Adaptar para uso como biblioteca Python simples (não aplicação web completa).

4. **Efeitos de tinta (Teste A/C):** Basear-se no `ogdaastra/text_to_handwriting` para pressão de caneta, pooling de tinta, blur por caractere e ghosting.

5. **Stack tecnológico:** Python + Pillow + NumPy + OpenCV + fontTools (quando necessário). Sem ML, sem dependências pesadas.

6. **Licença:** Todas as referências são MIT ou similares — compatível com uso livre.

---

## OpenType `rand` e `calt`

- **`rand` (Randomize):** Feature tipográfica OpenType para substituir glifos aleatoriamente. Pode ser usado para alternar entre múltiplas amostras do mesmo caractere.
- **`calt` (Contextual Alternates):** Feature para substituição contextual baseada em caracteres vizinhos.
- **Aplicação:** Útil para futura alternativa tipográfica, mas requer suporte do motor de renderização (Harfbuzz, etc.). Para o protótipo v4.1, a randomização é feita no nível de composição de imagem, não no nível de fonte.

---

## Conclusão

Nenhum projeto existente cobre simultaneamente: (1) renderização por glifo com múltiplas amostras reais, (2) detecção de papel em fotografia, (3) composição de tinta na superfície física, e (4) pipeline simples em Python. O Pisho Studio preencherá essa lacuna integrando as melhores práticas de cada referência.