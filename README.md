# Pisho Studio

**Pisho Studio** é um editor de documentos desktop para Windows que transforma texto comum e expressões matemáticas em páginas manuscritas realistas em tempo real, utilizando os glifos reais da biblioteca Pisho.

## Principais Recursos

- **Edição e Preview Lado a Lado:** editor familiar com realce matemático à esquerda e visualização manuscrita em tempo real à direita (temas Claro e Escuro).
- **Modelos de Papel:**
  - **Agenda** (`210 × 297 mm` @ `300 DPI`, 23 pautas oficiais, papel branco-quente limpo).
  - **Caderno Universitário** (`200 × 275 mm` @ `300 DPI`, 30 pautas de 8 mm, margem vertical de 20 mm, offset branco).
- **Matemática Estruturada e Recursiva:** frações verticais (`1/2`, `(a+b)/(c+d)`), potências (`x^2`, `(a-b)^3`), raízes (`√49`, `√(1/2 + x^2)`) e operadores com espaçamento vertical dinâmico.
- **Quebra Silábica em Português Brasileiro (`pt_BR`):** hifenização automática baseada na largura real dos glifos via `pyphen`.
- **Exportação:** PNG de alta resolução (`300 DPI`) e PDF multipágina respeitando as dimensões físicas do modelo selecionado, além de lente opcional OpenCV Fisheye.
- **Persistência `.pisho` e Recuperação:** formato `.pisho` v2 com salvamento automático e recuperação após fechamento inesperado.
- **Atualizador Integrado:** verificação segura de novas versões estáveis via GitHub Releases (`Pisho777/Studio`) com validação SHA-256 e atualização assistida com consentimento explícito do usuário.

---

## Requisitos

- Windows 10 / 11 (64 bits) para o instalador distribuído (`PishoStudio_Setup.exe`), sem necessidade de Python instalado.
- Para desenvolvimento:
  - Python `3.11+` (validado em `3.14.8`)
  - Dependências em `requirements.txt` (`PySide6`, `pillow`, `numpy`, `opencv-python`, `fonttools`, `fpdf2`, `pyphen`, `pytest`)
  - `pyinstaller` (para gerar o executável) e **Inno Setup 6** (`ISCC.exe`, para gerar o instalador)

---

## Desenvolvimento Local

```powershell
# 1. Criar e ativar ambiente virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependências
pip install -r requirements.txt

# 3. Executar o aplicativo
python -m pishostudio_app.main

# 4. Executar smoke test CLI
python -m pishostudio_app.main --smoke-test
```

## Testes Automatizados

```powershell
$env:QT_QPA_PLATFORM = "offscreen"
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Compilação e Geração do Instalador

```powershell
# 1. Instalar PyInstaller (se ainda não instalado)
.\.venv\Scripts\python.exe -m pip install pyinstaller

# 2. Gerar executável portátil (dist\PishoStudio\PishoStudio.exe)
.\.venv\Scripts\pyinstaller.exe PishoStudio.spec --clean --noconfirm

# 3. Compilar instalador Windows (dist\installer\PishoStudio_Setup.exe)
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" "installer\pishostudio.iss"
```

---

## Publicação de Versões (Releases)

1. Atualize `APP_VERSION` em `pishostudio_app/version.py` (formato `MAJOR.MINOR.PATCH`) e registre as mudanças em `CHANGELOG.md`.
2. Faça commit das alterações na branch `main`.
3. Crie e envie a tag correspondente:
   ```powershell
   git tag v1.0.1
   git push origin main --tags
   ```
4. O workflow `.github/workflows/release.yml` executará os testes, compilará o executável e o instalador, calculará `PishoStudio_Setup.exe.sha256` e publicará o GitHub Release automaticamente.

---

## Como Funciona o Atualizador

- O Pisho Studio consulta exclusivamente o endpoint oficial `https://api.github.com/repos/Pisho777/Studio/releases/latest` (ignorando `draft` e `prerelease`).
- A verificação automática na inicialização é opcional, não bloqueante e apenas notifica caso exista versão superior à instalada (comparação SemVer).
- Ao autorizar a atualização em **Ajuda → Verificar atualizações...**, o aplicativo baixa `PishoStudio_Setup.exe` e `PishoStudio_Setup.exe.sha256`, valida o tamanho e o hash SHA-256 e só então solicita o encerramento para executar o instalador oficial sobre a instalação existente, preservando documentos `.pisho`, preferências e bibliotecas externas.
