# Instruções do projeto — Setup Coach Local

## Contexto e objetivo

Leia `planejamento/RESUMO_CURTO.md` e a tarefa SC-XX solicitada; use `rg` e trechos específicos de README/CONTEXTO/VALIDACAO conforme necessário. Preserve todas as demais regras deste arquivo. Esta é a continuação do Setup Coach Local v0.2.0, assistente pessoal para LoL inspirado na proposta de acompanhamento do ABSOL. A implementação e os ativos são próprios. O alvo principal é Windows 10/11 x64.

Converse com Rafael em português brasileiro, de forma direta e prática. Continue a base existente com mudanças focadas. O primeiro marco proposto é validar iniciador Windows, notificações nativas e dados de uma partida real. Os pedidos atuais do usuário têm prioridade sobre estas orientações de projeto.

## Decisões de produto

- Notificações silenciosas ativadas e voz antiga desligada por padrão. Respeite ajustes que o usuário fizer depois; a migração da v0.1 desliga a voz somente uma vez.
- Alertas durante a partida são regras sobre dados disponíveis. A versão atual não captura tela, não interpreta minimapa e não infere posição de inimigos ou decisões estratégicas.
- Ollama é opcional e local, destinado à análise do resumo após a partida. Preserve o bloqueio durante partida real.
- Mantenha interface em PT-BR, identificação explícita do modo demonstração e histórico real separado da simulação.
- Por decisão de Rafael, runas devem permitir edição visual e substituir uma página existente escolhida por ele, com backup antes da escrita; não criar novas páginas nem aplicar automaticamente. Compras usam a build escolhida, ouro atual e inventário próprio, com opções no painel e cartões silenciosos discretos.
- Preserve a identidade visual Setup Pro: azul `#2F80ED`, ciano `#29D3FF`, dourado `#F5B301`, fundo `#0A0D12`, grafite `#252A31` e texto `#F5F7FA`.

## Implementação

- Python com biblioteca padrão; frontend em HTML/CSS/JavaScript sem etapa de build. Siga o estilo dos arquivos existentes e evite dependências sem necessidade demonstrada.
- Mantenha o servidor em loopback, token de sessão, verificações de Host/Origin, CSP e lista permitida de arquivos estáticos.
- Mantenha a consulta ao endpoint local fixo do LoL e a validação TLS com `certs/riotgames.pem`. Corrija causas de falha de conexão sem desativar TLS.
- Preserve gravação atômica, limite do histórico, deduplicação de eventos, baseline ao entrar no meio da partida e limpeza de avisos na pausa/retomada.
- Preserve a estrutura relativa de `runtime/`, `web/`, `certs/`, scripts PowerShell e iniciador. A entrada `..` em `runtime/python314._pth` é deliberada.
- O worker de notificações mantém um processo PowerShell. Preserve fila limitada, expiração, cancelamento e JSON como dados. Mensagem aceita na fila não é prova de banner visível.
- Mantenha CRLF no `INICIAR.bat` e a licença do runtime. Uma mudança apenas de documentação não exige alterar a versão do aplicativo.

## Executar e verificar

**Decisão explícita de Rafael em 23/10/2026:** “Só deixar de usar .dev-data”. O fluxo padrão passa a ser o aplicativo normal, com preferências e histórico em `%LOCALAPPDATA%\SetupCoach`, inclusive ao desenvolver e validar mudanças para seu uso pessoal. Esta decisão substitui a orientação anterior de usar `.dev-data` obrigatoriamente. A Demonstração continua disponível e separada do histórico real.

PowerShell na raiz:

```powershell
.\INICIAR.bat
.\runtime\python.exe -m unittest discover -s tests -v
```

Para iniciar diretamente pelo Python, use `.\runtime\python.exe server.py`, sem `--data-dir`. Só use diretório isolado quando Rafael pedir explicitamente. Preserve `.dev-data/` como legado das validações anteriores; não apague nem importe seu histórico de QA para os dados normais. Preferências já aprovadas podem ser transferidas com backup dos valores anteriores, preservando o histórico real.

Antes de mudanças, prepare cópias restauráveis do código alterado e de `settings.json`/`history.json` do aplicativo normal. Use `.backups/<UTC>/` para separar o snapshot de código, sem dados/logs, da cópia `user-data/` com configurações e histórico. Mantenha esses backups ignorados no versionamento e fora dos pacotes. Registre a cópia realmente criada e como voltar, sem afirmar que um backup ou restauro foi executado antes de verificá-lo.

Mantenha o aplicativo aberto após verificações e ao encerrar uma conversa. Encerre pelo painel ou `Ctrl+C` quando Rafael pedir ou quando uma atualização exigir; nesse caso, preserve os dados e retome o funcionamento. Não encerre automaticamente apenas porque um teste manual terminou.

Os testes unitários continuam usando diretórios temporários e dados de prova isolados, sem gravar partidas falsas, preferências de teste ou histórico de QA nos dados reais. Em Linux, use Python instalado com `--no-voice --no-notifications --no-overlay`; isso permite testar lógica e painel, mas não os canais nativos Windows. O runtime portátil não inclui `pip`/`venv` e a versão atual não precisa deles.

Atualize testes pertinentes quando modificar comportamento. Separe resultados automatizados, simulações e verificações reais do Windows/LoL. Não marque como concluída uma validação que não foi executada. Se precisar que Rafael inicie uma partida ou confirme um banner visível, dê instruções curtas e específicas.

## Entregas

Explique o que mudou, como foi verificado e o que ainda depende do ambiente do usuário. Atualize os documentos de contexto/validação quando houver novas evidências relevantes. Preserve licenças e fontes em `NOTICE.txt`.

Mantenha dados pessoais e tokens de sessão fora dos commits e pacotes. Não distribua `.backups/`, `.dev-data/`, caches ou artefatos de QA junto com o aplicativo. Não afirme aprovação da Riot ou compatibilidade garantida; essa aprovação não foi verificada.

