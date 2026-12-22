---
name: webview-performance
description: Frontend DOM/WebView2, CSS rendering, and Python backend performance rules for SOMON so the app stays ultra-lightweight in RAM and CPU while League of Legends is running. Activate when editing polling, live match updates, charts, lists, caches, or heavy UI views.
---

# WebView2 & In-Game Performance — SOMON Ultraleve com o LoL Aberto

> Adapta as diretrizes de alta performance (`vercel-labs/agent-skills` e `addyosmani/agent-skills`) para a stack real do **SOMON** (**Vanilla JS + HTML/CSS no Microsoft WebView2 + Python 3.14 local + Overlay Windows**).

## Regra de Ouro
O SOMON roda **simultaneamente com o cliente e o jogo League of Legends**. Qualquer desperdício de CPU, alocação excessiva de DOM a cada segundo ou bloqueio de I/O causa queda de FPS ou engasgo para o jogador.

## 1. Atualizações ao Vivo e DOM (`web/app.js`)
- **Proibido reconstruir telas inteiras via `innerHTML` a cada tick de polling** se os dados visíveis não mudaram:
  - Compare assinatura/hash leve do estado relevante antes de re-renderizar blocos grandes (placares 5v5, gráficos SVG, catálogos de 173 campeões ou listas de itens).
  - Ao atualizar relógio, ouro ou contadores frequentes, atualize pontualmente `textContent` / atributos dos nós existentes sempre que viável, preservando foco, hover, scroll e estado de acordeões abertos.
- **Delegação de eventos:** em listas grandes (catálogo de campeões, itens, histórico de partidas), use **event delegation** no container pai em vez de pendurar centenas de `addEventListener` individuais a cada renderização.
- **Imagens e Assets do Data Dragon:**
  - Use `loading="lazy"` e `decoding="async"` em grades/listas fora da primeira dobra (Skins, Vídeos, Catálogo completo de Campeões/Itens, Histórico longo).
  - Sempre defina dimensões explícitas nos slots de ícone para evitar *reflow* em cascata.

## 2. Leveza de CSS e Pintura no WebView2 (`web/style.css`)
- **Evite repaints caros durante partida ativa:**
  - Não deixe animações CSS contínuas (`@keyframes` infinitos de pulso/brilho) rodando sem pausa em abas ocultas ou durante partida em andamento.
  - Em listas extensas (Histórico, Catálogo de Itens/Campeões), utilize `content-visibility: auto` com `contain-intrinsic-size` quando apropriado para o WebView2 não calcular layout de centenas de linhas fora da tela.
- **Enxugamento contínuo:** ao modernizar estilos na v1.8+, consolide regras repetidas em classes utilitárias/componentes compartilhados em vez de adicionar seletores duplicados ao final do `style.css`.

## 3. Backend Python, SQLite e Rede (`server.py` e módulos `.py`)
- **Zero cascata bloqueante (No Request Waterfalls):**
  - Quando precisar consultar múltiplos alvos independentes (ex.: scouting de jogadores, lotes de cache), execute em paralelo controlado (`ThreadPoolExecutor` com limite seguro) e sirva dados em cache imediatamente enquanto atualiza em segundo plano (*stale-while-revalidate*).
- **Respeito absoluto ao modo Em Partida:**
  - Durante partida real detectada, **pause tarefas pesadas de background** (Auto-Sync de Meta completo, chamadas ao Ollama local, varreduras grandes de histórico).
- **SQLite e Caches em Disco (`%LOCALAPPDATA%\SetupCoach`):**
  - Use consultas indexadas e paginadas/limitadas; evite carregar payloads JSON gigantes inteiros na memória repetidamente a cada requisição HTTP local se o cache em RAM puder responder com invalidação limpa.
  - Mantenha gravação atômica (`arquivo temporário -> replace`) para nunca corromper `settings.json` ou caches em desligamento abrupto do Windows.
