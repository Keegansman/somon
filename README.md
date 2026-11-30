# Setup Coach Local · v1.0.0

Assistente local para League of Legends no Windows. Reúne seu desempenho, preparação de campeões, leitura do Draft e acompanhamento da partida em uma interface própria, com avisos silenciosos e overlays opcionais.

O aplicativo usa Python com biblioteca padrão e HTML/CSS/JavaScript sem etapa de build. Não exige serviço de IA para funcionar.

## Recursos

- **Dashboard pessoal:** perfil, classificação, evolução, campeões jogados, maestrias, partidas recentes e companheiros frequentes.
- **Draft Inteligente:** Raio-X dos dois times, counters/sinergias disponíveis, histórico pessoal e preparação rápida com variantes de build e runas.
- **Durante a partida:** cinco estágios integrados, TAB dos dois times, objetivos observados, balança de equipamentos, gráficos no tempo, compras e plano de confronto.
- **Campeões:** catálogo de 173 campeões, árvore visual de runas, habilidades, itens situacionais e Build Path com receitas e preços do Data Dragon.
- **Histórico:** placares completos, gráficos, notas locais, conquistas e resumos para copiar a uma IA sem identificadores pessoais no contexto automático.
- **Coach e overlays:** regras contextuais com cooldown, painel de itens e Notch de avisos, com passagem de cliques.
- **Primeiro acesso:** conta detectada pelo cliente do LoL, entrada manual ou Demonstração. O catálogo oficial é atualizado em segundo plano quando um patch novo é detectado.

Notas, MVP/ACE e sugestões são cálculos ou conteúdo editorial local; não são avaliações oficiais nem garantia de desempenho. Dados indisponíveis são apresentados como ausentes, sem estatísticas inventadas.

## Requisitos

- Windows 10/11 **x64**.
- .NET Framework 4.6.2 ou superior e Microsoft WebView2 Evergreen. O instalador verifica os pré-requisitos e pode instalar o WebView2 com o bootstrapper Microsoft; esse passo requer internet.
- Cliente do League of Legends aberto e autenticado para detecção LCU, Draft e recursos ao vivo.
- Internet e chave Riot válida para as consultas que dependem da Riot API. A Demonstração e as builds locais podem ser consultadas sem essa chave; dados e imagens ainda não armazenados podem exigir rede.

Python está incluído no pacote Windows. Não é necessário instalar pip, Node.js ou Ollama para usar o aplicativo. Ollama é opcional e local, com controles próprios para análises pós-partida.

## Instalar

1. Obtenha `SetupCoach-1.0.0-Windows-x64-Setup.exe` na seção Releases deste repositório e confira o SHA-256 disponibilizado junto ao arquivo.
2. Encerre o Setup Coach pelo painel ou pela bandeja antes de atualizar; o X pode apenas recolher a janela.
3. Execute o instalador e siga o assistente. O atalho da Área de Trabalho é opcional.
4. Abra o LoL e faça login. No primeiro acesso, o Setup Coach identifica a conta pelo cliente; também é possível informar o Riot ID manualmente ou explorar a Demonstração.

O instalador do projeto não está assinado digitalmente. O componente WebView2 incluído é o bootstrapper assinado da Microsoft.

Atualizações do canal padrão mantêm o AppId `C7391640-1DB0-4D85-A7EA-5C25C6430FA4` e os dados de `%LOCALAPPDATA%\SetupCoach`. Versões pessoais antigas têm identidades e pastas próprias e podem permanecer instaladas separadamente; seus dados não são migrados automaticamente para o canal padrão. Não apague essas pastas ao remover uma instalação antiga.

### Versão portátil

Extraia todo o `SetupCoach-Local.zip` e abra `SetupCoach-Local\INICIAR.bat`. Ela usa a mesma pasta de dados do canal padrão. Não execute o aplicativo de dentro do ZIP.

## Executar a partir do código-fonte

Com o runtime portátil e o host Windows já preparados na pasta do projeto:

```powershell
.\INICIAR.bat
# Ou iniciar diretamente pelo Python incluído:
.\runtime\python.exe server.py
```

Se o checkout não incluir os binários, use Python 3.14 x64 instalado e abra o painel no navegador:

```powershell
py -3.14 server.py --browser
```

A janela nativa depende do host compilado e das DLLs WebView2. Os binários gerados e o runtime portátil não são versionados no Git. Instruções de empacotamento: [packaging/README.md](packaging/README.md).

## Privacidade e limites

Contas, preferências, histórico SQLite e caches ficam **neste computador**, em `%LOCALAPPDATA%\SetupCoach`. A aplicação não possui servidor próprio para armazenar esses dados; consultas ao cliente local, Riot API, Data Dragon e fontes públicas têm finalidades e requisitos de rede distintos.

O painel usa servidor em loopback com token de sessão, Host/Origin, CSP e arquivos estáticos permitidos. O TLS do cliente local é validado com `certs/riotgames.pem`. O aplicativo não captura a tela, não lê memória do jogo e não revela posições ocultas.

A edição de runas substitui somente uma página escolhida por você, com backup antes da escrita e confirmação. A Demonstração não escreve runas no cliente nem mistura partidas simuladas com o histórico real. Contextos automáticos para IA omitem nicks e identificadores; revise qualquer pergunta livre antes de compartilhar o texto fora do aplicativo.

**Projeto independente, sem vínculo ou endosso da Riot Games. Aprovação, registro e conformidade para distribuição pública não foram verificados.** A LCU é uma interface sem suporte oficial e pode mudar. Disponibilidade de partidas, dados e imagens depende das fontes correspondentes.

## Validação e desenvolvimento

```powershell
.\runtime\python.exe -m unittest discover -s tests -v
.\runtime\python.exe -B packaging/build_portable.py --smoke
```

Os testes usam dados de prova e diretórios temporários. O smoke do pacote não grava na conta real. O build recusa sobrescrever saídas existentes; preserve a distribuição anterior antes de gerar outra.

Veja as entregas da versão em [CHANGELOG.md](CHANGELOG.md). Licenças e fontes dos componentes: [NOTICE.txt](NOTICE.txt), `runtime/LICENSE.txt` e `desktop/licenses/` no pacote Windows.
