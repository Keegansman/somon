import base64
import re
import unittest
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HTML = (ROOT / 'web/index.html').read_text(encoding='utf-8-sig')
CSS = (ROOT / 'web/style.css').read_text(encoding='utf-8-sig')

class DashboardMarkup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.views = []
        self.links = []
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if 'id' in attrs: self.ids.append(attrs['id'])
        if 'data-view' in attrs: self.views.append(attrs['data-view'])
        if 'data-go' in attrs: self.links.append(attrs['data-go'])

class DashboardPreviewTests(unittest.TestCase):
    def test_preview_and_navigation_are_identified(self):
        page = DashboardMarkup(); page.feed(HTML); page.close()
        self.assertEqual(len(page.ids), len(set(page.ids)))
        for view in page.views + page.links: self.assertIn('view-' + view, page.ids)
        for item in ('home-title', 'home-matches-title', 'home-champions-title', 'home-current-title'):
            self.assertIn(item, page.ids)
        self.assertIn('PRÉVIA VISUAL · DADOS DE EXEMPLO', (ROOT / 'web/app.js').read_text(encoding='utf-8-sig'))
        self.assertIn('id="home-preview" hidden', HTML)
        for champion in ('Ahri', 'Jinx', 'Yasuo'): self.assertIn('>' + champion + '</strong>', HTML)

    def test_real_dashboard_contains_no_preview_values(self):
        real = HTML.split('<div id="home-real"', 1)[1].split('<div id="home-preview"', 1)[0]
        for value in ('732', '56%', '3,8', 'JogadorExemplo', 'Platina II', 'Conta de exemplo'):
            self.assertNotIn(value, real)
        self.assertIn('data-go="riot-profile"', real)
        self.assertIn('id="home-profile-status"', real)

    def test_embedded_images_have_valid_headers_and_fallback(self):
        images = re.findall(r'url\("data:image/(jpeg|png);base64,([A-Za-z0-9+/=]+)"\)', CSS)
        self.assertEqual([kind for kind, _ in images], ['jpeg', 'png'] * 3)
        for kind, encoded in images:
            data = base64.b64decode(encoded, validate=True)
            self.assertTrue(data.startswith(b'\xff\xd8\xff' if kind == 'jpeg' else b'\x89PNG\r\n\x1a\n'))
            self.assertGreater(len(data), 10000)
        self.assertIn('background-color:#12334c', CSS)
        for number in (1, 2, 3):
            self.assertIn(f'.home-view .dv-champion-art.dv-p{number}', CSS)
            self.assertIn(f'.home-view .dv-portrait.dv-p{number}', CSS)

    def test_champion_art_uses_vertical_official_portraits(self):
        from struct import unpack
        for number in (1, 2, 3):
            match = re.search(r'\.home-view \.dv-champion-art\.dv-p' + str(number) + r'\{background-image:url\("data:image/jpeg;base64,([A-Za-z0-9+/=]+)"\)', CSS)
            self.assertIsNotNone(match)
            data = base64.b64decode(match.group(1), validate=True)
            offset = 2
            while offset < len(data):
                self.assertEqual(data[offset], 255)
                marker = data[offset + 1]; offset += 2
                length = unpack('>H', data[offset:offset + 2])[0]
                if marker in (0xc0, 0xc1, 0xc2):
                    height, width = unpack('>HH', data[offset + 3:offset + 7])
                    break
                offset += length
            else:
                self.fail('JPEG sem dimensões')
            self.assertGreater(height, width)
        self.assertIn('height:clamp(205px,18vw,250px)', CSS)
        self.assertIn('background-position:center top', CSS)

    def test_shared_read_status_hidden_only_with_home_selected(self):
        self.assertIn('.workspace:has(> #view-home:not([hidden])) > #last-read-status{display:none}', CSS)
        self.assertIn('id="last-read-status"', HTML)
        self.assertIn('function renderLastRead(app)', (ROOT / 'web/app.js').read_text(encoding='utf-8-sig'))

    def test_scrollbars_use_native_viewport_and_nested_styling(self):
        rules = CSS.split('/* DS-04A revisão 03', 1)[1].split('*/', 1)[1].split('/*', 1)[0]
        self.assertIn('html::-webkit-scrollbar,*::-webkit-scrollbar{width:8px;height:8px}', rules)
        self.assertIn('var(--shell-content,#020B12)', rules)
        self.assertIn('background:#126084;border-radius:8px', rules)
        self.assertIn('::-webkit-scrollbar-thumb:hover', rules)
        self.assertIn('.alert-feed,.analysis-text{scrollbar-width:auto;scrollbar-color:auto}', rules)
        self.assertNotRegex(rules, r'overflow(?:-[xy])?\s*:')

    def test_compact_layout_has_narrow_breakpoints(self):
        self.assertIn('.home-view .dv-profile,.home-view .dv-stat{min-height:122px}', CSS)
        self.assertIn('@media(max-width:900px){.home-view{margin-left:-6px;margin-right:-6px}}', CSS)
        self.assertIn('@media(max-width:650px)', CSS)
        self.assertEqual(CSS.count('{'), CSS.count('}'))

if __name__ == '__main__': unittest.main()
