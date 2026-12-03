"""Curadoria em PT-BR das notas oficiais. Atualize metadados e blocos juntos."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from functools import lru_cache
from html import unescape
from http.client import HTTPException
import json
import re
from threading import Lock
from time import monotonic
from urllib.parse import urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener
from xml.etree import ElementTree


PATCH = '26.23'
CLIENT_PATCH = '16.23'
PUBLISHED_AT = '2026-11-17'
PATCH_SCHEDULE_START = date(2026, 11, 18)
PATCH_26_24_START = date(2026, 12, 9)
PATCH_CYCLE_DAYS = 14
OFFICIAL_NEWS_URL = 'https://www.leagueoflegends.com/pt-br/news/game-updates/'
RIOT_NEWS_URL = 'https://www.leagueoflegends.com/pt-br/news/'
RIOT_ARTICLES_CACHE_SECONDS = 3 * 60 * 60
_riot_articles_lock = Lock()
_riot_articles_cache = []
_riot_articles_retry_at = 0
YOUTUBE_CHANNELS = (
    ('UC6Xqz2pm50gDCORYztqhDpg', 'League of Legends Brasil'),
    ('UC2t5bjwHdUX4vM2g8TRDq5g', 'League of Legends'),
)
YOUTUBE_VIDEO_ID = r'[A-Za-z0-9_-]{11}'
YOUTUBE_CACHE_SECONDS = 3 * 60 * 60
_YOUTUBE_NAMESPACES = {'atom': 'http://www.w3.org/2005/Atom', 'yt': 'http://www.youtube.com/xml/schemas/2015'}
_youtube_feed_lock = Lock()
_youtube_feed_cache = {}
_youtube_feed_retry_at = 0


class _NoEditorialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _download_editorial(url, maximum, accept, user_agent='SOMON'):
    request = Request(url, headers={'Accept': accept, 'User-Agent': user_agent})
    with build_opener(_NoEditorialRedirect()).open(request, timeout=4) as response:
        data = response.read(maximum + 1)
        if len(data) > maximum:
            raise ValueError('Resposta excede o limite.')
        return response.headers.get_content_type(), data


def _read_riot_articles():
    _, content = _download_editorial(RIOT_NEWS_URL, 2 * 1024 * 1024, 'text/html', 'Mozilla/5.0')
    embedded = re.search(r"""<script\b[^>]*\bid=["']__NEXT_DATA__["'][^>]*>(.*?)</script\s*>""",
                         content.decode('utf-8'), re.DOTALL)
    if not embedded:
        raise ValueError('Dados de notícias da Riot ausentes.')
    blades = json.loads(embedded[1])['props']['pageProps']['page']['blades']
    articles = {}
    for blade in blades:
        for row in blade.get('items', []):
            if not isinstance(row, dict):
                continue
            title = row.get('title')
            action = row.get('action') or {}
            link = (action.get('payload') or {}).get('url')
            if not isinstance(title, str) or not title.strip() or not isinstance(link, str):
                continue
            url = urljoin(RIOT_NEWS_URL, link)
            try:
                target = urlsplit(url)
            except ValueError:
                continue
            if (target.scheme != 'https' or target.netloc not in {'leagueoflegends.com', 'www.leagueoflegends.com'}
                    or not target.path.startswith('/pt-br/news/') or target.path == '/pt-br/news/'):
                continue
            category = (row.get('category') or {}).get('title') or 'Notícias'
            summary = (row.get('description') or {}).get('body') or ''
            description = ' '.join(unescape(re.sub(r'<[^>]+>', ' ', summary)).split())
            published = row.get('publishedAt') or ''
            try:
                published = datetime.fromisoformat(published).isoformat()
            except ValueError:
                published = ''
            articles.setdefault(url, {'title': title.strip(), 'category': category,
                                      'description': description, 'published_at': published, 'url': url})
    return sorted(articles.values(), key=lambda row: row['published_at'], reverse=True)[:6]


def riot_articles():
    global _riot_articles_cache, _riot_articles_retry_at
    with _riot_articles_lock:
        if monotonic() >= _riot_articles_retry_at:
            try:
                articles = _read_riot_articles()
            except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
                articles = []
            if articles:
                _riot_articles_cache = articles
            _riot_articles_retry_at = monotonic() + (RIOT_ARTICLES_CACHE_SECONDS if articles else 60)
        return list(_riot_articles_cache)


def _youtube_channel_videos(channel):
    channel_id, name = channel
    _, xml = _download_editorial(f'https://www.youtube.com/feeds/videos.xml?channel_id={channel_id}',
                               512 * 1024, 'application/atom+xml')
    if b'<!DOCTYPE' in xml.upper() or b'\x00' in xml:
        raise ValueError('Feed do YouTube inválido.')
    feed = ElementTree.fromstring(xml)
    if feed.tag != '{http://www.w3.org/2005/Atom}feed':
        raise ValueError('Feed do YouTube inválido.')
    videos = []
    for entry in feed.findall('atom:entry', _YOUTUBE_NAMESPACES):
        video_id = entry.findtext('yt:videoId', '', _YOUTUBE_NAMESPACES)
        title = entry.findtext('atom:title', '', _YOUTUBE_NAMESPACES).strip()
        published_at = entry.findtext('atom:published', '', _YOUTUBE_NAMESPACES)
        link = entry.find('atom:link[@rel="alternate"]', _YOUTUBE_NAMESPACES)
        if not re.fullmatch(YOUTUBE_VIDEO_ID, video_id) or not title:
            continue
        if '#shorts' in title.casefold() or (link is not None and '/shorts/' in link.get('href', '')):
            continue
        try:
            published = datetime.fromisoformat(published_at)
        except ValueError:
            continue
        if published.utcoffset() is None:
            continue
        videos.append((published, {
            'video_id': video_id, 'title': title, 'channel': name, 'published_at': published_at,
            'url': f'https://www.youtube.com/watch?v={video_id}',
            'thumb_url': f'/api/youtube-thumb/{video_id}.jpg',
        }))
    return videos


def youtube_videos():
    """Serve até oito vídeos e conserva a última resposta de cada canal."""
    global _youtube_feed_retry_at
    with _youtube_feed_lock:
        if monotonic() >= _youtube_feed_retry_at:
            failed = False
            with ThreadPoolExecutor(max_workers=len(YOUTUBE_CHANNELS)) as pool:
                jobs = {channel: pool.submit(_youtube_channel_videos, channel) for channel in YOUTUBE_CHANNELS}
                for channel, job in jobs.items():
                    try:
                        _youtube_feed_cache[channel] = job.result()
                    except (OSError, HTTPException, ElementTree.ParseError, ValueError):
                        failed = True
            _youtube_feed_retry_at = monotonic() + (60 if failed else YOUTUBE_CACHE_SECONDS)
        ranked = sorted((entry for rows in _youtube_feed_cache.values() for entry in rows),
                        key=lambda entry: entry[0], reverse=True)
        unique = {}
        for _, video in ranked:
            unique.setdefault(video['video_id'], video)
        return list(unique.values())[:8]


@lru_cache(maxsize=64)
def youtube_thumbnail(video_id):
    if not re.fullmatch(YOUTUBE_VIDEO_ID, video_id):
        raise ValueError('Vídeo inválido.')
    content_type, data = _download_editorial(f'https://i.ytimg.com/vi/{video_id}/hqdefault.jpg',
                                           256 * 1024, 'image/jpeg')
    if content_type != 'image/jpeg' or not data.startswith(b'\xff\xd8\xff'):
        raise ValueError('Miniatura inválida.')
    return data


def _official_notes_url(patch):
    return f'{OFFICIAL_NEWS_URL}league-of-legends-patch-{patch.replace(".", "-")}-notes/'


SOURCE_URL = _official_notes_url(PATCH)


def patch_schedule(client_patch=None, now=None):
    """Projeta o calendário a partir da janela de 26.23."""
    today = date.today() if now is None else now.date() if isinstance(now, datetime) else now
    if today < PATCH_26_24_START:
        started, next_date = PATCH_SCHEDULE_START, PATCH_26_24_START
    else:
        windows = (today - PATCH_26_24_START).days // PATCH_CYCLE_DAYS
        started = PATCH_26_24_START + timedelta(days=windows * PATCH_CYCLE_DAYS)
        next_date = started + timedelta(days=PATCH_CYCLE_DAYS)

    def patch_for(start):
        if start == PATCH_SCHEDULE_START:
            return PATCH
        if start.year == PATCH_26_24_START.year:
            number = 24 + (start - PATCH_26_24_START).days // PATCH_CYCLE_DAYS
        else:
            number = (start - date(start.year, 1, 1)).days // PATCH_CYCLE_DAYS + 1
        return f'{start.year % 100:02}.{number:02}'

    next_patch = patch_for(next_date)
    elapsed = max(0, (today - started).days)
    remaining = (next_date - today).days
    cycle_days = (next_date - started).days
    if today == started and started != PATCH_SCHEDULE_START:
        status = 'Troca prevista hoje'
    elif remaining == 1:
        status = 'Troca amanhã'
    else:
        status = f'Faltam {remaining} dias para o patch {next_patch}'
    return {
        'current_patch': patch_for(started),
        'client_patch': '.'.join((client_patch or CLIENT_PATCH or PATCH).split('.')[:2]),
        'next_patch': next_patch, 'started_at': started.isoformat(), 'next_patch_at': next_date.isoformat(),
        'days_remaining': remaining, 'days_elapsed': elapsed, 'cycle_days': cycle_days,
        'progress_pct': round(elapsed / cycle_days * 100),
        'status_label': status,
        'disclaimer': ('Data do patch 26.24 publicada pela Riot.' if started == PATCH_SCHEDULE_START
                       else 'Estimativa baseada no ciclo quinzenal da Riot às quartas-feiras.'),
    }


def patch_news(schedule):
    current, upcoming = schedule['current_patch'], schedule['next_patch']
    day, month, year = schedule['next_patch_at'].split('-')[::-1]
    cards = [{
        'title': 'League of Legends Brasil (Riot Brasil)', 'category': 'Canal Oficial · Riot Brasil',
        'description': 'Atualizações em vídeo, Dev Updates, trailers e novidades oficiais.',
        'url': 'https://www.youtube.com/@leagueoflegends_br/videos', 'official': True, 'theme': 'official',
    }]
    for title, category, theme, description in [
        (f'Resumo do Patch {current}', 'Resumo do Patch', 'summary', 'Confira as principais mudanças do patch.'),
        (f'Análise de Buffs e Nerfs {current}', 'Buffs e Nerfs', 'balance', 'Veja quais campeões e itens ganharam ou perderam força.'),
        (f'Tier List e Meta do Patch {current}', 'Tier List / Meta', 'meta', 'Explore tendências de picks e builds.'),
        (f'Novidades do PBE · Patch {upcoming}', 'PBE / Próximo Patch', 'pbe', 'Acompanhe o que está em teste para a próxima atualização.'),
    ]:
        query = urlencode({'search_query': f'LoL {title}'})
        cards.append({'title': title, 'category': category, 'theme': theme, 'description': description,
                      'url': f'https://www.youtube.com/results?{query}'})
    year, number = map(int, current.split('.'))
    previous = []
    for index in range(6):
        if number == 0:
            year -= 1
            last = patch_schedule(now=date(2000 + year, 12, 31))['current_patch']
            number = int(last.split('.')[1])
        patch = f'{year:02}.{number:02}'
        previous.append({'patch': patch, 'label': f'Patch {patch}' + (' (Atual)' if index == 0 else ''),
                         'is_current': index == 0, 'url': _official_notes_url(patch)})
        number -= 1
    return {
        'official_news_url': OFFICIAL_NEWS_URL,
        'highlights': [
            {'title': 'Patch atual', 'description': f'Patch {current} no calendário estimado.'},
            {'title': 'Próximo patch', 'description': f'Patch {upcoming} previsto para {day}/{month}/{year}.'},
            {'title': 'Notícias oficiais', 'description': 'Confira notas, anúncios e atualizações da Riot em português.'},
        ],
        'youtube_cards': cards,
        'previous_patches': previous,
    }


def _entry(name, kind, mode, summary, *changes, champion_id=None, item_id=None, rune_id=None):
    row = {'name': name, 'kind': kind, 'mode': mode, 'summary': summary, 'changes': list(changes)}
    if champion_id is not None:
        row.update(champion_id=champion_id, champion_name=name)
    if item_id is not None:
        row.update(item_id=item_id, icon_path=f'/assets/game/match-item/{CLIENT_PATCH}/{item_id}.png')
    if rune_id is not None:
        row.update(rune_id=rune_id, icon_path=f'/assets/game/perk/{rune_id}.png')
    return row


def _champion(cid, name, kind, mode, summary, *changes):
    return _entry(name, kind, mode, summary, *changes, champion_id=cid)


def notes():
    """Cada entrada separa o efeito prático dos valores antes/depois."""
    return {
        'patch': PATCH, 'client_patch': CLIENT_PATCH, 'published_at': PUBLISHED_AT,
        'source': 'Riot Games', 'source_url': SOURCE_URL,
        'buffs': [
            _champion(1, 'Annie', 'buff', 'RIFT', 'Tibbers dura mais e pressiona melhor nas lutas, sobretudo se Annie comprar vida.',
                      'R · Vida de Tibbers por nível: 1.150–3.500 → 1.275–4.000. Mantém 50% do PdH e ganha 150% da vida adicional.',
                      'R · Dano base por segundo da aura: 8/12/16 → 10/15/20.',
                      'R · Dano base dos ataques de Tibbers: 30/45/60 → 30/50/70.'),
            _champion(268, 'Azir', 'buff', 'RIFT', 'Os próprios ataques de Azir alcançam mais longe. Os soldados aplicam efeitos ao contato com mais força.',
                      'Alcance dos ataques básicos: 525 → 550. Alcance dos soldados inalterado.',
                      'W · Aproveitamento do DdA e de efeitos ao contato: 50% → 67%.'),
            _champion(432, 'Bardo', 'buff', 'RIFT', 'O Q bate mais forte, principalmente com itens de poder de habilidade.',
                      'Q · Dano base: 80/120/160/200/240 → 80/125/170/215/260.',
                      'Q · Coeficiente de PdH: 80% → 100%.'),
            _champion(81, 'Ezreal', 'buff', 'RIFT', 'Detonar o W e acertar a ultimate em campeões rende mais dano.',
                      'W · DdA adicional: 100% → 115%. PdH: 90% → 100%.',
                      'R contra campeões · Dano base: 350/550/750 → 350/600/850.',
                      'R contra campeões · DdA adicional: 100% → 110%. PdH: 110% → 120%.'),
            _champion(3, 'Galio', 'buff', 'RIFT', 'Investir em vida melhora ainda mais o escudo mágico, inclusive o concedido pelo R.',
                      'W e escudo do R · 7,5/9/10,5/12/13,5% → 8/11/14/17/20% da vida máxima de Galio.'),
            _champion(150, 'Gnar', 'buff', 'RIFT', 'Bumerangue e pedregulho ganham dano a partir dos itens de ataque.',
                      'Q Mini · Coeficiente de DdA: 125% → 135%.',
                      'Q Mega · Coeficiente de DdA: 140% → 150%.'),
            _champion(800, 'Mel', 'buff', 'RIFT', 'A barragem causa mais dano, e a reflexão protege e pune melhor conforme o W evolui.',
                      'Q · Projéteis seguintes: 5/10/15/20/25 + 8% PdH → 6/11/16/21/26 + 9% PdH.',
                      'Q · Dano máximo: 85/120/165/220/285 + 65/73/81/89/97% PdH → 90/126/172/228/294 + 70/79/88/97/106% PdH.',
                      'W · Escudo base: 50/80/110/140/170 → 50/90/130/170/210.',
                      'W · Retaliação base: 35/40/45/50/55 → 35/45/55/65/75.'),
            _champion(254, 'Vi', 'buff', 'RIFT', 'Evoluir o E aumenta o dano das trocas e da limpeza.',
                      'E · Dano base: 10/30/50/70/90 → 10/35/60/85/110.'),
            _champion(268, 'Azir', 'buff', 'ARENA', 'O W passa a aproveitar DdA adicional no Arena.',
                      'W · Coeficiente de DdA adicional: 0% → 30%.'),
            _champion(200, "Bel'Veth", 'buff', 'ARENA', 'Acumular a ultimate abre uma alternativa de PdH no Arena.',
                      'R · Coeficiente de PdH por acúmulo: 0% → 1%.'),
            _champion(117, 'Lulu', 'buff', 'ARENA', 'Cruzar os dois disparos do Q no mesmo alvo é mais recompensador.',
                      'Q · Segundo acerto: −25% → +25% de dano.'),
            _champion(147, 'Seraphine', 'buff', 'ARENA', 'Comprar PdH aumenta mais o dano do Q.',
                      'Q · Coeficiente de PdH: 40% → 50%.'),
            _champion(72, 'Skarner', 'buff', 'ARENA', 'Evoluir o W permite usá-lo mais vezes.',
                      'W · Recarga: 9/8,75/8,5/8,25/8 → 9/8/7/6/5 s.'),
            _champion(18, 'Tristana', 'buff', 'ARENA', 'O salto ganha mais dano em builds de PdH.',
                      'W · Coeficiente de PdH: 80% → 120%.'),
            _champion(83, 'Yorick', 'buff', 'ARENA', 'Os andarilhos ganham dano e perdem menos vida pelo modificador do modo.',
                      'Passiva · Coeficiente de DdA dos andarilhos: 15% → 20%. Penalidade de vida: 30% → 20%.'),
        ],
        'nerfs': [
            _champion(7, 'LeBlanc', 'nerf', 'RIFT', 'O combo com Q perde dano conforme LeBlanc acumula PdH.',
                      'Q · Coeficiente de PdH: 40% → 35%, tanto no impacto quanto na marca.'),
            _champion(11, 'Master Yi', 'nerf', 'RIFT', 'O Q aproveita menos DdA, com impacto especial nas builds de crítico.',
                      'Q · Coeficiente de DdA: 70% → 60%.',
                      'Q · Coeficiente máximo contra um alvo: 122,5% → 105% do DdA.'),
            _champion(134, 'Syndra', 'nerf', 'RIFT', 'Usar o E para atordoar custa mais mana e deixa uma janela maior no começo da partida.',
                      'E · Mana: 50 → 60.',
                      'E · Recarga: 15 s → 17/16,5/16/15,5/15 s.'),
            _champion(1, 'Annie', 'nerf', 'ARENA', 'A aura de Tibbers causa menos dano no Arena.',
                      'R · Dano base da aura: 15/20/25 → 10/15/20.'),
            _champion(201, 'Braum', 'nerf', 'ARENA', 'A passiva prende o alvo por menos tempo.',
                      'Passiva · Atordoamento: 1,25/1,5/1,75 → 1/1,25/1,5 s.'),
            _champion(31, "Cho'Gath", 'nerf', 'ARENA', 'Empilhar Banquete dá menos vida.',
                      'R · Vida por acúmulo: 100/150/200 → 80/120/160.'),
            _champion(141, 'Kayn', 'nerf', 'ARENA', 'O Q de Rhaast perde escalamento de dano contra alvos com muita vida.',
                      'Q de Rhaast · Coeficiente de DdA adicional ligado à vida máxima: 2,5 → 1,5.'),
            _champion(267, 'Nami', 'nerf', 'ARENA', 'O W perde dano e cura.',
                      'W · Dano base: 30 → 25. Cura base: 40 → 30. Coeficiente de PdH do dano: 65% → 50%.'),
            _champion(37, 'Sona', 'nerf', 'ARENA', 'O W cura menos com builds de PdH.',
                      'W · Coeficiente de PdH da cura: 30% → 20%.'),
            _champion(67, 'Vayne', 'nerf', 'ARENA', 'O terceiro ataque tira uma parcela menor da vida máxima do alvo.',
                      'W · Dano proporcional à vida máxima: 4/4,5/5/5,5/6% → 3/3,5/4/4,5/5%.'),
            _champion(8, 'Vladimir', 'nerf', 'ARENA', 'A passiva converte menos PdH em vida e menos vida em PdH.',
                      'Passiva · Multiplicador de PdH para vida: 160 → 130. Conversão de vida para PdH: 3,33% → 2%.'),
        ],
        'adjusted': [
            _champion(897, "K'Sante", 'adjusted', 'RIFT', 'O W normal ganha dano base e fica mais barato nos níveis altos. Na Forma Irrestrita, o bônus por carregar perde força.',
                      'W · Mana: 45/50/55/60/65 → 45.',
                      'W · Dano base: 45/75/105/135/165 → 45/85/125/165/205.',
                      'W na Forma Irrestrita · Bônus por carga: 10/27,5/45/62,5/80% → 10/26,25/42,5/58,75/75%.'),
            _champion(161, "Vel'Koz", 'adjusted', 'RIFT', 'A Riot corrigiu o total de dano indicado para o último nível da ultimate.',
                      'R · Total base por nível: 450/700/925 → 450/700/950.'),
            _champion(420, 'Illaoi', 'adjusted', 'RIFT', 'O W voltou a funcionar corretamente na interação com escudos de feitiço.',
                      'W · Corrigida a interação com escudo de feitiço ativo.'),
            _champion(91, 'Talon', 'adjusted', 'CLASSIC', 'A versão de 2011–2016 volta ao Classic com foco no combo de assassino.',
                      'E · Teleporte para trás do alvo e silêncio breve em inimigos.',
                      'R · Invisibilidade e lâminas que causam dano na ida e no retorno.'),
            _champion(77, 'Udyr', 'adjusted', 'CLASSIC', 'A versão antiga de Udyr volta com as posturas originais.',
                      'Alternar posturas acumula velocidade de ataque e movimento.',
                      'Tigre enfatiza ataques com dano ao longo do tempo e Fênix causa dano em área.'),
            _champion(6, 'Urgot', 'adjusted', 'CLASSIC', 'O Urgot original volta com projéteis teleguiados e troca de posição.',
                      'Q e E · A granada marca o alvo e permite que o Q o persiga.',
                      'R · Suprime o inimigo e troca de lugar com ele ao concluir a canalização.'),
            _champion(101, 'Xerath', 'adjusted', 'CLASSIC', 'A versão original volta como mago de cerco com alcance extra ao se fixar no chão.',
                      'W · Imobiliza Xerath em troca de penetração mágica e alcance.',
                      'R · Até três explosões em área antes da recarga.'),
            _champion(44, 'Taric', 'adjusted', 'ARENA', 'O atordoamento volta mais cedo nos primeiros níveis da habilidade e mais tarde nos últimos.',
                      'E · Recarga: 19/17,5/16/14,5/13 s → 16 s fixos.'),
        ],
        'items_runes': [
            _entry('Cicloespada Voltaica', 'nerf', 'RIFT', 'A ativação perde dano proporcional à vida atual do alvo.',
                   'Firmamento · Dano adicional nas duas variantes: 9% → 8% e 7% → 6% da vida atual do alvo.', item_id=6699),
            _entry('Diadema de Canções', 'buff', 'ARENA', 'A mana dá mais cura à Consonância.',
                   'Coeficiente de mana da cura: 0,8% → 1,6%.', item_id=222530),
            _entry('Manopla dos Glacinatas', 'buff', 'ARENA', 'A armadura adicional agora aumenta o dano da Lâmina Arcana.',
                   'Coeficiente de armadura adicional: 0% → 25%.', item_id=226662),
            _entry("Dente de Na'Shor", 'buff', 'ARENA', 'Potência de cura e escudo passa a contribuir para o efeito ao contato.',
                   'Mordida Icathiana · Coeficiente de potência de cura e escudo: 0% → 150%.', item_id=223115),
            _entry('Perplexidade', 'buff', 'ARENA', 'Agora ajuda a sustentar o gasto de mana.',
                   'Regeneração de mana base: 0% → 500%.', item_id=4015),
            _entry('Criarrunas', 'nerf', 'ARENA', 'Cada projétil aproveita menos PdH.',
                   'Coeficiente de PdH por projétil: 8% → 7%.', item_id=447108),
            _entry('Quimiotanque Turbo', 'nerf', 'ARENA', 'O efeito recupera menos vida.',
                   'Cura: 20% → 16% da vida máxima.', item_id=443079),
        ],
        'system': [
            _entry('Aceleração para campeões à distância', 'nerf', 'ARENA', 'A vantagem de recarga concedida pelo modo caiu pela metade.',
                   'Aceleração de habilidade adicional para campeões à distância: 20 → 10.'),
            _entry('Summoner’s Rift de inverno', 'adjusted', 'RIFT', 'A aparência de inverno voltou ao mapa.',
                   'Disponível durante o período do evento.'),
            _entry('Chat de voz em equipe', 'adjusted', 'SYSTEM', 'A Riot iniciou um teste regional de voz em equipe na seleção e durante a partida.',
                   'Teste na América do Norte e na Oceania, fora do Classic.',
                   'Microfone com botão para falar. Honra abaixo de 3 ou restrição de voz permite apenas ouvir.'),
            _entry('Música interativa da DJ Sona', 'adjusted', 'SYSTEM', 'A música volta a ganhar camadas conforme Sona lança habilidades.',
                   'Ao morrer, as camadas somem. Usar habilidades volta a adicioná-las.',
                   'O R nos níveis 6, 11 e 16 muda a intensidade da música.'),
            _entry('Limite de downloads de replays', 'adjusted', 'SYSTEM', 'O limite de downloads passou de horário a diário.',
                   '10 por hora → 50 por dia.'),
            _entry('Votação por sabotagem da seleção', 'adjusted', 'RIFT', 'A partida pode ser encerrada por votação após a confirmação de sabotagem na seleção.',
                   'A votação é iniciada quando a confirmação ocorre em até 60 s após o começo da partida.'),
        ],
        'aram': [
            _champion(429, 'Kalista', 'nerf', 'ARAM', 'Bate menos e perde a redução de dano recebido na Ponte.',
                      'Dano causado: 110% → 105%. Dano recebido: 90% → 100%.'),
            _champion(63, 'Brand', 'buff', 'CAOS', 'Fica menos vulnerável quando o inimigo consegue alcançá-lo.',
                      'Dano recebido: 110% → 105%.'),
            _champion(245, 'Ekko', 'nerf', 'CAOS', 'Tem menos proteção contra controle de grupo.',
                      'Tenacidade: 20% → 10%.'),
            _champion(887, 'Gwen', 'nerf', 'CAOS', 'Recebe mais dano nas lutas.',
                      'Dano recebido: 100% → 105%.'),
            _champion(24, 'Jax', 'nerf', 'CAOS', 'Perde o bônus de dano e a redução de dano recebido.',
                      'Dano causado: 105% → 100%. Dano recebido: 97% → 100%.'),
            _champion(99, 'Lux', 'buff', 'CAOS', 'A penalidade do escudo foi removida.',
                      'Escudo: 80% → 100%.'),
            _champion(15, 'Sivir', 'buff', 'CAOS', 'O dano de Sivir foi parcialmente recuperado e ela recebe menos dano.',
                      'Dano causado: 93% → 95%. Dano recebido: 105% → 100%.'),
            _champion(157, 'Yasuo', 'nerf', 'CAOS', 'Perde a velocidade de ataque extra do modo.',
                      'Bônus sobre a velocidade de ataque total: 2,5% → 0%.'),
            _champion(777, 'Yone', 'nerf', 'CAOS', 'Perde o bônus de dano e a redução de dano recebido.',
                      'Dano causado: 105% → 100%. Dano recebido: 97% → 100%.'),
            _champion(904, 'Zaahen', 'nerf', 'CAOS', 'Recebe mais dano durante as lutas.',
                      'Dano recebido: 100% → 105%.'),
            _champion(115, 'Ziggs', 'buff', 'CAOS', 'A penalidade de dano recebido ficou menor.',
                      'Dano recebido: 120% → 110%.'),
            _entry('Novos aprimoramentos de tanque', 'adjusted', 'CAOS', 'Quatro opções novas para resistir a dano ou se manter na linha de frente.',
                   'Fortalecido: +20 de armadura e +25% de armadura adicional.',
                   'Guarda Mística: +20 de resistência mágica e +25% de resistência mágica adicional.',
                   'Hora da Geleca: explosões mágicas periódicas. Acertar campeões deixa gosma que cura ao ser coletada.',
                   'Presença Inabalável: armadura, resistência mágica e tenacidade, com bônus maior abaixo de 40% da vida máxima.'),
            _entry('O Boom e o Grave', 'nerf', 'CAOS', 'O aprimoramento causa menos dano, inclusive com builds de DdA ou PdH.',
                   'Dano: 50–200 + 50% DdA + 30% PdH → 50–175 + 40% DdA + 25% PdH.'),
            _entry('Abelhas Ricocheteantes', 'nerf', 'CAOS', 'Os ricochetes ganharam um multiplicador fixo, com teto menor.',
                   'Parcela do dano do ataque básico: 50–100% → 60%.'),
            _entry('Salvação', 'buff', 'CAOS', 'O aprimoramento fica disponível mais vezes.',
                   'Recarga: 90 → 70 s.'),
            _entry('Novos Headliners', 'adjusted', 'CAOS', 'Quatro bônus de equipe entram na rotação.',
                   'Fliperama: eliminações rendem emblemas. Gaste 4 para ressuscitar.',
                   'Galante: aprimoramentos dão ouro extra.',
                   'La Ilusión: recolha velas de aliados abatidos para conceder escudos em área.',
                   'Maestro: escolha entre 4 aprimoramentos.'),
            _entry('True Damage e Superfãs', 'adjusted', 'CAOS', 'A Bigorna Prismática tem limite, e Superfãs acelera a evolução de nível.',
                   'True Damage: até 1 Bigorna Prismática por equipe por partida.',
                   'Superfãs · Bônus de experiência: 30% → 60%.'),
            _entry('Barricadas das torres', 'adjusted', 'CAOS', 'Torres duram mais e pagam ouro conforme as barricadas são rompidas.',
                   'Torres: 120 de armadura e 120 de resistência mágica, sem redução com o tempo.',
                   'Torres externas e de inibidor: vida dividida em terços. Cada barricada rende 100 de ouro compartilhado.',
                   'Ao perder uma barricada, a torre ganha entre 60 e 80 de resistências por campeão inimigo próximo.'),
            _entry('Flechatroz de Yun Tal', 'adjusted', 'CAOS', 'Arma do Destino volta a aumentar o crítico do item.',
                   'Corrigida a interação com o aprimoramento Arma do Destino.', item_id=3032),
            _entry('Axioma Arcano', 'adjusted', 'CAOS', 'O aprimoramento só restitui tempo de ultimates que já entraram em recarga.',
                   'Corrigida a restituição para ultimates que ainda estavam disponíveis.'),
        ],
    }


def rift_champion_changes(detected_patch=None):
    """Project the current curated notes without loading news or history."""
    data = notes()
    if detected_patch:
        current = '.'.join(detected_patch.split('.')[:2]) in (data['patch'], data['client_patch'])
    else:
        current = patch_schedule()['current_patch'] == data['patch']
    return {
        'patch': data['patch'] if current else None,
        'champion_changes': [
            {key: row[key] for key in ('champion_id', 'name', 'kind', 'summary')}
            for group in ('buffs', 'nerfs', 'adjusted') for row in data[group]
            if row.get('champion_id') and row['mode'] == 'RIFT'
        ] if current else [],
    }


def most_played(matches, champion_ids, champion_aliases, normalize_name, limit=5):
    """Conta partidas completas, inclusive as que não têm KDA salvo."""
    counts, seen = Counter(), set()
    for row in matches:
        if (not isinstance(row, dict) or row.get('completed') is not True or any(
                str(row.get(key, '')).casefold() == 'demo' for key in ('mode', 'source', 'game_mode'))):
            continue
        match_id = row.get('match_id') or row.get('id')
        if isinstance(match_id, str) and match_id in seen:
            continue
        cid = row.get('champion_id')
        if type(cid) is not int or cid not in champion_ids:
            cid = champion_aliases.get(normalize_name(row.get('champion')))
        if cid is not None:
            counts[cid] += 1
            if isinstance(match_id, str):
                seen.add(match_id)
    return [{'champion_id': cid, 'games': games} for cid, games in counts.most_common(limit)]
