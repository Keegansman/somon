"""Read-only OP.GG build previews and bounded rune-page alternatives.

The MCP tool supplies items and one rune option. The public rune page supplies
additional statistical rune combinations when available. No account, cookie,
credential, client write, executable content, or other host is used.
"""

from __future__ import annotations

import ast
import copy
import http.client
import json
import math
import re
import ssl
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from build_sanitizer import clean_preview, valid_runes


ENDPOINT = "https://mcp-api.op.gg/mcp"
MAX_PAYLOAD = 2 * 1024 * 1024
TIMEOUT = 12
CATALOG_TTL = 4 * 60 * 60
BUILD_TTL = 10 * 60
MAX_CACHED_BUILDS = 64
SITE_MAX_PAYLOAD = 1_500_000
_ROLES = {"TOP", "JUNGLE", "MID", "ADC", "SUPPORT"}
_FILTERS = {"game_mode": "ranked", "tier": "emerald_plus", "locale": "pt_BR"}
_ITEM_FIELDS = {"ids", "ids_names", "play", "win", "pick_rate"}
_RUNE_FIELDS = {
    "id", "primary_page_id", "primary_page_name", "primary_rune_ids",
    "primary_rune_names", "secondary_page_id", "secondary_page_name",
    "secondary_rune_ids", "secondary_rune_names", "stat_mod_ids",
    "stat_mod_names", "play", "win", "pick_rate",
}
_CLASSES = {
    "LolListChampions": {"data"},
    "Champion": {"champion_id", "key", "name"},
    "LolGetChampionAnalysis": {"champion", "position", "data"},
    "Data": {"champions", "positions", "summary", "core_items", "boots", "starter_items", "runes", "trends", "counters_meta"},
    "Summary": {"id", "positions"},
    "Position": {"name"},
    "CoreItems": _ITEM_FIELDS,
    "Runes": _RUNE_FIELDS,
    "Trends": {"win"},
    "Win": {"version", "created_at"},
    "CountersMeta": {"message"},
    "LolListLaneMetaChampions": {"lang", "position_filter", "data"},
    "Positions": {"top", "jungle", "mid", "adc", "support"},
    # The tool reuses Top(champion, play) for entries in all five lanes.
    "Top": {"champion", "play"},
}
_ANALYSIS_FIELDS = [
    "champion", "position", "data.summary.id", "data.summary.positions[].name",
    "data.runes.{id,pick_rate,play,primary_page_id,primary_page_name,primary_rune_ids[],primary_rune_names[],secondary_page_id,secondary_page_name,secondary_rune_ids[],secondary_rune_names[],stat_mod_ids[],stat_mod_names[],win}",
    "data.starter_items.{ids[],ids_names[],pick_rate,play,win}",
    "data.boots.{ids[],ids_names[],pick_rate,play,win}",
    "data.core_items.{ids[],ids_names[],pick_rate,play,win}",
    "data.trends.win.{created_at,version}",
]


class BuildSourceError(Exception):
    """A safe, user-facing error without upstream response or credentials."""

    def __init__(self, message, *, transient=False, retry_after=None):
        super().__init__(message)
        self.transient = transient is True
        self.retry_after = retry_after if type(retry_after) is int and 1 <= retry_after <= 86_400 else None


def _invalid():
    return BuildSourceError("A fonte retornou dados de build incompletos ou em formato não reconhecido.")


class BuildSourcePaused(Exception):
    """A real match interrupted a background read."""


def _retry_after(headers):
    """Honor a server delay without storing or exposing other HTTP headers."""
    value = headers.get("Retry-After") if headers is not None else None
    if isinstance(value, str):
        value = value.strip()
        if re.fullmatch(r"[0-9]{1,9}", value):
            return max(1, min(int(value), 86_400))
        try:
            until = parsedate_to_datetime(value)
            if until.tzinfo is not None:
                seconds = math.ceil((until - datetime.now(timezone.utc)).total_seconds())
                return max(1, min(seconds, 86_400))
        except (ValueError, TypeError, OverflowError):
            pass
    return 60


def _object(value, allowed):
    if not isinstance(value, dict) or not set(value).issubset(allowed):
        raise _invalid()
    return value


def _integer(value, minimum=1, maximum=1_000_000):
    if type(value) is not int or not minimum <= value <= maximum:
        raise _invalid()
    return value


def _name(value, limit=160):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or not all(char.isprintable() for char in value)):
        raise _invalid()
    return value.strip()


def _ids(value, minimum=1, maximum=7):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise _invalid()
    return [_integer(item) for item in value]


def _names(value, count, numeric=False):
    if not isinstance(value, list) or len(value) != count:
        raise _invalid()
    return [_name(str(item) if numeric and type(item) is int else item) for item in value]


def _stats(value):
    games = _integer(value.get("play"), maximum=100_000_000)
    wins = _integer(value.get("win"), minimum=0, maximum=games)
    rate = value.get("pick_rate")
    if rate is not None:
        if (isinstance(rate, bool) or not isinstance(rate, (int, float))
                or not 0 <= rate <= 1 or not math.isfinite(rate)):
            raise _invalid()
        rate = float(rate)
    return {"sample_games": games, "wins": wins, "pick_rate": rate}


def _parse_text(text, allowed_classes=None):
    """Parse JSON or OP.GG's limited constructor data without evaluation."""
    if not isinstance(text, str):
        raise _invalid()
    try:
        if len(text.encode("utf-8")) > MAX_PAYLOAD:
            raise _invalid()
        text = text.replace("\r\n", "\n").strip()
        if text.startswith("{"):
            result = json.loads(text)
            if not isinstance(result, dict):
                raise _invalid()
            return result
        declarations, expression = text.split("\n\n", 1)
        allowed_classes = _CLASSES if allowed_classes is None else allowed_classes
        classes = {}
        for line in declarations.splitlines():
            match = re.fullmatch(r"class ([A-Za-z][A-Za-z0-9_]*): ([A-Za-z0-9_,]+)", line.strip())
            if not match:
                raise _invalid()
            name, fields = match.group(1), match.group(2).split(",")
            if (name not in allowed_classes or name in classes or len(fields) != len(set(fields))
                    or not set(fields).issubset(allowed_classes[name])):
                raise _invalid()
            classes[name] = fields
        if not classes or len(classes) > len(allowed_classes):
            raise _invalid()
        tree = ast.parse(expression, mode="eval")
        if sum(1 for _ in ast.walk(tree)) > 20_000:
            raise _invalid()

        def read(node, depth=0):
            if depth > 32:
                raise _invalid()
            if isinstance(node, ast.Constant) and type(node.value) in (str, int, float, bool, type(None)):
                return node.value
            if isinstance(node, ast.List):
                return [read(item, depth + 1) for item in node.elts]
            if isinstance(node, ast.Name) and node.id in ("true", "false", "null"):
                return {"true": True, "false": False, "null": None}[node.id]
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and node.func.id in classes and not node.keywords):
                fields = classes[node.func.id]
                if len(node.args) != len(fields):
                    raise _invalid()
                return {key: read(item, depth + 1) for key, item in zip(fields, node.args)}
            raise _invalid()

        result = read(tree.body)
        if not isinstance(result, dict):
            raise _invalid()
        return result
    except (ValueError, TypeError, SyntaxError, RecursionError, MemoryError, UnicodeError):
        raise _invalid() from None


def _domain(result, allowed_classes=None):
    if not isinstance(result, dict) or result.get("isError"):
        raise _invalid()
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    content = result.get("content")
    if (not isinstance(content, list) or len(content) != 1
            or not isinstance(content[0], dict) or content[0].get("type") != "text"):
        raise _invalid()
    return _parse_text(content[0].get("text"), allowed_classes)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, file, code, message, headers, url):
        return None


def _site_runes(raw, champion_key, expected_patch=None, rules=None):
    """Interpret only complete rune choices in OP.GG's bounded public page."""
    if not isinstance(raw, bytes) or len(raw) > SITE_MAX_PAYLOAD:
        return []
    page = raw.decode('utf-8', 'replace')
    title = re.search(r'<title[^>]*>[^<]{0,250}?\bPatch\s+([0-9]{1,3}\.[0-9]{1,3})', page, re.I)
    if not title or expected_patch and title[1] != expected_patch:
        return []
    for script in re.findall(r'<script[^>]*>(.*?)</script>', page, re.I | re.S):
        if 'rune_pages' not in script or not script.startswith('self.__next_f.push('):
            continue
        frame = re.fullmatch(r'self\.__next_f\.push\((\[.*\])\);?', script.strip(), re.S)
        if not frame:
            continue
        try:
            payload = json.loads(frame[1])
            if not isinstance(payload, list) or len(payload) != 2 or not isinstance(payload[1], str):
                continue
            start = payload[1].find('{"rune_pages":')
            if start < 0:
                continue
            data, _ = json.JSONDecoder().raw_decode(payload[1][start:])
            rows = data.get('rune_pages')
            if not isinstance(rows, list) or len(rows) > 20:
                continue
            result, seen = [], set()
            for row in rows:
                if not isinstance(row, dict) or not isinstance(row.get('builds'), list) or len(row['builds']) > 20:
                    continue
                page_games = _integer(row.get('play'), maximum=100_000_000)
                page_pick = row.get('pick_rate')
                if (type(page_pick) not in (int, float) or not math.isfinite(page_pick)
                        or not 0 <= page_pick <= 1):
                    continue
                for build in row['builds']:
                    if not isinstance(build, dict):
                        continue
                    selection = build.get('importClientData')
                    if (not isinstance(selection, dict) or selection.get('championKey') != champion_key.lower()
                            or selection.get('type') != 'CHAMPION_DETAIL_RUNE'):
                        continue
                    primary = _integer(selection.get('primaryStyleId'))
                    secondary = _integer(selection.get('subStyleId'))
                    ids = _ids(selection.get('selectedPerkIds'), 9, 9)
                    stats = _stats(build)
                    if (not valid_runes(primary, secondary, ids, rules) or stats['sample_games'] > page_games):
                        continue
                    signature = (primary, secondary, *ids)
                    if signature in seen:
                        continue
                    names = {}
                    for group in ('main_runes', 'sub_runes', 'shards'):
                        for slot in build.get(group, [])[:5]:
                            if not isinstance(slot, list):
                                continue
                            for perk in slot[:12]:
                                if isinstance(perk, dict) and type(perk.get('id')) is int:
                                    try:
                                        names[perk['id']] = _name(perk.get('name'))
                                    except BuildSourceError:
                                        pass
                    pick = page_pick * stats['sample_games'] / page_games
                    result.append({'primary_style_id': primary, 'sub_style_id': secondary,
                                   'selected_perk_ids': ids,
                                   'names': [names.get(identifier, str(identifier)) for identifier in ids],
                                   'sample_games': stats['sample_games'], 'wins': stats['wins'],
                                   'pick_rate': round(pick, 6)})
                    seen.add(signature)
            # Keep candidates for all three rankings without promoting tiny samples.
            popular = sorted(result, key=lambda row: (-row['pick_rate'], -row['sample_games']))[:4]
            sampled = sorted(result, key=lambda row: -row['sample_games'])[:3]
            winning = sorted((row for row in result if row['sample_games'] >= 1000),
                             key=lambda row: (-row['wins'] / row['sample_games'], -row['sample_games']))[:4]
            chosen = []
            for row in popular + sampled + winning:
                if row not in chosen:
                    chosen.append(row)
            return chosen[:10]
        except (ValueError, TypeError, KeyError, BuildSourceError, RecursionError):
            continue
    return []


def _rift_tier_data(raw, champions, expected_patch):
    if len(raw) > SITE_MAX_PAYLOAD:
        raise _invalid()
    html = raw.decode('utf-8', 'replace')
    title = re.search(r'<title[^>]*>[^<]{0,250}?\bPatch\s+([0-9]{1,3}\.[0-9]{1,3})', html, re.I)
    if not title:
        raise _invalid()
    patch = title[1]
    if expected_patch and patch != expected_patch:
        raise BuildSourceError('A tier list do Rift ainda não está disponível para o patch detectado.',
                               transient=True)
    ids = {champion['key'].casefold(): champion['id'] for champion in champions}
    decoder = json.JSONDecoder()
    for frame in re.finditer(r'<script[^>]*>\s*self\.__next_f\.push\((\[.*?)\);?\s*</script>', html, re.S):
        if 'positionTierData' not in frame[1]:
            continue
        payload = json.loads(frame[1])
        if len(payload) != 2 or not isinstance(payload[1], str):
            continue
        start = payload[1].find('[{"key":')
        if start < 0:
            continue
        rows, _ = decoder.raw_decode(payload[1], start)
        if not 5 <= len(rows) <= 1000:
            continue
        result = []
        for row in rows:
            if not isinstance(row, dict) or not isinstance(row.get('key'), str):
                continue
            champion = ids.get(row['key'].casefold())
            role = row.get('positionName')
            if champion is None or not isinstance(role, str) or role not in _ROLES:
                continue
            counters = row.get('positionCounters')
            if not isinstance(counters, list):
                counters = []
            result.append({'champion_id': champion, 'role': role, 'source_tier': row.get('positionTier'),
                           'rank': row.get('positionRank'), 'win_rate': row.get('positionWinRate'),
                           'pick_rate': row.get('positionPickRate'), 'ban_rate': row.get('positionBanRate'),
                           'counters': [{'champion_id': counter.get('champion_id'), 'games': counter.get('play'),
                                         'wins': counter.get('win')} for counter in counters[:3] if isinstance(counter, dict)]})
        if {row['role'] for row in result} == _ROLES:
            return {'patch': patch, 'retrieved_at': datetime.now(timezone.utc).isoformat(),
                    'source': 'OP.GG', 'region': 'global', 'rank': 'emerald_plus', 'rows': result}
    raise _invalid()


class BuildSource:
    def __init__(self, site_enabled=False):
        self.site_enabled = site_enabled
        self.rules_provider = lambda: None
        self.request_guard = None
        self._lock = threading.RLock()
        self._catalog_cache = None
        self._availability_cache = None
        self._build_cache = {}
        self._opener = urllib.request.build_opener(
            urllib.request.ProxyHandler({}), _NoRedirect(),
            urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        )

    def invalidate_rift_meta(self):
        with self._lock:
            self._catalog_cache = self._availability_cache = None
            self._build_cache.clear()

    def _check_request(self):
        if self.request_guard is not None:
            self.request_guard()

    def rift_tier_list(self, champions, expected_patch):
        """Read the published Global/Emerald+ tier list for all five Rift roles."""
        url = 'https://op.gg/lol/champions?region=global&tier=emerald_plus'
        request = urllib.request.Request(url, headers={'Accept': 'text/html', 'User-Agent': 'SetupCoach/1.3'})
        try:
            self._check_request()
            with self._opener.open(request, timeout=5) as response:
                if response.geturl() != url or response.headers.get_content_type() != 'text/html':
                    raise _invalid()
                raw = response.read(SITE_MAX_PAYLOAD + 1)
            return _rift_tier_data(raw, champions, expected_patch)
        except urllib.error.HTTPError as exc:
            retry_after = _retry_after(exc.headers) if exc.code in (429, 503) else None
            exc.close()
            raise BuildSourceError('Não foi possível consultar a tier list do Rift agora.',
                                   transient=True, retry_after=retry_after) from None
        except (urllib.error.URLError, http.client.HTTPException, OSError,
                ValueError, TypeError, RecursionError):
            raise BuildSourceError('Não foi possível consultar a tier list do Rift agora.',
                                   transient=True) from None

    def _fetch_site_runes(self, champion, role, expected_patch):
        if expected_patch is not None and not re.fullmatch(r'[0-9]{1,3}\.[0-9]{1,3}', expected_patch):
            return []
        url = f"https://op.gg/lol/champions/{champion['key'].lower()}/runes/{role.lower()}"
        query = 'region=global&tier=emerald_plus&type=ranked'
        if expected_patch:
            query = f'patch={expected_patch}&' + query
        url += '?' + query
        request = urllib.request.Request(url, headers={'Accept': 'text/html', 'User-Agent': 'SetupCoach/0.21'})
        try:
            self._check_request()
            with self._opener.open(request, timeout=5) as response:
                if response.geturl() != url or response.headers.get('Content-Type', '').split(';', 1)[0].lower() != 'text/html':
                    return []
                raw = response.read(SITE_MAX_PAYLOAD + 1)
            return _site_runes(raw, champion['key'], expected_patch, self.rules_provider())
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError, TypeError):
            return []

    def _call_tool(self, name, arguments, allowed_classes=None):
        headers = {
            "Content-Type": "application/json", "Accept": "application/json, text/event-stream",
            "MCP-Protocol-Version": "2025-06-18",
        }
        deadline = time.monotonic() + TIMEOUT

        def request(payload):
            self._check_request()
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError()
            body = json.dumps(payload, ensure_ascii=True).encode("utf-8")
            req = urllib.request.Request(ENDPOINT, data=body, headers=headers, method="POST")
            with self._opener.open(req, timeout=min(TIMEOUT, remaining)) as response:
                if response.geturl() != ENDPOINT:
                    raise _invalid()
                session = response.headers.get("Mcp-Session-Id")
                if session:
                    if len(session) > 512 or not all(32 <= ord(char) < 127 for char in session):
                        raise _invalid()
                    headers["Mcp-Session-Id"] = session
                content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
                raw = response.read(MAX_PAYLOAD + 1)
            if len(raw) > MAX_PAYLOAD:
                raise _invalid()
            if "id" not in payload:
                return None
            if content_type == "text/event-stream":
                # A Streamable HTTP response can carry multiple SSE frames.
                candidates = []
                for frame in raw.decode("utf-8").replace("\r\n", "\n").split("\n\n"):
                    data = "\n".join(line[5:].lstrip(" ") for line in frame.splitlines() if line.startswith("data:"))
                    if data:
                        candidates.append(json.loads(data))
                replies = [item for item in candidates if isinstance(item, dict) and item.get("id") == payload["id"]]
                if len(replies) != 1:
                    raise _invalid()
                reply = replies[0]
            elif content_type == "application/json":
                reply = json.loads(raw)
            else:
                raise _invalid()
            if (not isinstance(reply, dict) or reply.get("jsonrpc") != "2.0"
                    or type(reply.get("id")) is not int or reply["id"] != payload["id"]):
                raise _invalid()
            if "error" in reply:
                error = reply["error"]
                code = error.get("code") if isinstance(error, dict) else None
                if type(code) is int and (code == -32603 or -32099 <= code <= -32000):
                    raise BuildSourceError(
                        "A OP.GG está temporariamente indisponível. Tente novamente mais tarde.",
                        transient=True, retry_after=60,
                    )
                raise _invalid()
            if not isinstance(reply.get("result"), dict):
                raise _invalid()
            return reply["result"]

        try:
            initialized = request({
                "jsonrpc": "2.0", "id": 1, "method": "initialize",
                "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                           "clientInfo": {"name": "SetupCoach", "version": "1.0"}},
            })
            if initialized.get("protocolVersion") != "2025-06-18":
                raise _invalid()
            request({"jsonrpc": "2.0", "method": "notifications/initialized"})
            result = request({"jsonrpc": "2.0", "id": 2, "method": "tools/call",
                              "params": {"name": name, "arguments": arguments}})
            return _domain(result, allowed_classes)
        except BuildSourceError:
            raise
        except urllib.error.HTTPError as exc:
            transient = exc.code == 408 or exc.code == 429 or 500 <= exc.code <= 599
            retry_after = _retry_after(exc.headers) if transient else None
            try:
                exc.close()
            except OSError:
                pass
            raise BuildSourceError(
                "A OP.GG está temporariamente indisponível. A consulta será tentada novamente mais tarde."
                if transient else "A OP.GG não disponibilizou esta consulta agora.",
                transient=transient, retry_after=retry_after,
            ) from None
        except (urllib.error.URLError, http.client.HTTPException, OSError,
                ValueError, TypeError, RecursionError, UnicodeError):
            raise BuildSourceError(
                "Não foi possível consultar a OP.GG agora. Tente novamente em instantes.",
                transient=True, retry_after=60,
            ) from None

    def catalog(self):
        with self._lock:
            now = time.monotonic()
            if self._catalog_cache and now - self._catalog_cache[0] < CATALOG_TTL:
                return copy.deepcopy(self._catalog_cache[1])
            root = _object(self._call_tool("lol_list_champions", {
                "lang": "pt_BR", "desired_output_fields": ["data.champions[].{champion_id,key,name}"],
            }), {"data"})
            data = _object(root.get("data"), {"champions"})
            rows = data.get("champions")
            if not isinstance(rows, list) or not 1 <= len(rows) <= 300:
                raise _invalid()
            result, seen_ids, seen_keys = [], set(), set()
            for row in rows:
                row = _object(row, _CLASSES["Champion"])
                identifier = _integer(row.get("champion_id"))
                key = _name(row.get("key"), 40)
                name = _name(row.get("name"), 80)
                # The live catalog also includes Jade_* variants (60000+).
                # They are not standard ranked champions and duplicate names.
                if 60_000 <= identifier < 70_000 and re.fullmatch(r"Jade_[A-Za-z][A-Za-z0-9]*", key):
                    continue
                if (identifier > 10_000 or not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", key)
                        or identifier in seen_ids or key.casefold() in seen_keys):
                    raise _invalid()
                result.append({"id": identifier, "key": key, "name": name})
                seen_ids.add(identifier)
                seen_keys.add(key.casefold())
            if not result:
                raise _invalid()
            self._catalog_cache = (time.monotonic(), result)
            return copy.deepcopy(result)

    def availability(self):
        """Published lane-meta pairs, not an exhaustive list of off-meta builds.

        This tool supplies localized champion names, not IDs. Only exact,
        unambiguous catalog matches with a positive sample become work items.
        It provides neither the build patch nor a confirmed rank/region filter.
        """
        with self._lock:
            if (self._availability_cache
                    and time.monotonic() - self._availability_cache[0] < CATALOG_TTL):
                return copy.deepcopy(self._availability_cache[1])
            names = {}
            for champion in self.catalog():
                names.setdefault(champion["name"].casefold(), []).append(champion["id"])
            fields = ["lang", "position_filter"] + [
                f"data.positions.{role.lower()}[].{{champion,play}}"
                for role in ("TOP", "JUNGLE", "MID", "ADC", "SUPPORT")
            ]
            root = _object(self._call_tool("lol_list_lane_meta_champions", {
                "lang": "pt_BR", "position": "all", "desired_output_fields": fields,
            }), _CLASSES["LolListLaneMetaChampions"])
            if root.get("lang") != "pt_BR" or root.get("position_filter") != "all":
                raise _invalid()
            data = _object(root.get("data"), {"positions"})
            positions = _object(data.get("positions"), _CLASSES["Positions"])
            if set(positions) != _CLASSES["Positions"]:
                raise _invalid()
            result, seen = [], set()
            for role in ("TOP", "JUNGLE", "MID", "ADC", "SUPPORT"):
                rows = positions[role.lower()]
                if not isinstance(rows, list) or len(rows) > 300:
                    raise _invalid()
                for row in rows:
                    row = _object(row, _CLASSES["Top"])
                    name = _name(row.get("champion"), 80)
                    games = _integer(row.get("play"), minimum=0, maximum=100_000_000)
                    matches = names.get(name.casefold(), [])
                    if games == 0 or len(matches) != 1:
                        continue
                    pair = (matches[0], role)
                    if pair not in seen:
                        result.append({"champion_id": pair[0], "role": role})
                        seen.add(pair)
            if not result:
                raise BuildSourceError("A fonte não forneceu um catálogo de funções com dados para atualizar.")
            self._availability_cache = (time.monotonic(), result)
            return copy.deepcopy(result)

    def fetch(self, champion_id, role):
        if type(champion_id) is not int or not 1 <= champion_id <= 10_000:
            raise BuildSourceError("Escolha um campeão disponível no catálogo.")
        if not isinstance(role, str) or role.upper() not in _ROLES:
            raise BuildSourceError("Escolha uma função: Topo, Selva, Meio, Atirador ou Suporte.")
        role = role.upper()
        with self._lock:
            key = (champion_id, role)
            cached = self._build_cache.get(key)
            if cached and time.monotonic() - cached[0] < BUILD_TTL:
                return copy.deepcopy(cached[1])
            champion = next((row for row in self.catalog() if row["id"] == champion_id), None)
            if champion is None:
                raise BuildSourceError("Escolha um campeão disponível no catálogo.")
            root = self._call_tool("lol_get_champion_analysis", {
                "game_mode": "ranked", "champion": str(champion_id), "position": role.lower(),
                "lang": "pt_BR", "tier": "emerald_plus", "desired_output_fields": _ANALYSIS_FIELDS,
            })
            result = clean_preview(self._normalize(root, champion, role), rules=self.rules_provider())
            if self.site_enabled:
                website_pages = self._fetch_site_runes(champion, role, result['source_trend_version'])
                if website_pages:
                    result['rune_pages'] = website_pages
            if not (result['rune_pages'] or result['item_builds']):
                raise BuildSourceError('A fonte não apresentou recomendações válidas para o catálogo atual.')
            if len(self._build_cache) >= MAX_CACHED_BUILDS:
                del self._build_cache[min(self._build_cache, key=lambda item: self._build_cache[item][0])]
            self._build_cache[key] = (time.monotonic(), result)
            return copy.deepcopy(result)

    def _normalize(self, root, champion, role):
        root = _object(root, _CLASSES["LolGetChampionAnalysis"])
        data = _object(root.get("data"), _CLASSES["Data"] - {"champions", "positions"})
        # OP.GG can inject this even when counters were not requested. A low
        # matchup sample does not invalidate independent rune/item samples.
        metadata = data.get("counters_meta")
        if metadata is not None:
            metadata = _object(metadata, _CLASSES["CountersMeta"])
            if set(metadata) != {"message"}:
                raise _invalid()
            if metadata["message"] is not None:
                _name(metadata["message"], 400)
        summary = _object(data.get("summary"), _CLASSES["Summary"])
        _name(root.get("champion"), 80)
        if summary.get("id") != champion["id"] or type(summary.get("id")) is not int or root.get("position") != role:
            raise BuildSourceError("A fonte não confirmou o campeão e a função escolhidos. Selecione outra opção.")
        available_roles = []
        positions = summary.get("positions")
        if positions is not None:
            if not isinstance(positions, list) or len(positions) > len(_ROLES):
                raise _invalid()
            for position in positions:
                position = _object(position, _CLASSES["Position"])
                name = position.get("name")
                if (set(position) != {"name"} or not isinstance(name, str)
                        or name not in _ROLES or name in available_roles):
                    raise _invalid()
                available_roles.append(name)
        pages, builds = [], []
        runes = data.get("runes")
        if runes is not None:
            runes = _object(runes, _RUNE_FIELDS)
            primary = _ids(runes.get("primary_rune_ids"), 4, 4)
            secondary = _ids(runes.get("secondary_rune_ids"), 2, 2)
            shards = _ids(runes.get("stat_mod_ids"), 3, 3)
            primary_style = _integer(runes.get("primary_page_id"))
            secondary_style = _integer(runes.get("secondary_page_id"))
            pages.append({
                "primary_style_id": primary_style, "sub_style_id": secondary_style,
                "selected_perk_ids": primary + secondary + shards,
                "names": (_names(runes.get("primary_rune_names"), 4)
                          + _names(runes.get("secondary_rune_names"), 2)
                          + _names(runes.get("stat_mod_names"), 3, numeric=True)),
                **_stats(runes),
            })
        core = data.get("core_items")
        if core is not None:
            core = _object(core, _ITEM_FIELDS)
            build = {"core_ids": _ids(core.get("ids"), maximum=6), **_stats(core)}
            build["core_names"] = _names(core.get("ids_names"), len(build["core_ids"]))
            for prefix, field in (("starter", "starter_items"), ("boots", "boots")):
                part = data.get(field)
                if part is None:
                    build[prefix + "_ids"], build[prefix + "_names"] = [], []
                else:
                    part = _object(part, _ITEM_FIELDS)
                    _stats(part)
                    build[prefix + "_ids"] = _ids(part.get("ids"))
                    build[prefix + "_names"] = _names(part.get("ids_names"), len(build[prefix + "_ids"]))
            builds.append(build)
        if not pages and not builds:
            raise BuildSourceError("A OP.GG não disponibilizou runas ou build para este campeão e função.")
        trend_version = None
        trends = data.get("trends")
        if trends is not None:
            trends = _object(trends, {"win"})
            trend = trends.get("win")
            if trend is not None:
                trend = _object(trend, _CLASSES["Win"])
                version = trend.get("version")
                if isinstance(version, str) and re.fullmatch(r"[0-9]{1,3}\.[0-9]{1,3}(?:\.[0-9]{1,3})?", version):
                    trend_version = version
        return {
            "source": "OP.GG",
            "source_url": f"https://op.gg/lol/champions/{champion['key'].lower()}/build/{role.lower()}",
            "champion": copy.deepcopy(champion), "role": role,
            "available_roles": available_roles,
            "requested_filters": dict(_FILTERS), "patch": None,
            "source_trend_version": trend_version,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "rune_pages": pages, "item_builds": builds,
        }
