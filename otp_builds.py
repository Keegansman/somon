"""Read-only OTP and professional reference builds, cached locally for twelve hours."""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor, wait as wait_futures
from gzip import GzipFile
from hashlib import sha256
from http.client import HTTPException, HTTPSConnection
from io import BytesIO
import json
import logging
from pathlib import Path
import re
import ssl
from threading import Lock, RLock
import time
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from zlib import error as ZlibError


SOURCE = 'OneTricks.gg'
PRO_SOURCE = 'Probuild.gg'
_ORIGIN = 'https://www.onetricks.gg'
_PRO_ORIGIN = 'https://www.probuild.gg'
_TEAM_LOGO_BASE = 'https://d3liizu15b1tmi.cloudfront.net/probuild/teams/'
TEAM_LOGO_FILENAME = r'[a-z0-9][a-z0-9_-]{0,95}\.png'
_TEAM_LOGO_IMG = re.compile(rb'<img\b[^<>]*\ssrc=["\']('
                            + re.escape(_TEAM_LOGO_BASE.encode('ascii'))
                            + TEAM_LOGO_FILENAME.encode('ascii') + rb')["\']')
_TEAM_LOGO_MAX_BYTES = 256 * 1024
_ROLES = {'TOP': 'top', 'JUNGLE': 'jungle', 'MID': 'mid', 'ADC': 'bot', 'SUPPORT': 'supp'}
_ROLE_ALIASES = {
    **{role: role for role in _ROLES},
    'BOT': 'ADC', 'BOTTOM': 'ADC', 'SUP': 'SUPPORT', 'SUPP': 'SUPPORT',
    'UTILITY': 'SUPPORT', 'MIDDLE': 'MID', 'JGL': 'JUNGLE',
}
_TIERS = ('Challenger', 'Grandmaster', 'Master')
_PRO_TIERS = _TIERS + ('Diamond', 'Emerald', 'Platinum', 'Gold', 'Silver', 'Bronze', 'Iron')
_STYLES = {8000, 8100, 8200, 8300, 8400}
_SHARDS = ({5008, 5005, 5007}, {5008, 5010, 5002, 5003, 5001}, {5011, 5001, 5002, 5003, 5013})
_TRINKETS = {3340, 3363, 3364}
_NEXT_DATA = re.compile(rb'<script\b[^>]*\bid=["\']__NEXT_DATA__["\'][^>]*>(.*?)</script>', re.S)
_TTL = 12 * 3600
_EMPTY_RETRY_SECONDS = 20
_MAX_PAGE = 3 * 1024 * 1024
_PAGE_TIMEOUT = 4.5
_PAGE_HEADERS = {'Accept': 'text/html', 'Accept-Encoding': 'gzip', 'User-Agent': 'Mozilla/5.0'}
_HOSTS = {_ORIGIN: 'www.onetricks.gg', _PRO_ORIGIN: 'www.probuild.gg'}
_IDLE_CONNECTIONS = {origin: [] for origin in _HOSTS}
_CONNECTION_LOCK = Lock()
_TLS_CONTEXT = ssl.create_default_context()
_TLS_CONTEXT.set_alpn_protocols(['http/1.1'])
_SOURCE_WORKERS = 2
_LOG = logging.getLogger(__name__)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


_OPENER = build_opener(ProxyHandler({}), _NoRedirect())


def _obj(value):
    return value if isinstance(value, dict) else {}


def _array(value):
    return value if isinstance(value, list) else []


def _rift_role(value):
    return _ROLE_ALIASES.get(value.strip().upper()) if isinstance(value, str) else None


def normalize_otp_role(value):
    """Normalize the request to a ranked lane or a lookup of the source's main lane."""
    if value is None or (isinstance(value, str) and value.strip().upper() in ('', 'AUTO', 'ARAM')):
        return 'AUTO'
    return _rift_role(value)


def _id(value):
    if isinstance(value, str) and re.fullmatch(r'[1-9][0-9]{0,5}', value):
        value = int(value)
    return value if type(value) is int and 1 <= value <= 999999 else None


def _ids(value, minimum, maximum, unique=False):
    ids = [_id(item) for item in _array(value)]
    if minimum <= len(ids) <= maximum and None not in ids and (not unique or len(ids) == len(set(ids))):
        return ids
    return []


def team_logo_filename(url):
    if isinstance(url, str) and url.startswith(_TEAM_LOGO_BASE):
        filename = url[len(_TEAM_LOGO_BASE):]
        if re.fullmatch(TEAM_LOGO_FILENAME, filename):
            return filename
    return None


def _published_team_logo(raw, profile):
    pro = _obj(_obj(profile.get('proProfile')).get('proData'))
    team = _team_name(pro.get('current_team'))
    if not team:
        return None
    for field in ('team_logo', 'teamLogo', 'current_team_logo'):
        if team_logo_filename(pro.get(field)):
            return pro[field]
    # Probuild.gg renders team images with empty alt text. Confirm the image
    # is actually published for the team's slug, rather than assuming it exists.
    slug = re.sub(r'[^a-z0-9]+', '_', team.lower()).strip('_')
    candidate = f'{_TEAM_LOGO_BASE}{slug}.png'
    if team_logo_filename(candidate) and candidate.encode('ascii') in _TEAM_LOGO_IMG.findall(raw):
        return candidate
    return None


def _page_bytes(origin, path, deadline, allow_external):
    # Each request owns its connection until the response is fully read.
    request_deadline = min(deadline, time.monotonic() + _PAGE_TIMEOUT)
    for attempt in range(2):
        remaining = request_deadline - time.monotonic()
        if remaining <= 0 or not allow_external():
            return b''
        connection = None
        if not attempt:
            with _CONNECTION_LOCK:
                idle = _IDLE_CONNECTIONS[origin]
                while idle:
                    saved_at, candidate = idle.pop()
                    if time.monotonic() - saved_at < 15:
                        connection = candidate
                        break
                    candidate.close()
        reused = connection is not None
        if not reused:
            connection = HTTPSConnection(_HOSTS[origin], timeout=remaining, context=_TLS_CONTEXT)
        keep = False
        try:
            connection.timeout = remaining
            if connection.sock is not None:
                connection.sock.settimeout(remaining)
            connection.request('GET', path, headers=_PAGE_HEADERS)
            with connection.getresponse() as response:
                if response.status != 200 or response.headers.get_content_type() != 'text/html':
                    return b''
                raw = response.read(_MAX_PAGE + 1)
                keep = len(raw) <= _MAX_PAGE and not response.will_close and connection.sock is not None
                if response.getheader('Content-Encoding', '').lower() == 'gzip' and len(raw) <= _MAX_PAGE:
                    with GzipFile(fileobj=BytesIO(raw)) as compressed:
                        raw = compressed.read(_MAX_PAGE + 1)
                return raw
        except (HTTPException, OSError):
            if not reused:
                return b''
        finally:
            if keep:
                with _CONNECTION_LOCK:
                    if len(_IDLE_CONNECTIONS[origin]) < 8:
                        _IDLE_CONNECTIONS[origin].append((time.monotonic(), connection))
                    else:
                        connection.close()
            else:
                connection.close()
    return b''


def _read_page(path, page, deadline, allow_external, *, query, origin=_ORIGIN):
    try:
        raw = _page_bytes(origin, path, deadline, allow_external)
        match = _NEXT_DATA.search(raw) if len(raw) <= _MAX_PAGE else None
        if match:
            data = _obj(json.loads(match[1]))
            params = _obj(data.get('query'))
            if data.get('page') == page and all(
                (_rift_role(params.get(key)) == _rift_role(value) if key == 'role' else params.get(key) == value)
                for key, value in query.items()
            ):
                props = _obj(_obj(data.get('props')).get('pageProps'))
                if origin == _PRO_ORIGIN and page == '/pro/[id]':
                    props['team_logo'] = _published_team_logo(raw, props)
                return props
    except (HTTPException, OSError, EOFError, ZlibError, ValueError, TypeError, RecursionError):
        pass
    return {}


def _top(value):
    """The source orders published [value, frequency] pairs by usage."""
    rows = _array(value)
    row = _array(rows[0]) if rows else []
    return row[0] if row else None


def _ordered_runes(stats, styles):
    keystone = _id(_top(stats.get('popKeystone')))
    entries = _array(_obj(stats.get('popRunes')).get(str(keystone)))
    shards = _ids(stats.get('popStat'), 3, 3)
    if not shards or any(shard not in allowed for shard, allowed in zip(shards, _SHARDS)):
        return None
    for entry in entries[:10]:
        if not isinstance(entry, list) or len(entry) != 3:
            continue
        perks, trees = _ids(entry[0], 6, 6, True), _ids(entry[2], 3, 3, True)
        if not perks or not trees or not keystone or trees[2] != keystone:
            continue
        primary, secondary = trees[:2]
        if primary not in _STYLES or secondary not in _STYLES:
            continue
        selected = set(perks)
        main_slots = _array(_obj(styles.get(str(primary))).get('slots'))
        sub_slots = _array(_obj(styles.get(str(secondary))).get('slots'))
        if len(main_slots) != 4 or len(sub_slots) != 4:
            continue
        slots = [selected & {_obj(rune).get('id') for rune in _array(_obj(slot).get('runes'))
                             if type(_obj(rune).get('id')) is int}
                 for slot in main_slots + sub_slots[1:]]
        if any(len(slot) != 1 for slot in slots[:4]) or any(len(slot) > 1 for slot in slots[4:]):
            continue
        ordered = [next(iter(slot)) for slot in slots if slot]
        if len(ordered) == 6 and ordered[0] == keystone and set(ordered) == selected:
            return {'primary_style_id': primary, 'sub_style_id': secondary,
                    'selected_perk_ids': ordered + shards}
    return None


def _published_build(stats, profile):
    styles = _obj(_obj(profile.get('runes')).get('subStyle'))
    runes = _ordered_runes(stats, styles)
    spells = _ids(_top(stats.get('sSpells')), 2, 2, True)
    published_spells = _obj(profile.get('summonerSpells'))
    if not spells or any(str(spell) not in published_spells for spell in spells):
        return None
    skills = _array(stats.get('maxSkillOrders'))
    order = _obj(skills[0]).get('order') if skills else None
    if not isinstance(order, list) or len(order) != 3 or any(type(slot) is not int for slot in order) or sorted(order) != [0, 1, 2]:
        return None
    core = _ids(_top(stats.get('popCore')), 1, 6, True)
    paths = _array(stats.get('popClassicPath'))
    extended = _ids(_top(paths[0]), 1, 6, True) if paths else []
    if core and extended[:len(core)] == core:
        core = extended
    starter = _ids(_top(stats.get('startingItems')), 1, 12)
    boots = _id(_top(stats.get('boots')))
    starter = [item for item in starter if item not in _TRINKETS]
    core = [item for item in core if item != boots and item not in _TRINKETS]
    item_data = _obj(profile.get('itemData'))
    if (not runes or not core or not starter or not boots
            or any(str(item) not in item_data for item in [*core, *starter, boots])):
        return None
    return {'runes': runes, 'spells': spells, 'skill_order': ['QWE'[slot] for slot in order],
            'items': {'starter_ids': starter, 'boots_ids': [boots], 'core_ids': core}}


def _valid_identity(row):
    name, region, tier = row.get('name'), row.get('region'), row.get('tier')
    rate, games, lp = row.get('win_rate'), row.get('games'), row.get('lp')
    return (isinstance(name, str) and 1 <= len(name) <= 80 and name.isprintable() and name.strip() == name
            and isinstance(region, str) and re.fullmatch(r'[A-Z]{2,5}[0-9]?', region)
            and tier in _TIERS and type(rate) in (int, float) and 0 <= rate <= 100
            and type(games) is int and 1 <= games <= 100000
            and (lp is None or type(lp) is int and 0 <= lp <= 100000))


def _selection_key(row, champion_id, role, kind):
    scoped_data = json.dumps([champion_id, role, kind, row], ensure_ascii=False, sort_keys=True)
    return sha256(scoped_data.encode('utf-8')).hexdigest()[:24]


def _riot_id(value):
    if not isinstance(value, str) or value.count('#') != 1:
        return None
    name, tag = (part.strip() for part in value.split('#'))
    if 1 <= len(name) <= 48 and name.isprintable() and ',' not in name and 1 <= len(tag) <= 16 and tag.isalnum():
        return f'{name}#{tag}'
    return None


def _valid_query(champion_id, champion_key, role):
    return (type(champion_id) is int and 1 <= champion_id <= 10000 and isinstance(champion_key, str)
            and re.fullmatch(r'[A-Za-z][A-Za-z0-9]{0,40}', champion_key)
            and (role == 'AUTO' or role in _ROLES))


def _matches_champion(page, champion_id, champion_key):
    return (page.get('champion') == champion_key
            and _id(_obj(_obj(page.get('championData')).get(champion_key)).get('key')) == champion_id)


def collect_otps(champion_id, champion_key, role, *, allow_external=lambda: True):
    """Match ranked OTPs to their own published build statistics for the champion."""
    role = normalize_otp_role(role)
    if not _valid_query(champion_id, champion_key, role):
        return []
    deadline = time.monotonic() + 8
    ranking = _read_page('/champions/ranking/' + champion_key, '/champions/ranking/[id]', deadline,
                         allow_external, query={'id': champion_key})
    if not _matches_champion(ranking, champion_id, champion_key):
        return []
    seasons = _obj(ranking.get('rankings'))
    season = max((key for key in seasons if re.fullmatch(r'S[0-9]{4}_[0-9]{1,2}', key)),
                 key=lambda key: tuple(map(int, key[1:].split('_'))), default=None)
    candidates = {lane: [] for lane in _ROLES}
    totals = dict.fromkeys(_ROLES, 0)
    seen = set()
    for raw in _array(_obj(seasons.get(season)).get('mainsData'))[:500]:
        row = _obj(raw)
        handle, positions = row.get('puuid'), _obj(row.get('mainPositions'))
        if (row.get('otp') is not True or not isinstance(handle, str) or not re.fullmatch(r'[A-Za-z0-9_-]{40,110}', handle)
                or handle in seen):
            continue
        candidate = {'name': row.get('player'), 'region': row.get('region'), 'tier': row.get('tier'),
                     'lp': row.get('lp'), 'win_rate': row.get('winrate'), 'games': row.get('mainGames')}
        if not _valid_identity(candidate):
            continue
        seen.add(handle)
        counts = dict.fromkeys(_ROLES, 0)
        for position, raw_count in positions.items():
            lane = _rift_role(position)
            if lane:
                counts[lane] = max(counts[lane], _id(raw_count) or 0)
        highest = max(counts.values())
        for lane, count in counts.items():
            totals[lane] += count
            if count and count == highest and len(candidates[lane]) < 7:
                candidates[lane].append((handle, candidate))

    def player_build(handle, candidate, lane):
        profile = _read_page('/players/' + handle, '/players/[id]', deadline, allow_external, query={'id': handle})
        if profile.get('puuid') != handle or profile.get('season') != season or profile.get('isNotLegacy') is not True:
            return None
        games = _obj(_obj(profile.get('games')).get(str(champion_id)))
        version = next((p for p in _array(games.get('patchList'))
                        if isinstance(p, str) and re.fullmatch(r'[0-9]{1,3}', p)), None)
        stats = _obj(_obj(_obj(games.get('firstItemStats')).get(version)).get('all'))
        build = _published_build(stats, profile)
        if build:
            row = {**candidate, **build}
            return {**row, 'key': _selection_key(row, champion_id, lane, 'otp'), 'champion_id': champion_id,
                    'kind': 'otp', 'role': lane, 'riot_id': _riot_id(candidate['name'])}
        return None

    def builds_for(lane):
        if not candidates[lane]:
            return []
        rows = []
        pool = ThreadPoolExecutor(max_workers=7)
        try:
            jobs = [pool.submit(player_build, *entry, lane) for entry in candidates[lane]]
            for job in jobs:
                row = job.result()
                if row is not None:
                    rows.append(row)
                    if len(rows) == 5:
                        break
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        return rows if allow_external() else []

    if role in candidates:
        rows = builds_for(role)
        if rows:
            return rows
    if not any(candidates.values()):
        return []
    overview = _read_page('/champions/builds/' + champion_key, '/champions/builds/[id]', deadline,
                          allow_external, query={'id': champion_key})
    main_role = _rift_role(overview.get('popRole')) if _matches_champion(overview, champion_id, champion_key) else None
    main_role = main_role or max(totals, key=totals.get)
    return builds_for(main_role) if main_role != role else []


def _text(value):
    return isinstance(value, str) and 1 <= len(value) <= 80 and value.isprintable() and value.strip() == value


def _team_name(value):
    name = value.strip() if isinstance(value, str) else None
    return name if _text(name) and name.casefold() not in {'none', 'null', 'n/a'} else None


def _valid_pro_identity(row):
    team, region, tier, lp = (row.get(key) for key in ('team', 'region', 'tier', 'lp'))
    return (_text(row.get('name')) and (team is None or _text(team))
            and (region is None or isinstance(region, str) and re.fullmatch(r'[A-Z]{2,5}[0-9]?', region))
            and (tier is None or tier in _PRO_TIERS) and (lp is None or type(lp) is int and 0 <= lp <= 100000)
            and row.get('result') in ('win', 'loss'))


def collect_pros(champion_id, champion_key, role, *, allow_external=lambda: True):
    """Confirm recent ranked games and read each pro's reference build for that role and patch."""
    role = normalize_otp_role(role)
    if not _valid_query(champion_id, champion_key, role):
        return []
    deadline = time.monotonic() + 8

    def read_listing(lane):
        path, query = f'/champions/builds/{champion_key}', {'id': champion_key}
        if lane:
            query['role'] = _ROLES[lane]
            path += f"?role={query['role']}"
        page = _read_page(path, '/champions/builds/[id]', deadline, allow_external, query=query, origin=_PRO_ORIGIN)
        return page if _matches_champion(page, champion_id, champion_key) else {}

    if role != 'AUTO':
        listing = read_listing(role)
        rows = _pro_builds_on_role(listing, champion_id, champion_key, role, deadline, allow_external)
        if rows or _rift_role(listing.get('popRole')) == role:
            return rows

    listing = read_listing(None)
    listed_role = _rift_role(_obj(listing.get('filters')).get('role'))
    main_role = _rift_role(listing.get('popRole')) or listed_role
    if not main_role or main_role == role:
        return []
    if listed_role != main_role:
        listing = read_listing(main_role)
    return _pro_builds_on_role(listing, champion_id, champion_key, main_role, deadline, allow_external)


def _pro_builds_on_role(listing, champion_id, champion_key, role, deadline, allow_external):
    lane = _ROLES[role]
    if _rift_role(_obj(listing.get('filters')).get('role')) != role:
        return []
    matches = [_obj(match) for match in _array(listing.get('matchHistory'))[:300]]
    now = time.time()
    recent = sorted((match for match in matches if type(match.get('timestamp')) is int
                     and 0 <= now - match['timestamp'] / 1000 <= 30 * 86400),
                    key=lambda match: match['timestamp'], reverse=True)
    candidates, seen = [], set()
    for match in recent:
        slug, patch = match.get('pro'), match.get('p')
        stats = _obj(_obj(_obj(match.get('details')).get('playerData')).get('stats'))
        if (_id(match.get('championId')) != champion_id or _rift_role(_obj(match.get('gameRoles')).get('playerRole')) != role
                or not isinstance(slug, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', slug)
                or slug in seen or not isinstance(patch, str) or not re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}', patch)
                or type(stats.get('win')) is not bool):
            continue
        team, region, tier = _team_name(match.get('proTeam')), match.get('platformId'), match.get('tier')
        player = {'name': match.get('proName'), 'team': team,
                  'region': region if isinstance(region, str) and re.fullmatch(r'[A-Z]{2,5}[0-9]?', region) else None,
                  'tier': tier if tier in _PRO_TIERS else None, 'lp': None,
                  'result': 'win' if stats['win'] else 'loss'}
        if _valid_pro_identity(player):
            logo = next((match[field] for field in ('team_logo', 'teamLogo', 'proTeamLogo')
                         if team and team_logo_filename(match.get(field))), None)
            candidates.append((slug, patch, match.get('puuid'), player, logo, _riot_id(match.get('summonerName'))))
            seen.add(slug)
        if len(candidates) == 7:
            break
    if not candidates:
        return []

    def player_build(entry):
        slug, patch, account, player, logo, riot_id = entry
        profile = _read_page(f'/pro/{slug}?champion={champion_key}&role={lane}', '/pro/[id]',
                             deadline, allow_external, query={'id': slug, 'champion': champion_key, 'role': lane},
                             origin=_PRO_ORIGIN)
        pro = _obj(_obj(profile.get('proProfile')).get('proData'))
        filters = _obj(profile.get('filters'))
        if (pro.get('normalized_name') != slug or _id(filters.get('champion')) != champion_id
                or _rift_role(filters.get('role')) != role):
            return None
        games = _obj(profile.get('games'))
        history = [_obj(match) for match in _array(games.get('matchHistory'))]
        if (not history or any(_id(match.get('championId')) != champion_id
                               or _rift_role(_obj(match.get('gameRoles')).get('playerRole')) != role
                               or match.get('pro') != slug for match in history)
                or not any(match.get('p') == patch for match in history)):
            return None
        patches = _obj(games.get('firstItemStats'))
        build = _published_build(_obj(_obj(patches.get(patch)).get('all')), profile)
        if not build:
            return None
        current_team = _team_name(pro.get('current_team'))
        if player['team'] is None:
            player['team'] = current_team
        if not logo and player['team'] and current_team and player['team'].casefold() == current_team.casefold():
            logo = profile.get('team_logo')
        for summoner in _array(pro.get('summoner_data'))[:30]:
            league = _obj(_obj(summoner).get('league_data'))
            lp = league.get('leaguePoints')
            if (isinstance(account, str) and league.get('puuid') == account and league.get('tier') == player['tier']
                    and league.get('queueType') == 'RANKED_SOLO_5x5' and type(lp) is int and 0 <= lp <= 100000):
                player['lp'] = lp
                break
        row = {**player, **build}
        return {**row, 'key': _selection_key(row, champion_id, role, 'pro'), 'champion_id': champion_id,
                'kind': 'pro', 'role': role,
                'team_logo': logo if player['team'] else None, 'riot_id': riot_id}

    with ThreadPoolExecutor(max_workers=7) as pool:
        rows = [row for row in pool.map(player_build, candidates) if row is not None]
    return rows[:5] if allow_external() else []


def _valid_cached(row, kind, champion_id, role):
    row = _obj(row)
    expected = {'key', 'name', 'region', 'tier', 'lp', 'runes', 'spells', 'skill_order', 'items'}
    expected.update({'team', 'result'} if kind == 'pro' else {'win_rate', 'games'})
    metadata = {'kind', 'champion_id', 'role', 'riot_id'}
    if kind == 'pro':
        metadata.add('team_logo')
    if (set(row) - metadata != expected or row.get('kind') != kind or row.get('role') != role
            or type(row.get('champion_id')) is not int or row['champion_id'] != champion_id
            or (row.get('riot_id') is not None and _riot_id(row['riot_id']) != row['riot_id'])
            or (row.get('team_logo') is not None and (not row.get('team') or not team_logo_filename(row['team_logo'])))):
        return False
    runes, items = _obj(row['runes']), _obj(row['items'])
    main, sub = runes.get('primary_style_id'), runes.get('sub_style_id')
    perks = _ids(runes.get('selected_perk_ids'), 9, 9)
    order = _array(row['skill_order'])
    valid_identity = _valid_pro_identity(row) if kind == 'pro' else _valid_identity(row)
    data = {key: value for key, value in row.items() if key != 'key' and key not in metadata}
    return (valid_identity and row['key'] == _selection_key(data, champion_id, role, kind)
            and type(main) is int and type(sub) is int and main in _STYLES and sub in _STYLES and main != sub
            and perks and len(set(perks[:6])) == 6 and all(shard in allowed for shard, allowed in zip(perks[6:], _SHARDS))
            and _ids(row['spells'], 2, 2, True) and len(order) == 3 and all(skill in ('Q', 'W', 'E') for skill in order)
            and len(set(order)) == 3 and set(items) == {'starter_ids', 'boots_ids', 'core_ids'}
            and _ids(items['starter_ids'], 1, 12) and _ids(items['boots_ids'], 1, 1) and _ids(items['core_ids'], 1, 6, True))


class OtpBuildCache:
    def __init__(self, directory):
        self.directory = Path(directory) / 'otp-build-cache'
        self._lock = RLock()
        self._workers = {kind: ThreadPoolExecutor(max_workers=_SOURCE_WORKERS, thread_name_prefix=f'top-players-{kind}')
                         for kind in ('otp', 'pro')}
        self._closed = False
        self._entries = {}
        self._in_flight = {}
        self._retry = {}
        self._published_logos = set()
        self._logos = OrderedDict()

    def _remember(self, key, record):
        self._entries[key] = record
        for row in record['otps']:
            filename = team_logo_filename(row.get('team_logo'))
            if filename:
                self._published_logos.add(filename)

    def _cache_path(self, key):
        kind, champion_id, role = key
        prefix = 'pro-' if kind == 'pro' else ''
        return self.directory / f'{prefix}{champion_id}-{role}.json'

    def _cached_record(self, key, champion_key=None):
        kind, champion_id, role = key
        with self._lock:
            record = self._entries.get(key)
            if record is None:
                try:
                    with self._cache_path(key).open('rb') as stream:
                        record = _obj(json.loads(stream.read(32 * 1024 + 1)))
                    stamp, rows = record.get('saved_at'), record.get('otps')
                    resolved_role = record.get('resolved_role', role)
                    if (type(stamp) not in (int, float) or not 0 <= stamp <= time.time()
                            or type(record.get('champion_id')) is not int or record['champion_id'] != champion_id
                            or record.get('role') != role
                            or not isinstance(resolved_role, str) or resolved_role not in _ROLES
                            or record.get('kind') != kind or not _valid_query(champion_id, record.get('champion_key'), role)
                            or (champion_key is not None and champion_key != record['champion_key'])
                            or not isinstance(rows, list) or not 1 <= len(rows) <= 5
                            or not all(_valid_cached(row, kind, champion_id, resolved_role) for row in rows)):
                        return None
                    record['resolved_role'] = resolved_role
                    self._remember(key, record)
                except (OSError, ValueError, KeyError, TypeError, RecursionError):
                    return None
            if champion_key is None or champion_key == record['champion_key']:
                return record
            return None

    def cached(self, key, kind='otp'):
        match = re.fullmatch(r'([1-9][0-9]{0,4})-(TOP|JUNGLE|MID|ADC|SUPPORT|AUTO)', key) if isinstance(key, str) else None
        if kind not in self._workers or not match:
            return []
        record = self._cached_record((kind, int(match[1]), match[2]))
        return record['otps'] if record else []

    def get(self, champion_id, champion_key, role, allow_external, *, wait=True):
        role = normalize_otp_role(role)
        result = {'loading': False, 'available': False, 'otps': [], 'pros_available': False, 'pros': []}
        if not _valid_query(champion_id, champion_key, role):
            return result
        result.update(champion_id=champion_id, role=role)
        records, jobs = {}, []
        now = time.time()
        stale = {}
        with self._lock:
            for kind, pool in self._workers.items():
                key = (kind, champion_id, role)
                record = records[kind] = self._cached_record(key, champion_key)
                stale[kind] = bool(record and now >= record['saved_at'] + _TTL)
                job = self._in_flight.get(key)
                if job is not None:
                    jobs.append(job)
                    result['loading'] = True
                elif ((record is None or stale[kind]) and not self._closed
                      and time.monotonic() >= self._retry.get(key, 0)):
                    result['loading'] = True
                    # Polling clients can try again once a slot opens, without queuing abandoned selections.
                    if sum(active[0] == kind for active in self._in_flight) < _SOURCE_WORKERS:
                        job = self._in_flight[key] = pool.submit(self._fetch, key, champion_key, allow_external)
                        jobs.append(job)
        if wait and jobs and not any(stale.values()):
            wait_futures(jobs)
            return self.get(champion_id, champion_key, role, allow_external, wait=False)
        otp, pro = records['otp'], records['pro']
        if otp:
            result.update(available=True, otps=otp['otps'], source=SOURCE, otp_role=otp['resolved_role'],
                          expires_at=otp['saved_at'] + _TTL, otp_stale=stale['otp'])
        if pro:
            result.update(pros_available=True, pros=pro['otps'], pros_source=PRO_SOURCE, pro_role=pro['resolved_role'],
                          pros_expires_at=pro['saved_at'] + _TTL, pros_stale=stale['pro'])
        return result

    def _fetch(self, key, champion_key, allow_external):
        kind, champion_id, role = key
        try:
            if not allow_external():
                with self._lock:
                    self._retry[key] = time.monotonic() + _EMPTY_RETRY_SECONDS
                return
            collect = collect_pros if kind == 'pro' else collect_otps
            rows = collect(champion_id, champion_key, role, allow_external=allow_external)
            resolved_role = rows[0]['role'] if rows else None
            if not resolved_role or not all(_valid_cached(row, kind, champion_id, resolved_role) for row in rows):
                with self._lock:
                    self._retry[key] = time.monotonic() + _EMPTY_RETRY_SECONDS
                return None
            with self._lock:
                record = {'saved_at': time.time(), 'champion_id': champion_id, 'champion_key': champion_key,
                          'role': role, 'resolved_role': resolved_role, 'kind': kind, 'otps': rows}
                self._remember(key, record)
                self._retry.pop(key, None)
                path = self._cache_path(key)
                temporary = path.with_suffix('.tmp')
                try:
                    self.directory.mkdir(parents=True, exist_ok=True)
                    temporary.write_text(json.dumps(record, ensure_ascii=False), encoding='utf-8')
                    temporary.replace(path)
                except OSError:
                    pass
        except Exception:
            _LOG.exception('Top Players collection failed for %s', key)
            with self._lock:
                self._retry[key] = time.monotonic() + _EMPTY_RETRY_SECONDS
        finally:
            with self._lock:
                self._in_flight.pop(key, None)

    def close(self):
        with self._lock:
            self._closed = True
        for pool in self._workers.values():
            pool.shutdown(wait=False)

    def team_logo_image(self, filename, allow_external):
        if not re.fullmatch(TEAM_LOGO_FILENAME, filename):
            raise FileNotFoundError()
        with self._lock:
            if filename not in self._published_logos:
                raise FileNotFoundError()
            cached = self._logos.get(filename)
            if cached is not None:
                self._logos.move_to_end(filename)
                return cached
        if not allow_external():
            raise FileNotFoundError()
        request = Request(_TEAM_LOGO_BASE + filename, headers={'Accept': 'image/png'})
        with _OPENER.open(request, timeout=4) as response:
            if response.headers.get_content_type() != 'image/png':
                raise ValueError('Formato de escudo inválido.')
            data = response.read(_TEAM_LOGO_MAX_BYTES + 1)
        if (not 33 <= len(data) <= _TEAM_LOGO_MAX_BYTES
                or not data.startswith(b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR')
                or any(not 1 <= int.from_bytes(data[pos:pos + 4], 'big') <= 1024 for pos in (16, 20))):
            raise ValueError('Escudo inválido.')
        with self._lock:
            self._logos[filename] = data
            self._logos.move_to_end(filename)
            if len(self._logos) > 64:
                self._logos.popitem(last=False)
        return data
