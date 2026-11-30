# Setup Coach 0.22.0 RC1 — validação local

**Canal:** LocalPersonal (build de validação pessoal; não redistribuir).  
**Fonte:** `server.py` 0.22.0 RC1; host WinForms `FileVersion 0.22.0.1`, `ProductVersion 0.22.0 RC1`.  
**Instalações detectadas:** 0.21.13.0 em `%LOCALAPPDATA%\Programs\SetupCoach` e RC1 em `%LOCALAPPDATA%\Programs\SetupCoach-RC1`. O usuário confirmou que a RC1 passou nas oito verificações manuais: instalação, abertura, interface, histórico, builds, runas e overlay em partida de treino. Ambas foram preservadas durante a preparação da v0.22.0 estável.

## Artefatos

- Instalador: `dist/local-personal-isolated-build5/SetupCoach-0.22.0-RC1-Pessoal-Windows-x64-Setup.exe`
- Instalação pessoal lado a lado: identidade Inno exclusiva e destino padrão `%LOCALAPPDATA%\Programs\SetupCoach-RC1`; não substitui a instalação principal em `%LOCALAPPDATA%\Programs\SetupCoach`.
- Host desktop: `build/stage-0.22.0-rc1-personal-isolated-build5/desktop/SetupCoach.exe`
- SHA-256 do instalador: `E4CE836E104D275A365BE906652F92737E57256B2318A90D6327B72C90A69B25`
- Tamanho do instalador: **14.239.513 bytes** (13,58 MiB)
- Assinatura do instalador: **NotSigned**. Bootstrapper WebView2 incluído e assinatura Microsoft validada pelo build.
- Estágio: `build/stage-0.22.0-rc1-personal-isolated-build5`; manifesto SHA-256 verificou **81 arquivos**.

O pacote contém o host WebView2, SDK assemblies/loader, launcher, Python portátil (incluindo `pythonw.exe`), SQLite (`history_store.py`, `_sqlite3.pyd`, `sqlite3.dll`), módulos overlay e recursos web. Não leva settings, histórico, banco SQLite, caches, dados de usuário, backups ou tokens. O launcher do pacote não recebe `--no-overlay`. O canal pessoal usa dados isolados em `%LOCALAPPDATA%\SetupCoach-RC1`; o canal normal permanece em `%LOCALAPPDATA%\SetupCoach`. O instalador cria Menu Iniciar, oferece atalho opcional desmarcado, não cria autostart e não remove a pasta de dados ao desinstalar.

## Verificações

- `packaging/test-desktop.ps1`: **72 contratos nativos aprovados**.
- Python direcionado (política, migração SQLite, upgrade isolado e versão): **13 aprovados, 0 falhas**; testes de empacotamento/gate separados: **5 aprovados**.
- `tests.test_packaged_runtime`: iniciou o backend do estágio em pasta temporária, confirmou `/api/session` v0.22.0 RC1, solicitou encerramento e verificou saída normal; sem abrir o browser, sem conectar ao jogo e sem `--no-overlay`.
- `tests.test_packaging_policy`: **5 aprovados**, cobrindo canal local, gate, identidade/pasta separadas e isolamento de dados.
- O build Inno 6.7.3 foi concluído com identidade exclusiva do canal pessoal (`70FC2A93-EE75-46ED-8C75-220000000001`) e destino padrão `SetupCoach-RC1`; não executamos o instalador.
- Suíte completa final: **837 aprovados, 0 falhas, 1 ignorado**. O ignorado exige Developer Mode/privilégio para criar symlink no Windows.
- A instalação v0.21.13.0 e a RC1 permaneceram instaladas. A RC1 usa `%LOCALAPPDATA%\SetupCoach-RC1`; os dados da versão principal permanecem em `%LOCALAPPDATA%\SetupCoach`.
- `RELEASE_POLICY.json` permanece com ambas as aprovações falsas. O build padrão `ThirdPartyRelease` foi executado como verificação e recusado pelo gate. `LocalPersonal` é limitado a versões RC, grava `BUILD_CHANNEL.txt` e não altera o gate.

## Validação da v0.22.0 estável pessoal

A candidata estável foi instalada, atualizada de uma fixture `0.21.99`, reinstalada e desinstalada em uma pasta temporária usando o instalador estável exato. O teste preservou sentinelas fictícias de settings/histórico por SHA-256. O diretório pessoal real da versão estável não foi criado nem migrado. Consulte `BUILD_0.22.0_PERSONAL.md` para os artefatos e resultados.

**Conclusão:** a RC1 foi validada manualmente pelo usuário e serviu de base à promoção pessoal v0.22.0. A versão estável pessoal não é autorizada para terceiros: o gate SC-07 segue bloqueado e o EXE não é assinado. Os hashes de settings/histórico da instalação principal e settings/SQLite da RC1 coincidem com o backup desta rodada; não houve alteração das instalações ou dados existentes.
