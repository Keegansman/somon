---
name: somon-ui-polish
description: UI/UX design engineering, visual hierarchy, multi-theme consistency, typography, spacing, and GPU-friendly motion rules for SOMON (web/style.css, web/index.html, web/app.js, and overlays). Activate whenever creating, redesigning, styling, or polishing screens, cards, themes, charts, or v1.8 visual upgrades.
---

# SOMON UI Polish — Design Limpo, Sem "Cara de IA" e Consistente nos 6 Temas

> Combina princípios de engenharia de interface (`pbakaus/impeccable`, `jakubkrehel/skills`, `emilkowalski/skills`) com a identidade real do **SOMON**.

## 1. Compatibilidade Obrigatória com os 6 Temas do SOMON
O SOMON suporta 6 temas dinâmicos em `document.documentElement.dataset.theme` (`web/theme-init.js`):
`setup-pro` | `oled` | `void` | `challenger` | `emerald` | `elo` (adaptado por `dataset.eloTier`).

- **PROIBIDO chumbar hexadecimais azuis/escuros fixos** (como `#131D2B`, `#142132`, `#243247`, `#84C9FF`) em componentes gerais, pois eles quebram a harmonia nos temas **OLED Preto Puro**, **Vazio**, **Dourado Challenger**, **Esmeralda** e **Elo da Temporada**.
- **SEMPRE use os tokens semânticos de tema** e `color-mix(in srgb, ...)`:
  - Superfícies: `var(--bg)`, `var(--surface)`, `var(--surface-raised)`, `var(--surface-inset)`
  - Bordas: `var(--line)`, `var(--line-soft)`
  - Texto: `var(--text)`, `var(--muted)`, `var(--faint)`
  - Acentos semânticos: `var(--blue)` / acento primário do tema, `var(--cyan)`, `var(--gold)`, `var(--green)` (vitória/positivo), `var(--red)` (derrota/alerta)
  - Fundos sutis de badges/estados: `background: color-mix(in srgb, currentColor 10%, transparent)` e `border: 1px solid color-mix(in srgb, currentColor 28%, transparent)`.

## 2. Anti-"Visual Genérico de IA" (Anti-Slop)
- **Zero poluição neon gratuita:** não empilhe bordas brilhantes (`box-shadow` neon pesado), múltiplos degradês competindo no mesmo card ou banners decorativos inúteis que empurram dados importantes para baixo.
- **Uma hierarquia clara por bloco:** o jogador consulta o SOMON durante **Champ Select (30s)** ou **entre lutas/mortes**. O dado principal precisa ser lido em **menos de 1 segundo**.
- **Sem redundância na mesma dobra:** não repita o mesmo KPI gigante em um card superior e novamente 40px abaixo no cabeçalho do gráfico.

## 3. Escala de Espaçamento e Tipografia Legível
- **Escala rígida de espaçamento (múltiplos de 4px):** use `4px`, `8px`, `12px`, `16px`, `20px`, `24px`, `32px`. Nunca misture margens/gaps arbitrários (`13px`, `17px`, `19px`, `29px`) lado a lado no mesmo grid.
- **Fim das micro-fontes ilegíveis:**
  - Evite textos informativos em `7px`, `8px` ou `9px` (difíceis de ler em monitores 1080p/1440p durante partida).
  - Padrão recomendado:
    - Badges / Eyebrows / Rótulos compactos: `10px–11px` (`font-weight: 600`, `letter-spacing` sutil só em caixa alta)
    - Corpo / Tabelas / Listas densas: `12px–13px`
    - Títulos de Card: `15px–16px` (`font-weight: 600`)
    - Título de Seção / Página: `20px–28px`
- **Números sempre alinhados:** todo placar, KDA, relógio, ouro, CS, porcentagem e SOMON Score **deve** ter `font-variant-numeric: tabular-nums` para colunas e contadores nunca "dançarem" ao atualizar.

## 4. Micro-interações e Motion (Padrão Emil Kowalski — Fluido e Leve)
- **Rápido e responsivo:** transições de UI entre `140ms` e `200ms` com curva natural (`cubic-bezier(0.2, 0, 0, 1)` ou `ease-out`). UI de ferramenta gamer nunca deve ter animação lenta (`400ms+`) que passe sensação de atraso.
- **Somente propriedades aceleradas por GPU:** anime apenas `transform` e `opacity` (ou `background-color` / `border-color` simples).
- **Evite `backdrop-filter: blur(...)` pesado** em múltiplos cards simultâneos e animações infinitas (`infinite`) fora de spinners ativos, pois consomem GPU do WebView2 enquanto o League of Legends está rodando.
- **Respeite `prefers-reduced-motion: reduce`** e estados `:focus-visible` nítidos (`outline: 2px solid var(--cyan)`).

## 5. Resiliência de Layout (Zero Quebra Visual)
- Todo container flex/grid com texto dinâmico (nicks longos de invocadores, nomes de itens PT-BR, títulos do YouTube) precisa de `min-width: 0` e truncamento limpo (`text-overflow: ellipsis` ou `overflow-wrap: anywhere`) para nunca estourar cards horizontalmente.
- Ícones de campeões/itens/runas devem reservar caixa fixa (`width`/`height` ou `aspect-ratio: 1`) com fallback discreto para nunca causar pulo de layout (CLS) enquanto carregam.
