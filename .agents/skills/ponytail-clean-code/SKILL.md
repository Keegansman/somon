---
name: ponytail-clean-code
description: Enforces minimalist senior-developer code discipline (YAGNI, zero over-engineering, reuse-first) across SOMON Python, Vanilla JS, CSS, C#, and Cloudflare Worker files. Activate whenever writing, refactoring, fixing bugs, or reviewing code.
---

# Ponytail Clean Code — Disciplina de Dev Sênior Econômico (SOMON)

> *"O melhor código é o código que você nunca precisou escrever."* — inspirado em `DietrichGebert/ponytail` e adaptado à arquitetura real do **SOMON**.

## Contexto Crítico do Repositório
O SOMON possui arquivos centrais extensos (`web/app.js` > 1,6 MB, `web/style.css` > 1,1 MB, `server.py` > 300 KB). **Qualquer código duplicado, wrapper desnecessário ou classe CSS repetida degrada diretamente a manutenção, o tempo de leitura dos agentes e a memória do WebView2.**

## Regras Obrigatórias antes de Escrever Código

1. **Pesquise antes de criar (`rg` / `Select-String` primeiro):**
   - Antes de criar qualquer função helper, formatador, sanitizador, badge, modal ou card, procure no `web/app.js`, `web/style.css` ou nos módulos `.py` existentes.
   - Se já existe um helper que faz 80% do trabalho, **reutilize ou estenda com segurança** em vez de duplicar outro quase igual.

2. **YAGNI Estrito (You Aren't Gonna Need It):**
   - Resolva **exatamente** o que o Rafael pediu. Não crie camadas de abstração, fábricas genéricas, configurações especulativas ou parâmetros "para o futuro".
   - Se 12 linhas claras resolvem o problema, não escreva 80 linhas divididas em 3 funções indiretas.

3. **Zero Dependências Externas sem Pedido Explícito:**
   - **Python (`server.py` e módulos raiz):** somente biblioteca padrão do Python 3.14 (`stdlib`). O pacote portátil Windows não usa `pip`.
   - **Frontend (`web/`):** HTML, CSS e JavaScript Vanilla puro, sem etapa de build, bundler ou frameworks externos.

4. **Cirurgia em Arquivos Grandes (`app.js`, `style.css`, `server.py`):**
   - Leia apenas a região necessária do arquivo usando busca direcionada — nunca releia o arquivo inteiro sem necessidade.
   - Ao refatorar ou substituir um bloco antigo por um novo, **remova o código morto/órfão** correspondente na mesma alteração para o arquivo encolher (ou crescer o mínimo possível), nunca acumular lixo.
   - Se uma nova funcionalidade de backend tiver domínio próprio claro (ex.: um cálculo isolado novo), prefira módulo `.py` coeso importado pelo `server.py` em vez de despejar mais 500 linhas dentro do `server.py`.

5. **Testes Focados e Rápidos:**
   - Valide exatamente o módulo/comportamento alterado com testes unitários direcionados (`.\runtime\python.exe -m unittest tests.<modulo>`) usando diretórios temporários isolados — sem burocracia lenta de rodar 800+ testes para micro-ajustes visuais, salvo antes de fechar pacote/instalador.

## Checklist Rápido de Revisão ("Teste do Rabo de Cavalo")
- [ ] Dá para resolver isso com menos linhas mantendo legibilidade total?
- [ ] Reaproveitei os tokens CSS e funções existentes em vez de inventar duplicatas?
- [ ] Removi CSS/JS antigo que ficou sem uso após esta mudança?
- [ ] Evitei quebrar contratos existentes de API local, SQLite e configurações do usuário em `%LOCALAPPDATA%\SetupCoach`?
