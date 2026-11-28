# Pisho Studio — Relatório de Publicação no GitHub e Sistema de Atualização

## 1. Repositório e Publicação

- **URL oficial:** `https://github.com/Pisho777/Studio` (`https://github.com/Pisho777/Studio.git`)
- **Branch principal:** `main`
- **Commit inicial:** `6a08d7090298aa5b803a71b515afd8599661b98e` (`273` arquivos versionados, excluindo `.venv/`, `dist/`, `build/`, `archive/`, `logs/`, `temp/`, caches e saídas transitórias via `.gitignore`)
- **Ativos oficiais versionados:** `assets/fonts/Pisho_Merged.ttf` (SHA-256 `012123d193c6983b73a271b5eec4fdc14b15490c7161a111857f719467410651`), `glyph_library/input/Organizados/` (163 PNGs + `manifest.json` + `index.json`), `output/phase3_3_paper_variants/D_recycled_fibers.png`, `output/phase3_5_2_baseline_calibration/baseline_positions.json`, `assets/icon.ico`, `PishoStudio.spec` e `installer/pishostudio.iss`.
- **Release estável publicada:** `v1.0.0` (gerada automaticamente pelo GitHub Actions run `46171018974` em 5m28s no runner `windows-latest`, com `PishoStudio_Setup.exe` de `88.254.405` bytes e `PishoStudio_Setup.exe.sha256`).

---

## 2. Estratégia de Versionamento

- **Fonte única da verdade (SSOT):** `pishostudio_app/version.py` (`APP_VERSION = "1.0.0"`, `SemVer`, `parse_semver`, `compare_semver`, `is_newer_version`, `get_installed_version()`).
- **Zero dependência de Qt** em `pishostudio_app/version.py`.
- **Sincronização:** o `installer/pishostudio.iss` recebe `/DMyAppVersion=<versao>` (com fallback `#ifndef MyAppVersion`), o workflow `.github/workflows/release.yml` valida que a tag `vMAJOR.MINOR.PATCH` coincide exatamente com `get_installed_version()`, e a interface exibe a versão em **Ajuda → Sobre o Pisho Studio**.

---

## 3. Arquitetura do Atualizador e Integridade

- **Serviço:** `pishostudio_app/services/updater_service.py` (`UpdaterService`, `QThreadPool`) + diálogos em `pishostudio_app/ui/update_dialog.py` (`UpdateDialog`, `AboutDialog`) + preferências em `pishostudio_app/services/settings_service.py` (`auto_check_updates`, `update_check_interval_hours = 24`, `last_update_check_iso`).
- **Endpoint oficial:** `https://api.github.com/repos/Pisho777/Studio/releases/latest` (canal estável; `draft` e `prerelease` são ignorados; nunca usa código da branch `main`).
- **Segurança e proteções implementadas:**
  - Validação de URL HTTPS e hosts oficiais do GitHub (`github.com`, `objects.githubusercontent.com`, `release-assets.githubusercontent.com`).
  - Rejeição automática se o release não tiver `PishoStudio_Setup.exe`, se o checksum `.sha256` estiver ausente ou divergir, se o tamanho divergir do declarado ou se o arquivo não possuir assinatura PE (`MZ`).
  - Hook preparatório para assinatura Authenticode (`verify_authenticode_ready`).
  - Bloqueio de duas atualizações simultâneas, bloqueio enquanto houver salvamento/exportação em andamento (`_is_saving_or_exporting`), e funcionamento normal offline caso o GitHub esteja indisponível.
  - Instalação assistida **somente mediante autorização explícita do usuário**, via script externo destacado (`pisho_updater_<pid>.ps1`) que aguarda o encerramento do aplicativo (`WaitForExit`), executa o `PishoStudio_Setup.exe /SP- /SILENT /NORESTART` (com `/CURRENTUSER` fora de `Program Files`), grava logs em `%APPDATA%\PishoStudio\logs\updater.log` e preserva documentos `.pisho`, preferências e bibliotecas externas.

---

## 4. Workflow do GitHub Actions e Compilação

- **Workflow:** `.github/workflows/release.yml`, acionado por tags `vMAJOR.MINOR.PATCH` com permissão mínima `contents: write`.
- **Pipeline validado (`run 46171018974`):** checkout (`actions/checkout@v4`) → Python 3.13 (`actions/setup-python@v5`) → `pip install -r requirements.txt pyinstaller` → `pytest -v` (`QT_QPA_PLATFORM=offscreen`) → validação tag vs `version.py` → `pyinstaller PishoStudio.spec` → `PishoStudio.exe --smoke-test` → `choco install innosetup` → `ISCC.exe /DMyAppVersion=...` → `.sha256` → `softprops/action-gh-release@v2`.

---

## 5. Testes Executados e Validação Entre Duas Versões

- **Suíte `pytest` completa:** **`43 passed`** (incluindo `test_stage7_version_and_updater.py` cobrindo SemVer, canal estável/prerelease/draft, erros HTTP/JSON/conexão, download local HTTP, SHA-256 inválido, arquivo não-PE, download incompleto, cancelamento, intervalo de cache, script externo e diálogos).
- **Validação real de transição `1.0.0 -> 1.0.1`:**
  - Instalação limpa da Release `v1.0.0` obtida do GitHub (`V100_INSTALL_EXIT=0`, `V100_SMOKE_EXIT=0`) com criação de documento `.pisho` e preferência `theme='dark'`.
  - Publicação temporária de Release `v1.0.1`, detecção via `gh api repos/Pisho777/Studio/releases/latest` + `parse_github_release_payload`, download de `PishoStudio_Setup.exe` + verificação SHA-256 (`8dd9dfc86191db40705bd936ce42ab1b226cd099e98d25e89e15b6389f4a142e`).
  - Atualização sobre a instalação `1.0.0` existente (`UPGRADE_INSTALL_EXIT=0`), `V101_SMOKE_EXIT=0`, inicialização GUI estável (`UPGRADED_GUI_ALIVE_AFTER_4S=True`), preservação integral do documento `.pisho` e das preferências (`USER_DATA_AND_PREFS_PRESERVED=True`), seguida de remoção da Release temporária `v1.0.1` e desinstalação limpa (`UNINSTALL_EXIT=0`).

---

## 6. Limitação Identificada

- **Repositório privado:** por decisão explícita de manter `https://github.com/Pisho777/Studio` como **privado**, consultas HTTP sem autenticação ao endpoint `https://api.github.com/repos/Pisho777/Studio/releases/latest` retornam `HTTP 404` (comportamento padrão do GitHub para repositórios privados), sendo tratado graciosamente pelo aplicativo sem prejudicar o uso offline. Para que usuários finais sem conta/token recebam atualizações diretamente pelo app, basta alternar a visibilidade do repositório (ou de um repositório de distribuição dedicado) para **público**.

---

## 7. Procedimento para Publicar Futuras Versões

1. Atualizar `APP_VERSION` em `pishostudio_app/version.py` (ex.: `"1.0.1"` ou `"1.1.0"`) e registrar as novidades em `CHANGELOG.md`.
2. Validar localmente com `$env:QT_QPA_PLATFORM="offscreen"; .\.venv\Scripts\python.exe -m pytest -v`.
3. Fazer commit na branch `main`, criar a tag `git tag -a v1.0.1 -m "Pisho Studio v1.0.1"` e enviar `git push origin main --tags`.
4. Acompanhar o workflow `.github/workflows/release.yml` no GitHub Actions, que gerará e anexará automaticamente `PishoStudio_Setup.exe` e `PishoStudio_Setup.exe.sha256` ao novo Release.
