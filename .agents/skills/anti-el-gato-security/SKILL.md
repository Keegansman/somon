---
name: anti-el-gato-security
description: Security, privacy, XSS prevention, local loopback protection, Cloudflare Worker hardening, and Riot policy guardrails for SOMON. Activate whenever touching server routes, DOM HTML rendering of external data, API keys, cloud/somon-ai-worker, runes/LCU writes, or packaging.
---

# Blindagem Anti-"El Gato" — Segurança Real para o SOMON (Desktop + Cloud)

> Baseada em `raroque/vibe-security-skill` e OWASP, adaptada especificamente à superfície de ataque do **SOMON** (Servidor Python local + WebView2 + LCU/Riot API + Cloudflare Worker `somon-ai-worker`).

## 1. Prevenção Estrita de XSS no WebView2 (`web/app.js`)
O SOMON consome textos vindos de fora que você **não controla**: `Nome#TAG` de outros 9 jogadores no LoL, títulos/canais do YouTube via RSS, notas importadas, JSONs de builds Off-Meta e respostas de IA.
- **NUNCA injete strings externas cruas em `innerHTML`:**
  - Qualquer nick de jogador, nota, tag, mensagem de erro ou retorno da IA/API interpolado em template HTML **deve passar pela função de escape HTML** (ou ser inserido via `textContent` / criação segura de DOM).
  - URLs externas (links de vídeos, fontes de builds, imagens) devem validar protocolo permitido (`https://` ou caminhos locais `/assets/...`), bloqueando `javascript:` e `data:` inesperados.
- **Mantenha a CSP (Content-Security-Policy)** ativa no `server.py` sem abrir `unsafe-eval`.

## 2. Isolamento do Servidor Local (`server.py` e `league_client.py`)
- **Somente Loopback (`127.0.0.1`):** jamais exponha o servidor HTTP em `0.0.0.0` na rede local.
- **Token de Sessão + Validação `Host`/`Origin`:** toda rota mutável (`POST`/`PUT`/`DELETE`) ou sensível deve continuar exigindo o token de sessão local e cabeçalhos `Host`/`Origin` válidos para impedir que qualquer site aberto no navegador comum ataque o app local (CSRF/DNS Rebinding).
- **Lista restrita de arquivos estáticos:** nunca sirva caminhos arbitrários fora de `web/` e dos assets permitidos (bloqueio contra *Path Traversal* `..`).
- **TLS do Cliente Riot (LCU):** mantenha a validação TLS com `certs/riotgames.pem`. **Proibido** sugerir `verify=False` ou desligar SSL "só para parar de dar erro".

## 3. Proteção de Segredos, Chaves e Privacidade
- **Zero chave secreta no código ou no Git:** `GEMINI_API_KEY`, `VIP_CODES`, `ADMIN_CODES` e chaves pessoais da Riot API nunca entram hardcoded em `.py`, `.js`, `wrangler.toml` ou documentos de planejamento. Secrets do Worker ficam exclusivamente em `wrangler secret put`.
- **Proteção de PII nos envios à IA (`somon_ai_client.py` / `ai_match_review.py`):**
  - Nunca envie `Nome#TAG`, `puuid`, `summonerId`, caminho de usuário Windows ou chaves locais nos payloads para o `somon-ai-worker` ou prompts copiados automaticamente.

## 4. Blindagem do Gateway Cloud (`cloud/somon-ai-worker`)
Sempre que alterar qualquer arquivo em `cloud/somon-ai-worker/`:
- Mantenha rejeição estrita de campos desconhecidos, instruções de *prompt injection* embutidas pelo cliente e payloads acima de `24 KiB`.
- Preserve as cotas transacionais via Durable Object (por IP, `X-Somon-Install-Id` e código VIP/Admin) e o teto diário global para impedir estouro de fatura na API Gemini.
- **Obrigatório rodar** `node cloud/somon-ai-worker/test-security.mjs` e confirmar aprovação de todas as verificações antes de qualquer deploy.

## 5. Limites Seguros com o League of Legends (Políticas Riot)
- O SOMON **não lê memória do processo do jogo**, **não captura tela/minimapa**, **não revela informações ocultas** (como identidades `HIDDEN` na SoloQ ou fog of war) e **não executa ações automáticas na partida** pelo jogador.
- Escrita de runas no LCU só substitui uma página existente escolhida pelo usuário, sempre criando backup prévio.
