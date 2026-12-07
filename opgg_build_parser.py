"""Parser diagnóstico conservador; nenhuma consulta ou ativação de rede."""
import html
import re
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

MAX_BYTES = 1_500_000
ROLES = {'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'}


class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ignore = 0; self.title = ''; self.in_title = False; self.canonicals = []
        self.select = None; self.selections = {}; self.active = []
        self.table = None; self.row = None; self.cell = None; self.tables = []

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in ('script', 'style'): self.ignore += 1; return
        if self.ignore: return
        if tag == 'title': self.in_title = True
        elif tag == 'link' and attrs.get('rel') == 'canonical': self.canonicals.append(attrs.get('href'))
        elif tag == 'select': self.select = attrs.get('id')
        elif tag == 'option' and self.select and 'selected' in attrs:
            self.selections.setdefault(self.select, []).append(attrs.get('value'))
        elif tag == 'a' and {'bg-main-500', 'text-white'}.issubset(set(attrs.get('class', '').split())):
            self.active.append(attrs.get('href', ''))
        elif tag == 'table':
            if self.table is not None: raise ValueError('nested table')
            self.table = []
        elif tag == 'tr' and self.table is not None: self.row = []
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = {'tag': tag, 'text': [], 'images': []}; self.row.append(self.cell)
        elif tag == 'img' and self.cell is not None:
            self.cell['images'].append((attrs.get('src', ''), attrs.get('alt', '')))

    def handle_data(self, data):
        if self.ignore: return
        if self.in_title: self.title += data
        if self.cell is not None and data.strip(): self.cell['text'].append(data.strip())

    def handle_endtag(self, tag):
        if tag in ('script', 'style'):
            if self.ignore: self.ignore -= 1
            return
        if self.ignore: return
        if tag == 'title': self.in_title = False
        elif tag == 'select': self.select = None
        elif tag in ('td', 'th'): self.cell = None
        elif tag == 'tr' and self.row is not None:
            self.table.append(self.row); self.row = None
        elif tag == 'table' and self.table is not None:
            self.tables.append(self.table); self.table = None


def parse_ranked_builds(raw, champion_key, champion_name, role, patch, rules=None):
    """Retorna opções comprovadas ou [] quando qualquer contexto for ambíguo."""
    if not isinstance(raw, bytes) or len(raw) > MAX_BYTES: return []
    if not isinstance(champion_key, str) or not re.fullmatch(r'[A-Za-z][A-Za-z0-9_]{0,59}', champion_key): return []
    if not isinstance(champion_name, str) or not champion_name.strip() or role not in ROLES: return []
    if not isinstance(patch, str) or not re.fullmatch(r'\d{1,3}\.\d{1,3}', patch): return []
    path = f'/lol/champions/{champion_key.lower()}/build/{role.lower()}'
    try:
        page = _Page(); page.feed(raw.decode('utf-8', 'strict')); page.close()
        if page.canonicals != ['https://op.gg' + path]: return []
        if not re.match(r'^' + re.escape(champion_name.strip()) + r'\s+Build\s+Patch\s+' + re.escape(patch) + r'(?:\D|$)', html.unescape(page.title), re.I): return []
        for key, value in (('selectTier', 'emerald_plus'), ('headerFilterRegion', 'global'), ('selectVersion', patch), ('languageSwitcher', 'en_US')):
            if page.selections.get(key) != [value]: return []
        active = []
        for href in page.active:
            parsed = urlsplit(href); query = parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
            if parsed.scheme or parsed.netloc or parsed.path != path: continue
            if query == {'patch':[patch], 'region':['global'], 'tier':['emerald_plus'], 'type':['ranked']}: active.append(href)
        if len(active) != 1: return []
        tables = [table for table in page.tables if table and len(table[0]) == 1 and table[0][0]['tag'] == 'th' and table[0][0]['text'] == ['Core builds']]
        if len(tables) != 1 or not 1 <= len(tables[0])-1 <= 10: return []
        from build_sanitizer import BuildRules
        policy = BuildRules('RIFT', champion_key=champion_key, rules=rules)
        result = []; seen = set()
        for row in tables[0][1:]:
            if len(row) != 3 or any(cell['tag'] != 'td' for cell in row): return []
            images, metrics, outcome = row[0]['images'], row[1]['text'], row[2]['text']
            if not 1 <= len(images) <= 6 or len(metrics) != 3 or metrics[2] != 'Games' or len(outcome) != 1: return []
            ids = []; names = []
            for src, name in images:
                parsed = urlsplit(src)
                match = re.fullmatch(r'/meta/images/lol/(\d{1,3}\.\d{1,3})\.\d{1,3}/item/([1-9]\d{0,6})\.png', parsed.path)
                if parsed.scheme != 'https' or parsed.netloc != 'opgg-static.akamaized.net' or not match or match[1] != patch: return []
                if not name or len(name) > 80 or not all(c.isprintable() for c in name): return []
                ids.append(int(match[2])); names.append(name)
            if not re.fullmatch(r'\d{1,3}(?:\.\d{1,2})?%', metrics[0]) or not re.fullmatch(r'\d{1,3}(?:,\d{3})*', metrics[1]) or not re.fullmatch(r'\d{1,3}(?:\.\d{1,2})?%', outcome[0]): return []
            pick, games, win = float(metrics[0][:-1])/100, int(metrics[1].replace(',', '')), float(outcome[0][:-1])/100
            if not 0 <= pick <= 1 or not 1 <= games <= 100_000_000 or not 0 <= win <= 1: return []
            cleaned = policy.clean_items({'core': ids})['core']
            signature = tuple(cleaned)
            if not cleaned: continue
            if signature in seen: continue
            seen.add(signature)
            labels = dict(zip(ids, names))
            result.append({'core_ids':cleaned, 'core_names':[labels.get(item) or policy.item(item)['name'] for item in cleaned],
                           'sample_games':games if cleaned == ids else None, 'wins':None,
                           'pick_rate':pick if cleaned == ids else None, 'published_win_rate':win if cleaned == ids else None})
        return result
    except (ValueError, TypeError, UnicodeError, OverflowError, RecursionError):
        return []
