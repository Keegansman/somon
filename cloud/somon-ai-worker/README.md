# SOMON AI Worker

Gateway de IA em PT-BR para `somon-ai-proxy.setup-pro.workers.dev`. O Worker oferece seis rotas fixas e mantém o contrato, os prompts e os limites do Gemini no servidor.

## Publicar em 5 passos

1. Crie a chave de API no [Google AI Studio](https://aistudio.google.com/api-keys). Confira a disponibilidade do modelo e a cota do projeto na sua conta. O padrão solicitado `gemini-2.5-flash` é redirecionado pelo Google para `gemini-3.5-flash-lite`. Para usar o nome atual diretamente, ajuste `GEMINI_MODEL` no `wrangler.toml`. Consulte a [tabela de descontinuação](https://ai.google.dev/gemini-api/docs/deprecations) e os [preços do Gemini](https://ai.google.dev/gemini-api/docs/pricing).
2. Abra o terminal em `cloud/somon-ai-worker/`, entre na sua conta com `npx wrangler login` e crie a namespace com `npx wrangler kv namespace create QUOTA_KV`. Cole o ID em `[[kv_namespaces]]` no `wrangler.toml`. Use a conta Cloudflare com o subdomínio `setup-pro` em `workers.dev`. O Wrangler cria o Durable Object de cotas pela migração declarada no arquivo.
3. Com `AI_ENABLED = "false"`, execute `npx wrangler deploy` para provisionar o Worker pausado. Em seguida, cadastre os secrets nos prompts do Wrangler:

   ```powershell
   npx wrangler secret put GEMINI_API_KEY
   npx wrangler secret put VIP_CODES
   npx wrangler secret put ADMIN_CODES
   ```

   Use códigos aleatórios longos, distintos, sem espaços ou vírgulas. Nos dois secrets de códigos, separe as entradas por vírgula e use um código por pessoa. Para revogar, remova a entrada da lista e grave o secret novamente.

4. Defina `AI_ENABLED = "true"` no `wrangler.toml` e rode `npx wrangler deploy`. Para pausar, volte a `"false"` e aplique. Consultas novas na configuração pausada retornam `503`. Envios que já chegaram ao Gemini seguem seu curso.
5. Valide `GET /v1/status` por um cliente HTTP nativo e confira `enabled`, `available` e `quota`. Esta consulta não chama o Gemini. Na raiz do repositório, `node cloud/somon-ai-worker/test-security.mjs` roda as oito verificações com Gemini e KV simulados, sem chave real. Use Node 24+ para o SQLite em memória dos testes.

## Contrato do cliente

Envie `X-Somon-Client: SOMON`, `X-Somon-Version` no formato `X.Y.Z` e `X-Somon-Install-Id` como UUID ou SHA-256 hexadecimal. `X-Somon-Access-Code` é opcional para o nível Normal. O código é aceito apenas no cabeçalho. Requisições de navegador são rejeitadas. Os cabeçalhos de identificação podem ser copiados, por isso a degustação é controlada por cota de IP e instalação.

Os POSTs aceitam JSON UTF-8 de até 24 KiB. Campos desconhecidos, configurações de IA e instruções do cliente são recusados, inclusive em estruturas aninhadas. Envie somente dados de jogo necessários, sem nomes de invocador, identificadores de conta, chaves ou informações pessoais nas notas e nas perguntas.

| Rota | Campos da consulta | Saída máxima |
| --- | --- | --- |
| `GET /v1/status` | Sem corpo | Não chama o provedor |
| `POST /v1/match-review` | `champion`, `role`, `queue`, `result`, `duration_seconds`, `stats`, `items`, `enemies`, `rival`, `timeline`, `knowledge_slice`, `memory_slice` | 3.000 tokens, JSON |
| `POST /v1/evolution-plan` | `queue`, `elo`, `pillars`, `tier_list`, `counters`, `missions`, `memory_slice` | 1.800 tokens, JSON |
| `POST /v1/situational-build` | `champion`, `role`, `mode`, `current_build`, `scenarios`, `knowledge_slice`, `memory_slice`, `note` opcional até 140 caracteres | 1.000 tokens, JSON |
| `POST /v1/coach-chat` | `scope` (`match` ou `evolution`), `context` no formato da rota correspondente, `history` com até quatro pares `question`/`reply`, `question` até 240 caracteres | 380 tokens, texto |
| `POST /v1/ingame-tip` | `champion`, `role`, `mode`, `game_time_seconds`, `gold`, `level`, `kda`, `cs`, `items`, `enemies`, `objectives`, `event_trigger`. IDs numéricos e campos enumerados, sem texto livre | 140 tokens, JSON |

Use `heavy_ad`, `heavy_ap`, `heavy_tanks`, `heavy_healing`, `behind` ou `snowball` em `scenarios`. Os gatilhos de `ingame-tip` são `objective_soon`, `item_affordable`, `power_spike`, `recall_window`, `lane_pressure`, `low_health` e `level_up`. IDs sugeridos na adaptação precisam estar em `knowledge_slice.candidate_item_ids` e ter ficha em `knowledge_slice.items`. `{}` é válido para fatias vazias. Use `null` se `rival`, `timeline` ou `elo` estiverem indisponíveis. Os exemplos de cada rota estão em [test-security.mjs](test-security.mjs), e os campos aceitos estão em [validators.js](src/validators.js).

Gerações bem-sucedidas retornam `data` ou `reply`, `elapsed_seconds`, `model`, `provider` e `quota`. A revisão de partida expõe `data.suggested_swap` como objeto ou `null`. As respostas de erro conservam o bloco `quota`. Campos de uso vêm como `null` quando a verificação termina antes de consultar o contador. Em `429`, use `Retry-After` quando presente. O limite global retorna `503` até a meia-noite UTC.

Falhas do provedor retornam `error_code` quando o Worker identifica a causa. Exemplos são `gemini_http_400` para rejeição pelo Google, `gemini_max_tokens` para saída que atingiu o limite sem JSON aproveitável, `json_parse_error` para JSON inválido e `schema_mismatch` para campos incompatíveis. Procure `somon_ai_provider_error` nos logs do Worker. Esse registro inclui apenas rota, modelo, código e categorias de falha predefinidas.

## Cotas e operação

| Nível | Consultas por dia | Cooldown por rota | Cooldown em `ingame-tip` |
| --- | ---: | ---: | ---: |
| Normal | 3 | 15 s | Bloqueado |
| VIP | 20 | 10 s | 90 s |
| Admin | 150 | 3 s | 15 s |

No Normal, o primeiro limite atingido entre IP (prefixo `/64` em IPv6) e instalação bloqueia. Em VIP e Admin, a cota combina código e instalação e também tem um teto por código, compartilhado entre dispositivos. Os contadores reiniciam à meia-noite UTC. O limite global inicial é 400 chamadas ao provedor por dia.

O [Durable Object transacional](https://developers.cloudflare.com/durable-objects/api/sqlite-storage-api/) é a fonte da contagem para impedir que consultas paralelas ultrapassem o teto. `QUOTA_KV` guarda registros de uso sem dados do usuário por até dois dias. [Workers KV tem consistência eventual](https://developers.cloudflare.com/kv/reference/faq/). Sem os bindings, a geração fica indisponível. A reserva só ocorre após a validação do cliente. Uma chamada já enviada ao Gemini conserva a reserva mesmo em timeout ou erro do provedor.
