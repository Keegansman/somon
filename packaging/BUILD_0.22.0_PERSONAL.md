# Registro de compilação pessoal — Setup Coach 0.22.0

**Tipo:** versão estável pessoal para Windows x64; não redistribuir.  
**Versão:** servidor/ProductVersion `0.22.0`; AssemblyVersion/FileVersion `0.22.0.0`.  
**Build:** `LocalPersonalStable`, Inno Setup 6.7.3, WebView2 SDK 1.0.4314.35, runtime Python 3.14 portátil.  
**Data UTC:** `2026-10-28T05:47:02.6400485Z`.

## Artefatos

- Instalador: `dist/local-personal-stable-final/SetupCoach-0.22.0-Pessoal-Windows-x64-Setup.exe`
- Tamanho: **14.245.807 bytes** (13,59 MiB)
- SHA-256: `65025F72A1980BB49B01DAE0028890C3BBF559351C09FC6ED5963FC83511F676`
- Registro da compilação: arquivo `.build.txt` ao lado do instalador.
- Hash do estágio/pacote: `build/stage-0.22.0-stable-personal-final/MANIFEST_SHA256.txt` — **82 arquivos**, SHA-256 `E5AD0559C458C771DB6C8769A9649633EEEA44D0741F6E6D59F85D8778507AB0`.
- Host: `build/stage-0.22.0-stable-personal-final/desktop/SetupCoach.exe`, FileVersion `0.22.0.0` e ProductVersion `0.22.0`.
- Assinatura do instalador: **NotSigned**. O bootstrapper WebView2 incluído teve assinatura Microsoft válida verificada pelo build.

## Identidade, dados e preservação

A instalação pessoal usa AppId Inno `{F7B32957-7D3D-41E5-9D90-220000000022}`, nome `Setup Coach 0.22.0 (Pessoal)`, Menu Iniciar com esse nome e destino `%LOCALAPPDATA%\Programs\SetupCoach-0.22.0`. O host usa dados persistentes em `%LOCALAPPDATA%\SetupCoach-0.22.0`. As instalações `0.21.13.0` e `0.22.0 RC1` mantêm pastas, identidades e dados próprios.

O pacote inclui Python, SQLite, `history_store.py`, host WinForms/WebView2, loader/assemblies WebView2, changelog, recursos gráficos e módulos de overlay, sem `--no-overlay`. A opção de atalho da Área de Trabalho permanece desmarcada; não há autostart. O desinstalador mantém a pasta de dados.

## Validação executada

- Suíte completa: **837 aprovados, 0 falhas, 1 ignorado**. O teste ignorado exige Developer Mode/privilégio para criar symlink.
- Testes direcionados finais: smoke test do pacote, política, migração SQLite e upgrade isolado JSON→SQLite: **14 aprovados**.
- `packaging/test-desktop.ps1`: **72 contratos nativos aprovados**.
- `packaging/test-release-policy.ps1`: confirmou que `ThirdPartyRelease` continua bloqueado pelo estado de política atual.
- `packaging/test-installer-lifecycle.ps1`: instalação fixture `0.21.99`, upgrade pelo instalador estável exato, reinstalação e desinstalação em pasta temporária. Sentinelas fictícias de settings/histórico foram comparadas por SHA-256 e preservadas.
- Manifesto do estágio verificado contra todos os 82 arquivos, sem divergências.
- Backups de código e dados: `.backups/20261028T053956Z/`. Os hashes de settings/histórico da instalação principal e settings/SQLite da RC1 coincidem com essas cópias.
- O instalador não foi executado no perfil real. As versões `0.21.13.0` e `0.22.0 RC1` continuam instaladas; o registro e a pasta de dados `0.22.0` continuam ausentes.

## Política e limite da validação

O canal local pessoal não altera `RELEASE_POLICY.json`. O gate de distribuição a terceiros permanece bloqueado; não se afirma aprovação Riot. O instalador não está assinado. A validação visual de instalação estável foi transferida da RC1 aprovada pelo usuário (oito verificações manuais); a instalação v0.22.0 foi exercitada somente em diretório temporário e não foi aberta no perfil real.
