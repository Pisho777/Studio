# Guia Oficial Pisho Studio para Hermes (Automação & Lote)

Use este guia quando precisar gerar **listas de exercícios, resumos, tabelas e equações manuscritas** para o **Pisho Studio** de forma rápida, padronizada e sem erros de JSON.

> **Regra de ouro:** **NÃO** gere JSON AST bruto manualmente (`{"kind": "fraction", ...}`).  
> Em vez disso, gere um arquivo **`.txt` simples** seguindo a sintaxe abaixo e converta/valide automaticamente usando a CLI do Pisho Studio (`PishoStudio.exe` ou `python -m pishostudio_app.main`).

---

## 1. Fluxo Completo para o Hermes

1. Escrever o conteúdo em texto estruturado (`exercicio.txt`, UTF-8).
2. Converter `.txt` → `.pisho` (opcionalmente já gerando PDF/PNG):
   ```powershell
   PishoStudio.exe --build exercicio.txt -o exercicio.pisho --paper caderno_universitario --pdf
   ```
   Ou em lote (`*.txt`):
   ```powershell
   PishoStudio.exe --build listas\*.txt -o saida_pisho\ --paper caderno_universitario --pdf saida_pdfs\
   ```
3. Validar antes de entregar ao usuário:
   ```powershell
   PishoStudio.exe --validate exercicio.pisho
   # Ou usando o script auxiliar:
   python scripts/hermes_validate.py exercicio.pisho --json
   ```
4. Exportar sob demanda:
   ```powershell
   PishoStudio.exe --export-pdf exercicio.pisho -o exercicio.pdf
   PishoStudio.exe --export-png exercicio.pisho -o paginas_png\ --dpi 300
   ```

---

## 2. Sintaxe Oficial do Arquivo `.txt`

### A. Expressões Matemáticas
O parser unificado converte automaticamente matemática em texto misto (inclusive após `a)`, `b)`, `1.2)`):

- **Frações verticais:**
  - Simples: `1/2`, `x/3`, `6x/36`, `x^2/5`
  - Compostas: `(10+6)/4`, `(-b ± √(b^2 - 4ac))/(2a)`, `(8^2 × 16^-3 × 4^6)/(2^3 × 4 × 16^-1)`
  - *Dica:* Se o numerador ou denominador tiver soma/subtração/produto implícito, **envolva em parênteses**: `(a+b)/(2a)` em vez de `a+b/2a`.
  - Datas como `29/11/2026` continuam texto normal.
- **Potências e expoentes:**
  - `x^2`, `(x - 3)^2`, `16^-3`, `a^(n+1)`, `2^(x+1)`
- **Raízes (vínculo estendido automático):**
  - `√9`, `√(49)`, `√(b^2 - 4ac)`, `∛27`, `∛(x^2 + 1)`
  - Também aceita `sqrt(x+1)` e LaTeX básico como `\frac{a}{b}`, `\sqrt{x}` ao importar `.txt` ou usar `--build`.
- **Operadores e variáveis com linha:**
  - `×`, `÷`, `±`, `≠`, `≤`, `≥`, `Δ`, `=`, `+`, `-`
  - Variáveis derivadas/raízes: `x' = (10+6)/4`, `x'' = (10-6)/4`

### B. Tabelas Manuscritas (com riscos reais em tinta)
Sempre envolva tabelas explícitas em blocos `=== TABELA ===`:

```text
=== TABELA: Tabela de valores: ===
x	y
-3	-17
-2	-9
-1	-3
0	1
1/4	1.68
1	3
=== FIM TABELA ===
```

- Separe colunas com **`TAB` (`\t`)** ou **`|`**.
- Você pode colocar frações, potências e raízes dentro das células (ex.: `1/4`).
- Nota: na importação `.txt` / `--build`, linhas consecutivas com `\t` ou `|` também são detectadas como tabela automaticamente, mas preferir `=== TABELA ===` torna o documento 100% previsível.

### C. Colunas Modulares e Partes da Página
Use colunas quando houver contas curtas, resoluções paralelas ou tabela + desenvolvimento lado a lado:

```text
=== COLUNAS (cols=2 | divisoria=sim) ===
a) x^2 - 9 = 0
x^2 = 9
x = ±√9
x = ±3

--- PRÓXIMA COLUNA ---

=== TABELA: Tabela de valores: ===
x	y
-2	-5
0	-9
2	-5
=== FIM TABELA ===
=== FIM COLUNAS ===
```

Opções aceitas em `=== COLUNAS (...) ===`:
- `cols=1` até `cols=4`
- `regiao=...`:
  - `full` (0%–100%, padrão)
  - `left_half` (0%–48%) / `right_half` (52%–100%)
  - `center` (18%–82%)
  - `left_two_thirds` (0%–65%) / `right_third` (68%–100%)
  - `third_left` / `third_center` / `third_right`
  - `faixa=0.10-0.90` (personalizado)
- `divisoria=sim` (desenha traço vertical manuscrito entre as colunas)
- `manual=sim` (exige `--- PRÓXIMA COLUNA ---`; sem `manual=sim`, divide automaticamente blocos separados por linha em branco).

### D. Quebra de Página Manual
```text
=== QUEBRA DE PÁGINA ===
```

---

## 3. Regras de Ouro para Economia de Papel e Qualidade Visual

1. **Evite linhas em branco em excesso:** nunca coloque 2 ou 3 linhas vazias seguidas entre passos da mesma conta (`blank_line` desperdiça pauta). Use no máximo 1 linha em branco entre exercícios distintos.
2. **Prefira `cols=2` (ou `cols=3`) para contas curtas:** não deixe 15 equações curtas empilhadas numa única coluna à esquerda enquanto metade da folha fica vazia.
3. **Respeite o cabeçalho do modelo de folha:**
   - `--paper agenda`: 210×297 mm, 21 pautas úteis por página (escrita maior).
   - `--paper caderno_universitario`: 200×275 mm, 30 pautas de 8 mm por página (cabe mais exercícios por página).

---

## 4. Glifos Manuscritos Disponíveis (161 caracteres reais)

A biblioteca real atual (`GlyphStore`) possui **sem fallback TTF**:
- **Letras:** `A–Z`, `a–z`
- **Acentuação PT-BR:** `À Á Â Ã Ç È É Ê Ì Í Î Ò Ó Ô Õ Ù Ú Û`, `à á â ã ç è é ê ì í î ò ó ô õ ù ú û`
- **Números:** `0–9` e ordinais/sobrescritos `¹ ² ³ ⁰ ⁴ ⁵ ⁶ ⁷ ⁸ ⁹ ⁺ ⁻ ª º °`
- **Matemática e símbolos disponíveis:** `+ - − * × ÷ / = ± ≠ ≤ ≥ < > √ ∛ Δ ^ ( ) [ ] { } | ─ │ ← ↑ → ↓`
- **Pontuação:** `. , : ; ! ? ' " “ ” ´ ¨ ~ # % & @ \ ¬ ‴`

> **Atenção:** Evite usar caracteres ausentes da biblioteca real (como `≈`, `∩`, `∪`, `∜`, `∈`), pois ativarão o fallback para fonte TTF (`Pisho_Merged.ttf`) — e o `--validate` emitirá aviso indicando exatamente em qual página isso ocorreu. Para consultar a lista viva a qualquer momento, execute:
> ```powershell
> PishoStudio.exe --list-glyphs
> ```
