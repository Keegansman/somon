# Changelog

As mudanças do Setup Coach Local são registradas aqui. Notas, colocações e recomendações locais não são avaliações oficiais da Riot.

## [1.7.0] - 2026-12-22

**Coach IA na Nuvem (0% GPU)** integrado ao Raio-X da Partida, à Central de Evolução, à Ficha do Campeão e ao Durante a Partida, alimentado pelo Códice Tático do SOMON e protegido por cotas diárias e níveis de acesso.

### Novidades

- SOMON AI Cloud (0% GPU) em Configurações → Coach IA: serviço dedicado em PT-BR, sem GPU local para inferência, sem configurar chaves de IA e sem enviar nomes de invocador ou dados pessoais. Acompanhe o status, a cota diária e o horário de renovação, os níveis Normal, VIP e Admin, os códigos de acesso, a sincronização do Códice Tático e a Memória do Coach por conta Riot.
- Códice Tático do SOMON (revisão 2): base curada com 173 campeões, 306 itens, 62 runas e 17 regras táticas, com filtros de candidatos para orientar confrontos e builds coerentes.
- Raio-X → Visão Coach IA: cinco abas, incluindo chat. Placar & Times traz diagnóstico coletivo e inspeção dos 10 jogadores, com dicas de sinergia com aliados e de como punir inimigos. Timing & Fases apresenta curva de ouro e timeline em MM:SS. Matchup & Power Spikes inclui Radar sobreposto e separação entre teoria e prática. Build & Ordem de Compra oferece itens clicáveis na gaveta oficial e o chat contextual permite até quatro trocas.
- Central de Evolução com Coach IA: diagnóstico visual 2×2 cruzando Elo, Guardião de Sessão, Pool para Subir, piores pilares, estratégia de ban e metas da próxima sessão, com chat contextual dedicado.
- Ficha do Campeão → Plano de Build com Coach IA: painel recolhível com campo único para montar um plano ou conversar (até quatro trocas), guia detalhado das variantes da rota com mini-trilha de itens, mini-guia de runas e aplicação em um clique, ajustes situacionais quando necessários e plano condicional com mini-ordens clicáveis (Na frente · Equilibrado · Atrás).
- Coach IA Durante a Partida (VIP / Admin): dicas curtas e específicas via /v1/ingame-tip, com respostas em torno de 1 segundo conforme a conexão e o serviço, no topo da aba Durante a partida, no Overlay (Avisos do Coach) e nas notificações silenciosas do Windows, identificadas pelo selo IA. Modo manual testável na Demonstração ou automático nos momentos-chave do Jogo real, com intervalo mínimo e teto por partida.

### Melhorias e Segurança

- Segurança do gateway na nuvem: rotas fechadas, bloqueio prévio de tentativas de injeção de prompt e de pedidos fora de League of Legends identificados, sem consumir cota, cotas atômicas por instalação/IP/código e limite diário global.
- Coach IA na Nuvem disponível mesmo durante partidas reais, com Ollama local opcional reservado para análises pós-partida.

## [1.6.0] - 2026-12-16

Fila Ranqueada V5, seis temas visuais (com Elo da Temporada), Notas Pessoais por Matchup, Tier List & Counters Pessoais, Comparador Você vs Amigo e Timing & Compras no Raio-X.

### Novidades

- Suporte completo à fila Ranqueada V5 (queueId 710 e Elo RANKED_PREMADE_5x5) com filtro dedicado V5 no Dashboard, Histórico, Perfil do Invocador e Central de Evolução, além de entrada automática no Geral.
- Nova aba Aparência nas Configurações com 6 temas visuais — Setup Pro, OLED Preto Puro, Vazio, Dourado Challenger, Esmeralda e Elo da Temporada (que adapta cores automaticamente ao seu maior elo ranqueado) — com artes exclusivas na sidebar, Portal SOMON e selo da versão dinâmicos.
- Notas Pessoais por Matchup: anote lembretes específicos ou gerais contra qualquer campeão na Ficha (aba Confrontos) ou no Raio-X (Confronto Direto), com dificuldade opcional e destaque automático no Draft Inteligente e Durante a Partida.
- Tier List Pessoal (S / A / B / C) e Meus Counters Pessoais na Central de Evolução, mostrando seu Ban Pessoal nº 1, sua Maior Freguesia, filtro pelo seu campeão, KDA/SOMON Score por confronto e atalho direto para suas notas.
- Comparador de Invocadores (Você vs Amigo) acessível pelo Perfil, menu rápido de invocadores ou Busca Global, com Radar de 8 Pilares sobreposto, placar frente a frente de métricas, Tags de Invocador e Top 5 campeões.
- Nova aba Timing & Compras no Raio-X da Partida (via timeline oficial da Riot) com curva de vantagem de ouro minuto a minuto, checkpoints (5m, 10m, 14m, 20m e 30m), linha do tempo real de compras com minutos e eventos-chave.

### Melhorias e Correções

- Central de Evolução agora é 100% focada em filas ranqueadas, com o novo filtro Geral R reunindo Solo/Duo, Flex e V5 (sem misturar Normal Game nem ARAM).
- Polimento estrutural nos temas e na janela nativa do Windows: remoção do traço entre barra superior e sidebar e alinhamento horizontal estável ao alternar entre todos os temas.

## [1.5.1] — 2026-12-14

Janela que lembra posição e monitor, runas de ARAM corrigidas, barra de progresso na atualização de meta e polimento geral baseado em testes reais.

### Novidades

- Persistência da janela desktop: o SOMON agora lembra sua última posição, tamanho, monitor (inclusive secundário) e estado maximizado ao reabrir, voltando automaticamente para o monitor principal se a tela secundária for desconectada.
- Barra de progresso real na Atualização Automática de Meta (Configurações → Desempenho e Sistema), exibindo etapa, contagem por campeão/rota e resumo claro do que foi atualizado ou mantido do cache.

### Melhorias e Correções

- Runas do ARAM Normal corrigidas na ficha do campeão (exibindo as duas árvores, ícones e fragmentos corretamente).
- Prévia no monitor do Overlay agora respeita exatamente a posição arrastada dos Avisos do Coach no Estúdio, mesmo antes de salvar.
- Links de fonte no ARAM (arammayhem.com e ggez.gg) agora abrem corretamente no navegador padrão.
- Polimento de interface: tooltip do Dashboard sempre acima dos botões, Modo Inspeção sem texto "false" e com descrição clara em Seguir LoL, remoção do botão redundante Atualizar lista, alinhamento de Trocar campeão e Voltar à ficha no mesmo ponto, Árvore de receita sem repetir o item final, respiro visual sob a Topbar/banner de patch e atualização da mensagem de reconexão para SOMON.

## [1.5.0] — 2026-12-13

Central de Evolução, Raio-X da Partida em página inteira, Tags de Invocador, Mapa de Bolhas interativo e Overlay com modo TAB.

### Novidades

- **Central de Evolução** no menu lateral para Solo/Duo e Flex, com o **Coach de Evolução** no Dashboard. O Guardião de Sessão traz Hot Streak, Fadiga, Pausa Anti-Tilt e dicas com seu Power Pick. Acompanhe três Missões Gerais e uma Missão por Rota, consulte o Catálogo de Missões e use **+ Novo desafio** ao concluir uma meta. Veja o Raio-X dos 8 Pilares em Radar ou Barras e o Nível por Campeão com mini-gráficos.
- **Raio-X da Partida** no Histórico, nos Perfis e em página inteira após o jogo, com botão **Voltar**. Explore as abas Placar Geral, Confronto Direto com o oponente de rota, Gráficos animados com Dano Sofrido quando disponível e Resumo & IA.
- **Tags de Invocador** no Dashboard, nos Perfis consultados (20, 40, 60 ou Todas), no Scouting e no Multi-Search. A raridade é inspirada nos Elos. O **Guia de Tags** explica arquétipos como Maratonista, Montanha-Russa, Tudo ou Nada, Rei do Late Game, Snowball e Propenso a Tilt.
- **Overlay com Painéis Separados** para Ritmo de Farm, Objetivos e Próxima Compra, com as opções Sempre, Só com TAB e Oculto. Segure TAB para arrastar os painéis no jogo e salvar suas posições automaticamente. O Estúdio simplificado tem um switch mestre para todo o overlay.

### Melhorias e Correções

- **Tags de partida** revisadas por rota e modo em Rift e ARAM, com ícones SVG próprios, ordem Ouro → Positivo → Alerta e os novos selos Imparável e Muralha.
- **Explorador de Maestrias** com cinco indicadores de conta, filtros por nível, splash art no painel lateral e Mapa de Bolhas interativo com arraste, colisões, zoom e movimentação do mapa.
- **Fichas de campeões** em Rift e ARAM com selos Padrão, Burst, Tank / Bruiser, Utilidade e Off-Meta. Variantes com runas diferentes continuam disponíveis, e Cassiopeia pode usar botas conforme o patch 26.1.
- **Histórico** com abertura e fechamento em sanfona de 220 ms, contorno na cor do resultado, SOMON Score no lugar das notas antigas em letra, slots vazios discretos e carregamento mais rápido dos ícones.

## [1.4.0] — 2026-12-07

### Novidades

- Aba Vídeos em Campeões com guias PT-BR e gameplays de High Elo no YouTube. Os cards mostram capas 16:9, título, canal e duração. As sugestões ficam em cache por 24 horas, e você pode salvar favoritos por campeão.
- Perfil do Invocador pela busca global ou pelo menu Ver perfil / Copiar Nome#TAG. Consulte os elos de Solo/Duo e Flex, filtre por fila e amplie a amostra para 20, 40 ou 60 partidas. Veja maiores maestrias, distribuição de rotas, tempo médio de jogo, companheiros frequentes e placares expansíveis. Os dados consultados ficam separados do seu histórico pessoal.
- Overlay no jogo com timers de Dragão, Vastilarvas, Arauto e Barão, barra de Ritmo de Farm e quatro switches independentes. O Estúdio único organiza os Avisos do Coach e o Painel Fixo. No ARAM e no Caos, os avisos de ouro aparecem quando o saldo cobre o próximo item completo da build.
- Dashboard personalizável pelo painel Blocos visíveis, com opções para ocultar e reordenar cards. A barra de filas fica visível ao rolar, e Geral (Rift) reúne Solo/Duo, Flex e Normal. O ARAM tem recorte próprio.
- Importação de runas em um clique para a página editável ativa do cliente do LoL, com backup antes da substituição. Na aba Skins, escolha uma arte como fundo da ficha daquele campeão.

### Melhorias e Correções

- Auditoria de builds e runas de Rift e ARAM. O saneador central filtra itens incompatíveis, como Hidras/Tiamat, grupos de penetração, Salva-Vidas e Lágrima, além de duplicatas, itens removidos e páginas de runas inválidas.
- Polimento visual com transições de 180 ms nas trocas de abas, gaveta lateral em Itens que preserva a rolagem, filtros em pílulas e cards maiores no ARAM, painel de Buffs e Nerfs do patch, resumo lateral no Histórico e as áreas Status Riot Cloud e Sobre em Configurações.

## [1.3.1] — 2026-12-04

### Novidades (O que ganhou)

- Conexão integrada com a Riot API para consultar perfil, Elo, maestria e histórico. A chave manual continua disponível nas configurações.

### Melhorias (O que mudou)

- A aba Itens abre mais rápido com o catálogo preparado em segundo plano. A navegação pelos itens fica sem animações de entrada.
- Top Players consulta builds em paralelo e mantém os resultados salvos visíveis enquanto atualiza o cache.
- O Dashboard mantém os cards e o emblema de Elo estáveis ao trocar de fila. O Radar continua interpolando entre os resultados.

## [1.3.0] — 2026-12-03

### Novidades (O que ganhou)

- Página **Novidades do App** com histórico de versões, roadmap sincronizado pelo GitHub e indicador pulsante de novidades.
- **Calendário de Patch do LoL** e aba **Novidades & Vídeos** com vídeos do YouTube via RSS, notícias oficiais da Riot Brasil e links dos patches anteriores.
- **Busca Global** na topbar com autocomplete de campeões e invocadores, Multi-Search para até cinco jogadores e **Guia Visual de Combos** com ícones reais de habilidades.
- **SOMON Score (0–100)** ponderado por rota e ARAM, com selos **MVP/ACE** e **Elo de Desempenho** com gráfico clicável das últimas 20 partidas e explicação do cálculo.
- **Radar de 8 Pilares** com explicações dos resultados e **Metas Pessoais Automáticas** no Dashboard.
- **Auto-Sync de Meta de Summoner’s Rift** a cada 24h ou 48h e na troca de patch, com pausa em partida real. Selos de **Buff, Nerf e Ajuste** nas fichas levam direto ao Patch Notes.
- **Top Players** com OTPs e Pro Players, emblemas de Elo, escudos de times, rotas e builds clicáveis. O filtro **vs Matchup** cruza o perfil do oponente com os itens situacionais.
- **Auto-Updater do SOMON** com verificação no GitHub, download com barra de progresso e validação SHA-256 do instalador.

### Melhorias e Remoções (O que mudou / saiu)

- Barra superior do Windows com controles transparentes, rolagem restrita à área de conteúdo e busca centralizada.
- Cards de Partidas Recentes reorganizados com ícones de itens maiores e SOMON Score em coluna própria.

## [1.2.0] — 2026-11-30

- Marca SOMON e símbolo Portal na topbar web, no host Windows, no favicon e no ícone do aplicativo.
- Metadados Windows e instalador atualizados para 1.2.0. O canal principal continua usando os dados de `%LOCALAPPDATA%\SetupCoach`.
- Testes de catálogo, Draft, ARAM, interface e empacotamento alinhados ao comportamento vigente.

## [1.1.0] — 2026-11-28

- Draft Inteligente com Power Picks, sugestões de pick e ban, tier por rota, scouting na seleção e preparação rápida com escolha da página de runas.
- Scouting dos dez jogadores durante a partida, com elo, tags, premades prováveis e médias das equipes conforme os dados disponíveis.
- Central de ARAM Normal e Caos, ajustes de campeões, cartinhas, builds principais e variantes Off-Meta com importação por JSON.
- Guias Itens e Patch Notes, com comparação de itens, receitas clicáveis e resumo visual das mudanças do patch.
- Mini Overlay de compras com ícones, custos e o item completo no fim da trilha. Demonstração atualizada com Draft, Scouting e prévia do overlay.
- Tour de boas-vindas, ajuda por tela e modo inspeção no cabeçalho.
- Instalador Windows mantém a identificação e a pasta de instalação da versão 1.0.0. Os dados pessoais continuam em `%LOCALAPPDATA%\SetupCoach`.

## [1.0.0] — 2026-11-25

### Dashboard & Perfil

- Visão geral redesenhada com perfil, brasão, escalada por elo em Solo/Duo e Flex e taxa de vitória nas filas sem classificação.
- Sincronização do perfil e histórico, filtros globais de fila e período e ARAM unificado, incluindo ARAM: Caos. Placares incompatíveis com a Riot API podem usar o cliente LCU e o cache local quando disponíveis.
- Partidas recentes compactas com nota estatística local, MVP/ACE/posição e mini-retratos dos 10 jogadores quando o placar está disponível; carregamento automático e fallback honesto quando não está.
- Pódio e explorador de campeões jogados, maestrias com progressão, companheiros frequentes e resumo do momento atual.

### Durante a Partida & Draft Inteligente

- Fluxo único em cinco estágios: Saguão → Na fila → Partida encontrada → Seleção → Em partida.
- Pop-up Hextech de partida encontrada com contagem regressiva, confirmação e rota atribuída quando informadas pelo cliente.
- Draft compacto com Raio-X dos dois times, counters/sinergias disponíveis no catálogo, histórico pessoal e preparação rápida com variantes e runas.
- TAB dos dois times com objetivos, rotas, elos quando disponíveis, feitiços de invocador, runa essencial, KDA, farm e itens.
- Balança de equipamentos, diferença por função, gráficos de ouro em itens e farm no tempo, build contextual e preservação da leitura final após a partida.
- Plano de Confronto híbrido: fichas específicas e perfis locais de 173 campeões, com ameaça, janela de punição e pico de poder.

### Campeões & Build Path

- Catálogo local de 173 campeões com favoritos, recentes, busca e filtros por rota.
- Ficha modular com árvore visual editável de runas, habilidades, variantes reais de build, itens principais e situacionais.
- Trilha de Compras com componentes, receitas e preços reais do Data Dragon, sem inventar receitas ausentes.
- Etiquetas de quando comprar e destaque de situacionais compatíveis com a composição inimiga.
- Envio da variante ao guia de compras e substituição de página de runas escolhida pelo usuário, com backup e confirmação.

### Histórico Completo

- Cards compactos com notas, colocações e conquistas/alertas calculados a partir das métricas reais disponíveis.
- Painel com Placar Geral, Gráficos e Resumo & IA; objetivos opcionais, dois times, builds, dano, ouro, farm e visão.
- Carregamento sob demanda com mensagens de erro específicas, retentativa e apresentação agrupada dos ícones.
- Resumo pós-partida e ações de um clique “Copiar p/ IA”, omitindo nicks e identificadores dos contextos automáticos.

### Coach In-Game v2 & Notch Overlay

- Cinco regras contextuais: preparação de objetivo com vantagem de equipamentos, compra pronta, marcos do adversário de rota, perfil marcante da composição inimiga e inimigo com forte sequência de abates.
- Deduplicação, intervalo mínimo, pausa/retomada e baseline ao entrar no meio de uma partida.
- Painel de compras com até três próximos itens, custo restante e barras de progresso de ouro.
- Notch superior preto com curvas suaves, título por categoria, largura ajustada à mensagem, animação sem flicker e passagem de cliques.

### Configurações & Primeiro Acesso

- Quatro sub-abas: Conta & API, Avisos & Coach, Overlay no Jogo e Desempenho & Sistema.
- Estúdio de Overlays compacto, ajustes avançados recolhidos e preferências sem controles duplicados.
- Boas-vindas com detecção automática da conta pelo cliente do LoL, entrada manual e acesso à Demonstração.
- Detector automático de patch via Data Dragon, atualização atômica do catálogo, aviso dispensável e indicação de builds editoriais baseadas em patch anterior.

### Segurança & Privacidade

- Armazenamento local em `%LOCALAPPDATA%\SetupCoach`, com preservação de contas, preferências e histórico nas atualizações do canal padrão.
- Servidor em loopback com token de sessão, verificações de Host/Origin, CSP e lista permitida de arquivos estáticos.
- TLS do cliente local validado com `certs/riotgames.pem`; chaves Riot protegidas pelo Windows.
- Sem captura de tela, leitura de memória do jogo ou inferência de posições ocultas. Dados de Demonstração separados dos reais.
- Sem servidor próprio de armazenamento e sem endosso, aprovação ou registro da Riot Games verificados. Consultas a Riot API, Data Dragon e outras fontes públicas continuam dependendo de rede e disponibilidade.

### Distribuição

- Versão do servidor, interface e instalador unificada em 1.0.0; FileVersion Windows 1.0.0.0.
- Pacote portátil limpo com auditoria, manifesto SHA-256 e smoke de primeiro acesso em diretório temporário.
- Instalador Windows x64 com AppId padrão preservado e bootstrapper Microsoft WebView2. O instalador do projeto não possui assinatura digital.

## Histórico anterior

A versão 1.0.0 consolida a evolução da base pessoal 0.22.0 e das tarefas D08.5.53–D08.5.147. Os registros históricos anteriores permanecem no repositório; não representam novos recursos ou versões de dados editoriais.
