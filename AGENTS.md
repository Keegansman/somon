# AGENTS.md — SOMON (LoL Companion / Setup Coach Local)

## 1. Contexto Atual e Comunicação
- **Produto:** **SOMON** (evolução do Setup Coach Local, atualmente na base **v1.6 / v1.7 rumo à v1.8**), assistente desktop local para League of Legends no Windows 10/11 x64.
- **Idioma e estilo:** Converse sempre com Rafael em **português brasileiro**, de forma direta, prática e sem burocracia desnecessária. Os pedidos atuais do Rafael têm prioridade máxima.
- **Economia de contexto (Regra Crítica):** **NUNCA** leia inteiros arquivos gigantes como `web/app.js` (~1,6 MB), `web/style.css` (~1,1 MB), `server.py` (~312 KB), `CONTEXTO_PARA_CODEX.md` ou `VALIDACAO.txt`. Use sempre busca direcionada (`rg` / `Select-String`) e leia apenas o trecho exato necessário. Consulte `CHANGELOG.md` (topo) para entender as entregas recentes.

## 2. Skills do Projeto (`.agents/skills/`) — Uso Obrigatório Sob Demanda
Este repositório usa o padrão aberto `.agents/skills/<skill>/SKILL.md` (compatível com **Antigravity** e **OpenAI Codex**). Carregue a skill correspondente conforme a tarefa:
1. **`ponytail-clean-code`**: **Sempre ao programar, refatorar ou corrigir bugs.** Impõe mentalidade YAGNI (mínimo de código limpo, reaproveitar helpers/estilos existentes antes de criar novos e remover código morto).
2. **`somon-ui-polish`**: **Sempre ao mexer em UI, CSS, layout, cards, temas ou polimento visual (foco v1.8).** Garante compatibilidade com os 6 temas, tipografia legível, espaçamento em múltiplos de 4px, zero estética neon genérica de IA e animações leves (`140ms–200ms`).
3. **`webview-performance`**: **Sempre ao mexer em polling ao vivo, renderização de DOM, listas grandes, gráficos, SQLite ou caches.** Mantém consumo mínimo de CPU/RAM/GPU enquanto o LoL está aberto.
4. **`anti-el-gato-security`**: **Sempre ao tocar em rotas HTTP, `innerHTML` com dados externos, chaves/secrets, LCU ou `cloud/somon-ai-worker`.** Previne XSS, vazamento de chaves/PII, abuso de cotas e violação de limites da Riot.

## 3. Arquitetura e Decisões Inegociáveis de Produto
- **Stack sem dependências externas:**
  - **Backend local:** Python 3.14 portátil usando **apenas biblioteca padrão (`stdlib`)** (`server.py` e módulos `.py` na raiz; `runtime/python314._pth` mantém `..` deliberadamente).
  - **Frontend:** HTML/CSS/JavaScript Vanilla puro em `web/` (`index.html`, `style.css`, `app.js`, `theme-init.js`), **sem etapa de build** ou frameworks externos.
  - **Host Windows & Overlays:** C# WinForms + Microsoft WebView2 (`desktop/CoachWindow.cs`), `overlay_worker.py` e scripts PowerShell (`notifier.ps1`, `speaker.ps1`). Mantenha `CRLF` em `INICIAR.bat`.
  - **IA Opcional:** Ollama local (exclusivo pós-partida e **bloqueado durante partida real**) e gateway Cloudflare Worker opcional em `cloud/somon-ai-worker` (sem envio de `Nome#TAG`, `puuid` ou dados pessoais).
- **Temas e Identidade Visual:**
  - O SOMON possui **6 temas** controlados por `data-theme` (`setup-pro`, `oled`, `void`, `challenger`, `emerald`, `elo`). Preserve a paleta base Setup Pro (`#2F80ED`, `#29D3FF`, `#F5B301`, `#0A0D12`, `#252A31`, `#F5F7FA`) como tema padrão e use variáveis CSS (`var(--surface)`, `var(--line)`, `var(--text)`, `color-mix(...)`) para que toda tela nova funcione perfeitamente nos 6 temas.
- **Regras de Jogo, Runas e Integridade:**
  - Notificações silenciosas ativadas e voz antiga desligada por padrão (respeitando preferências salvas do usuário).
  - Modo **Demonstração** sempre identificado explicitamente e isolado do histórico SQLite real.
  - **Runas:** edição visual que substitui **somente** uma página existente escolhida pelo Rafael, sempre criando backup prévio; nunca criar páginas novas nem aplicar automaticamente sem ação dele.
  - **Integridade:** alertas usam apenas dados oficiais disponíveis (LCU / Live Client Data API / Riot API). Não captura tela, não lê minimapa/memória e não inventa estatísticas ou aprovação oficial da Riot.
- **Segurança Local:**
  - Preserve servidor exclusivo em loopback (`127.0.0.1`), token de sessão, verificação `Host`/`Origin`, `CSP`, lista permitida de arquivos estáticos, gravação atômica e validação TLS do cliente LoL com `certs/riotgames.pem` (nunca desative TLS).

## 4. Fluxo Prático de Execução, Dados e Testes
- **Ambiente padrão (uso real do Rafael):**
  - Execute no aplicativo normal, com preferências e histórico SQLite reais em `%LOCALAPPDATA%\SetupCoach` (não use `.dev-data` por padrão e nunca misture dados de QA/teste no histórico real):
    ```powershell
    .\INICIAR.bat
    # Ou diretamente pelo Python portátil:
    .\runtime\python.exe server.py
    ```
  - **Não feche o aplicativo automaticamente** ao encerrar um teste ou conversa; reinicie apenas quando necessário para aplicar atualização de backend ou quando Rafael pedir.
- **Proteção antes de mudanças sensíveis:**
  - Ao alterar migrações de banco, configurações críticas ou refatorações estruturais grandes, guarde cópia restaurável em `.backups/<UTC>/` (ignorada no Git e fora de pacotes). Para ajustes visuais ou pontuais, mantenha o fluxo ágil sem burocracia excessiva.
- **Verificação enxuta e honesta:**
  - Rode testes direcionados ao módulo alterado (`.\runtime\python.exe -m unittest tests.<modulo> -v`, que usam pastas temporárias isoladas). Rode a suíte completa (`.\runtime\python.exe -m unittest discover -s tests -v`) ou `node cloud/somon-ai-worker/test-security.mjs` antes de empacotar/publicar ou quando mexer em núcleo compartilhado.
  - Separe claramente o que foi validado por teste automatizado do que exige confirmação visual no Windows/LoL aberto.

## 5. Melhoria Contínua (Modo Task Observer)
- Sempre que Rafael corrigir um padrão recorrente (de visual, código, fluxo ou preferência de produto), proponha de forma curta (1 linha) registrar a regra neste `AGENTS.md` ou na `SKILL.md` correspondente — aplicando somente após aprovação dele.
