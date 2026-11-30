# Empacotamento Windows — Setup Coach Local 1.0.0

O artefato padrão usa AppId `C7391640-1DB0-4D85-A7EA-5C25C6430FA4`, instala em `%LOCALAPPDATA%\Programs\SetupCoach` e mantém preferências, contas e histórico em `%LOCALAPPDATA%\SetupCoach`.

## 1. Montar o pacote portátil

Na raiz do projeto:

```powershell
.\runtime\python.exe -B packaging/build_portable.py --smoke
```

Saídas: `dist/SetupCoach-Local/` e `dist/SetupCoach-Local.zip`. O script compila o host atual e copia somente arquivos de produção permitidos: runtime, licenças, certificado, interface, módulos e dados públicos ativos. Inclui o README e o CHANGELOG atuais. Verifica também os imports locais para evitar dependências ausentes.

As saídas existentes não são sobrescritas ou apagadas. Mova a distribuição anterior para um backup antes de repetir. Não inclua dados pessoais no estágio nem use a raiz inteira do projeto como fonte do instalador.

Para auditar novamente e repetir o primeiro acesso:

```powershell
.\runtime\python.exe -B packaging/build_portable.py --audit-only --smoke
$env:SETUPCOACH_PORTABLE_STAGE = (Resolve-Path dist/SetupCoach-Local).Path
.\runtime\python.exe -B -m unittest discover -s tests -p test_portable_release_d085146.py -v
Remove-Item Env:SETUPCOACH_PORTABLE_STAGE
```

O smoke executa o Python do pacote em loopback/porta livre e `--data-dir` temporário, com voz, notificações e overlay desativados somente nessa instância. Confirma sessão, versão, LCU, patch, estáticos e catálogo editorial e remove os dados temporários ao encerrar. Um LCU aberto pode detectar a conta antes da primeira leitura; o teste aceita apenas a identidade correspondente, sem registrá-la nos resultados.

## 2. Compilar o instalador padrão

Ferramentas locais: Inno Setup em `build/tools/inno/ISCC.exe`, bootstrapper Microsoft em `build/tools/MicrosoftEdgeWebview2Setup.exe`, compilador C# do .NET Framework e DLLs/licenças WebView2 usadas pelo host. O build portátil não exige Inno Setup.

```powershell
$stage = (Resolve-Path dist/SetupCoach-Local).Path
$bootstrap = (Resolve-Path build/tools/MicrosoftEdgeWebview2Setup.exe).Path
.\build\tools\inno\ISCC.exe "/DStageDir=$stage" "/DBootstrapper=$bootstrap" packaging/SetupCoach.iss
```

O `.iss` define por padrão versão **1.0.0**, FileVersion **1.0.0.0** e arquivo **SetupCoach-1.0.0-Windows-x64-Setup.exe**, sem defines de canal pessoal. Verifique a assinatura Microsoft do bootstrapper antes de compilar e registre os hashes do ZIP e do instalador. O manifesto do estágio verifica integridade; não é uma assinatura de origem.

A compilação não instala o aplicativo. O instalador exige Windows 10/11 x64 e .NET Framework 4.6.2+; verifica WebView2 Evergreen e pode executar o bootstrapper Microsoft quando ausente. Esse passo exige internet. O executável do projeto não tem assinatura digital.

## Atualização e canais antigos

Encerre pelo painel ou pela bandeja antes de instalar ou remover. O instalador usa mutex e trava do backend e não força encerramento. O X pode apenas recolher a janela. Não existe autostart e o atalho de desktop é opcional, desmarcado inicialmente.

Uma instalação com o mesmo AppId padrão será atualizada. Canais pessoais anteriores têm identidades distintas: RC1 em `SetupCoach-RC1` e estável pessoal em `SetupCoach-0.22.0`. Seus AppIds e pastas são mantidos por compatibilidade e não são renomeados ao mudar a versão do aplicativo. Não há migração automática dessas pastas para o canal padrão.

`build.ps1` conserva as opções e identidades dos canais pessoais históricos. Para a montagem limpa atual, use `build_portable.py` e o comando Inno acima. Os registros `RC1_VALIDATION.md` e `BUILD_0.22.0_PERSONAL.md` documentam artefatos anteriores; não são instruções de versão corrente.

## Contratos e privacidade

```powershell
.\packaging\test-desktop.ps1
.\runtime\python.exe -m unittest discover -s tests -v
```

Os contratos nativos compilam em pasta temporária. O harness antigo `test-installer-lifecycle.ps1` está vinculado ao AppId pessoal estável; não o use para instalar o canal padrão sobre a conta real. A execução manual do instalador é uma etapa separada da compilação e dos contratos.

`dist/`, `.backups/`, caches, testes, configurações, históricos, logs e tokens não devem entrar no payload. Não copie `BUILD_CHANNEL.txt` de uma instalação pessoal para a distribuição padrão. As fontes e licenças estão em `NOTICE.txt`, no runtime e em `desktop/licenses/`.

O projeto é independente da Riot. O gate formal de `RELEASE_POLICY.json` e a checagem do canal `ThirdPartyRelease` em `build.ps1` continuam inalterados. A preparação local de um artefato não afirma aprovação, registro ou conformidade da Riot.
