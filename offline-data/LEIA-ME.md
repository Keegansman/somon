# Base offline de builds

O pacote selecionado por `current.txt` é lido na inicialização, sem rede. Os arquivos antigos podem permanecer nesta pasta; trocar o nome em `current.txt` seleciona outro pacote na próxima inicialização. Não sobrescreva um arquivo existente.

O pacote inicial foi extraído do cache OP.GG existente. A fonte não declarou o patch das builds: `source_trend_version` identifica a tendência informada pela fonte e não comprova o patch das builds. Runas e itens são listas independentes e não indicam combinações. O pacote não contém confrontos comprovados.

Para gerar outro pacote local, use `runtime/python.exe -B tools/export_offline_builds.py <diretório-build-cache> <novo-arquivo.json> --trend <versão>`. A opção `--patch` somente inclui entradas cujo patch declarado pela fonte corresponde exatamente ao valor informado; não informe um patch deduzido. Verifique fonte e conteúdo antes de alterar `current.txt`. O gerador não consulta a rede e não altera o cache original.

O formato reserva uma lista `matchups` com campeão, adversário, função, modo, resultado, amostra, taxa, origem, URL e patch. O validador verifica formato, não comprova a veracidade da fonte. O cliente local informa a versão do jogo durante o draft; dados só passam pelo filtro se a versão e o patch forem válidos e compatíveis. A lista de fontes autorizadas em `server.py` permanece vazia: nenhuma fonte de confrontos está liberada para apresentação real.

RB-M08B.2: o exportador também aceita `--matchups-json <arquivo>` com uma lista previamente normalizada. A prova consultou somente três campeões e fica em `.work/rb-m08b2/`, sem alterar `current.txt`. A resposta não declarou patch dos confrontos; `source_trend_version` não substitui essa informação. O pacote de prova não está autorizado para redistribuição. Consulte `planejamento/RB-M08B2_RESULTADOS.md` antes de ampliar a coleta ou distribuir dados OP.GG.

## Condições a esclarecer com OP.GG

- **Uso pessoal:** se o MCP e suas estatísticas de confrontos podem ser usados no Companion durante a seleção, com qual atribuição e quais limites de consulta.
- **Armazenamento:** se é permitido manter respostas ou estatísticas derivadas offline, por quanto tempo e quais atualizações ou exclusões são exigidas; confirmar como identificar o patch específico dos confrontos.
- **Poucos testadores:** se é permitido entregar o aplicativo ou um pacote com esses dados a testadores, inclusive gratuitamente, e sob quais licença, atribuição, duração e restrições. Uma autorização para uso pessoal não deve ser presumida como autorização de distribuição.

Os [termos](https://op.gg/lol/policies/agreement) e a [central de ajuda](https://help.op.gg/hc/en-us/articles/31091405109401-Can-I-use-OP.GG-data) apresentam orientações diferentes sobre coleta. Pedir esclarecimento por escrito, registrar a autorização e rever também as políticas Riot antes de autorizar uma fonte ou ativar estatísticas. O pacote de prova não cumpre a condição de patch confirmado.

## Lotes estatísticos educativos D08.3

O importador local `matchup_stats.py` usa uma pasta separada chamada `matchup-stats` dentro do diretório de dados da instância em uso. Para o atalho de desenvolvimento padrão, use `%LOCALAPPDATA%\SetupCoach\matchup-stats`. O pacote gerado e o cadastro preenchido de fontes ficam nessa pasta privada. O arquivo [matchup-sources.json](matchup-sources.json) desta pasta do projeto é apenas um modelo vazio.

### Cadastro de fontes

Na pasta privada, crie `matchup-sources.json` no formato `{"schema":1,"sources":{}}`. Para cada fonte com autorização comprovada para consulta educativa local, adicione uma entrada em `sources`, indexada por `source_id`, com os campos abaixo.

| Campo | Valor |
|---|---|
| `name`, `url` | Nome da fonte e URL HTTPS da procedência |
| `permission` | `educational` |
| `authorization` | Identificador do registro da autorização, sem credenciais |
| `revisions` | Lista das revisões da fonte efetivamente autorizadas |
| `valid_until` | Data inclusiva em UTC no formato `AAAA-MM-DD` |

A presença de uma entrada é uma declaração local de autorização. O importador valida essa declaração e a revisão referenciada, sem verificar o contrato de licença ou buscar dados na rede.

### Formato do lote

Use JSON UTF-8 com `{"schema":1,"records":[...]}` ou CSV UTF-8 com os mesmos nomes de campo no cabeçalho. A direção é sempre do candidato para o adversário.

| Campos | Contrato |
|---|---|
| `champion_id`, `opponent_id` | IDs distintos do catálogo local |
| `role`, `opponent_role`, `mode` | Em `RIFT`, use `TOP`, `JUNGLE`, `MID`, `ADC` ou `SUPPORT` em ambos os lados. Em `ARAM`, ambas as funções são `ARAM`. |
| `queue`, `patch`, `region`, `tier` | ID inteiro da fila, patch exato do lote, código de região em maiúsculas e recorte declarado pela fonte, como `all` |
| `wins`, `games` | Contagens inteiras elegíveis. Mínimo de 100 partidas e vitórias entre zero e o total. A taxa é calculada na consulta. |
| `source_id`, `source_revision`, `valid_until`, `publication` | Fonte e revisão cadastradas, data inclusiva em UTC e publicação `educational` |
| `reference_wins`, `reference_games` | Par opcional com contagens de uma referência independente e comparável no mesmo recorte. Mínimo de 100 partidas. |

A chave combina os dois campeões, as duas funções, modo, fila, patch, região e classificação. Duplicatas no mesmo lote ou em outro lote ativo não somam amostras. O relatório contém contagens por motivo e exemplos com o número do registro. O pacote comporta até 50.000 registros e 24 MB.

Com uma fonte e revisão autorizadas já registradas, valide o lote na raiz do projeto.

```powershell
$catalogo = Join-Path $env:LOCALAPPDATA 'SetupCoach\matchup-stats'
.\runtime\python.exe -B matchup_stats.py '.\lote-autorizado.json' --catalog-dir $catalogo --batch lote-br --revision 1 --patch 26.22
```

Após revisar o relatório, repita com `--apply`. Sem esse argumento, a validação não grava. O mesmo nome de lote com revisão maior substitui seus registros pelos aceitos da nova revisão. Uma revisão sem registros aceitos preserva o lote anterior. O Companion lê o pacote e as permissões ao iniciar.

Na consulta manual, o ranking usa o limite inferior de Wilson a 95% para reduzir o efeito de amostras pequenas. Quando todos os candidatos elegíveis têm referência, a ordenação usa a diferença entre o limite inferior do candidato e o superior da referência. Isso é um critério conservador de ordenação, e não um intervalo estatístico da diferença. A taxa absoluta, o intervalo e a diferença observada ficam identificados separadamente. São exibidos até três candidatos do recorte exato.

Em **Guias de matchups**, use **Consultar estatísticas** para consultar os lotes privados. Para adicionar uma nota, selecione o par no formulário de confronto, clique em **Consultar** e use **Meu caderno deste confronto**. A nota pode incluir URLs HTTPS e a data da pesquisa. Ela é salva no caderno local, separada da amostra e do catálogo editorial.

## Comparador numérico universal D08.4

O esquema 1 ganhou dois campos opcionais em conjunto. Nos registros que os usam, informe `comparison_type` e `data_date` (data dos dados em `AAAA-MM-DD`, sem datas futuras em UTC). Em CSV, inclua as duas colunas ou nenhuma. As duas células podem ficar vazias em linhas antigas.

| Tipo | População que a fonte precisa fornecer |
|---|---|
| `lane` | Candidato contra adversário na mesma função identificada em `RIFT`. Use o mesmo valor em `role` e `opponent_role`. Qualquer campeão do catálogo pode aparecer em qualquer função válida. |
| `match` | Candidato nas partidas em que o adversário estava no outro time, independentemente da função adversária. Use `opponent_role=ANY`. Em `RIFT`, `role` é a função escolhida ou `ANY` para um lote já agregado pela fonte. Em `ARAM`, use `role=ARAM`. |

Os lotes D08.3 sem esses campos seguem legíveis. Pares `RIFT` de função igual são consultáveis em **Mesma rota**. Pares de funções diferentes e ARAM antigos ficam em **Recorte legado D08.3**, com as funções originais e a data dos dados indisponível. Nenhum registro antigo é convertido em **Mesma partida**. O importador não soma amostras de funções distintas para produzir `ANY`. Referências opcionais devem pertencer à mesma população declarada, inclusive ao mesmo tipo de confronto.

Em **Guias de matchups**, escolha o tipo e a função do candidato. **Ver recortes disponíveis** lista até 100 recortes compatíveis com os filtros. Também é possível informar fila, patch, região e classificação manualmente. Use **Até três melhores**, **Todos contra o adversário**, **Apenas meus favoritos** ou **Matriz completa do recorte**. A matriz é paginada e inclui os pares direcionais de todos os adversários no recorte escolhido. Favoritos são salvos por ação explícita no armazenamento local do painel, separados do perfil Riot. A lista pertence ao endereço e à porta usados pelo painel.

O comparador mantém o ranking conservador da D08.3. A diferença é marcada como inconclusiva quando os intervalos do candidato e da referência se sobrepõem. Se a referência não existir, a taxa é exibida como absoluta. Os dados do perfil D08 são consultados ao selecionar um candidato.
