import copy
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import zlib

from game_assets import GameAssets, MAX_CATALOG
from league_client import LeagueClientError, MAX_ICON


def png():
    def chunk(kind, data):
        return struct.pack('!I', len(data)) + kind + data + struct.pack('!I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('!IIBBBBB', 1, 1, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(b'\x00\x00\x00\x00\xff')) + chunk(b'IEND', b''))


def catalog():
    def style(style_id, other_id, ids):
        return {'id': style_id, 'name': 'Árvore ' + str(style_id),
                'iconPath': '/lol-game-data/assets/v1/perk-images/Styles/' + str(style_id) + '.png',
                'allowedSubStyles': [other_id], 'defaultSubStyle': other_id,
                'defaultPerks': ids + ([8211, 8212] if other_id == 8200 else [8011, 8012]) + [5005, 5008, 5001],
                'slots': [{'type': 'kKeyStone', 'perks': [ids[0]]}]
                         + [{'type': 'kMixedRegularSplashable', 'perks': [perk]} for perk in ids[1:]]
                         + [{'type': 'kStatMod', 'perks': [5005, 5008]},
                            {'type': 'kStatMod', 'perks': [5008, 5001]},
                            {'type': 'kStatMod', 'perks': [5001]}], 'unused': 'ignored-public-field'}
    styles = [style(8000, 8200, [8005, 8011, 8012, 8013]), style(8200, 8000, [8205, 8211, 8212, 8213])]
    perks = [{'id': value, 'name': '<b>Runa ' + str(value) + '</b>', 'shortDesc': 'Descrição <b>PT-BR</b>',
              'iconPath': '/lol-game-data/assets/v1/perk-images/Styles/Test/' + str(value) + '.png',
              'unused': 'ignored-public-field'}
             for value in [8005, 8011, 8012, 8013, 8205, 8211, 8212, 8213, 5005, 5008, 5001]]
    return styles, perks


class FakeClient:
    def __init__(self):
        self.styles, self.perks = catalog()
        self.pages = [{'id': 42, 'name': 'Minha página', 'current': True, 'isEditable': True,
                       'isDeletable': True, 'isTemporary': False, 'privateIdentity': 'PRIVATE_USER'},
                      {'id': 43, 'name': 'Predefinida', 'isEditable': False, 'isDeletable': False}]
        self.calls, self.assets, self.registered = [], [], []
        self.offline = False
        self.raw = png()

    def _request(self, method, path):
        self.calls.append((method, path))
        if self.offline:
            raise LeagueClientError('Cliente indisponível.')
        values = {'/lol-perks/v1/styles': self.styles, '/lol-perks/v1/perks': self.perks,
                  '/lol-perks/v1/pages': self.pages}
        return copy.deepcopy(values[path])

    def _register_asset_paths(self, values):
        self.registered.extend(value['iconPath'] for value in values)

    def _asset_request(self, path):
        self.assets.append(path)
        if self.offline:
            raise LeagueClientError('Cliente indisponível.')
        return self.raw


class GameAssetTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.client = FakeClient()
        self.now = [1_000_000]
        self.service = GameAssets(self.temp.name, client=self.client, clock=lambda: self.now[0])

    def test_editor_uses_local_names_options_and_public_icon_urls(self):
        result = self.service.rune_editor()
        self.assertTrue(result['available'])
        self.assertEqual(result['perks'][0]['name'], 'Runa 8005')
        self.assertEqual(result['perks'][0]['description'], 'Descrição PT-BR')
        self.assertEqual(result['perks'][0]['icon'], '/assets/game/perk/8005.png')
        self.assertEqual(result['styles'][0]['icon'], '/assets/game/style/8000.png')
        self.assertEqual(len(result['styles'][0]['slots']), 7)
        self.assertEqual(result['styles'][0]['default_sub_style'], 8200)
        self.assertEqual(len(result['styles'][0]['default_perks']), 9)
        self.assertEqual(result['pages'][0], {'id': 42, 'name': 'Minha página', 'current': True, 'editable': True})
        self.assertFalse(result['pages'][1]['editable'])
        self.assertNotIn('PRIVATE', json.dumps(result))
        self.assertTrue(all(method == 'GET' for method, _ in self.client.calls))

    def test_disk_contains_only_bounded_public_data_without_pages_or_identities(self):
        self.service.rune_editor()
        saved = (self.service.directory / 'runes.json').read_bytes()
        self.assertLess(len(saved), MAX_CATALOG)
        self.assertNotIn(b'PRIVATE', saved)
        self.assertNotIn('Minha página', saved.decode('utf-8'))
        self.assertNotIn('pages', json.loads(saved))
        self.assertNotIn('unused', saved.decode('utf-8'))

    def test_editor_catalog_and_cached_icon_survive_restart_offline_without_old_pages(self):
        self.service.rune_editor()
        raw, mime = self.service.icon('perk', 8005)
        self.assertEqual((raw, mime), (png(), 'image/png'))
        self.client.offline = True
        restarted = GameAssets(self.temp.name, client=self.client, clock=lambda: self.now[0])
        result = restarted.rune_editor()
        self.assertTrue(result['available'])
        self.assertEqual(result['pages'], [])
        self.assertEqual(restarted.icon('perk', 8005), (png(), 'image/png'))
        self.assertEqual(len(self.client.assets), 1)

    def test_catalog_and_icon_memory_cache_prevent_repeated_network(self):
        self.service.rune_editor()
        self.service.rune_editor()
        self.service.icon('style', 8000)
        self.service.icon('style', 8000)
        self.assertEqual(self.client.calls.count(('GET', '/lol-perks/v1/styles')), 1)
        self.assertEqual(self.client.calls.count(('GET', '/lol-perks/v1/pages')), 2)
        self.assertEqual(len(self.client.assets), 1)

    def test_expired_catalog_failure_keeps_public_data_and_throttles_retry(self):
        self.service.catalog()
        self.client.offline = True
        self.now[0] += 7 * 3600
        self.assertEqual(len(self.service.catalog()['styles']), 2)
        calls = len(self.client.calls)
        self.service.catalog()
        self.assertEqual(len(self.client.calls), calls)

    def test_invalid_kind_id_or_unknown_icon_never_reaches_binary_transport(self):
        self.service.catalog()
        for kind, icon_id in [('perk', True), ('perk', 0), ('perk', 999999), ('other', 8000), ([], 8000), ('perk', '../8005')]:
            with self.subTest(kind=kind, icon_id=icon_id), self.assertRaises(LeagueClientError):
                self.service.icon(kind, icon_id)
        self.assertEqual(self.client.assets, [])

    def test_catalog_rejects_external_svg_traversal_duplicate_or_invalid_slots(self):
        changes = [lambda styles, perks: perks[0].update(iconPath='https://example.com/private.png'),
                   lambda styles, perks: perks[0].update(iconPath='/lol-game-data/assets/v1/perk-images/../private.png'),
                   lambda styles, perks: perks[0].update(iconPath='/lol-game-data/assets/v1/perk-images/icon.svg'),
                   lambda styles, perks: perks.append(copy.deepcopy(perks[0])),
                   lambda styles, perks: styles[0]['slots'][0].update(perks=[999999]),
                   lambda styles, perks: styles[0].update(allowedSubStyles=[999999])]
        for change in changes:
            styles, perks = catalog()
            change(styles, perks)
            with self.assertRaises(LeagueClientError):
                GameAssets._catalog(styles, perks)

    def test_corrupt_oversized_or_extra_field_disk_catalog_is_not_trusted(self):
        self.service.catalog()
        path = self.service.directory / 'runes.json'
        original = path.read_text(encoding='utf-8')
        variants = ['{not json', 'x' * (MAX_CATALOG + 1), json.dumps(dict(json.loads(original), pages=['PRIVATE']))]
        for text in variants:
            path.write_text(text, encoding='utf-8')
            self.client.offline = True
            restarted = GameAssets(self.temp.name, client=self.client, clock=lambda: self.now[0])
            self.assertFalse(restarted.rune_editor()['available'])

    def test_non_png_oversized_and_invalid_dimensions_are_not_cached(self):
        self.service.catalog()
        variants = [b'<svg>test</svg>', b'\x89PNG\r\n\x1a\n', b'x' * (MAX_ICON + 1),
                    png()[:16] + (4096).to_bytes(4, 'big') + png()[20:]]
        for raw in variants:
            self.client.raw = raw
            with self.assertRaises(LeagueClientError):
                self.service.icon('perk', 8005)
        self.assertEqual(list(self.service.directory.glob('*.png')), [])

    def test_failing_atomic_catalog_cache_does_not_block_editor(self):
        with patch('game_assets.os.replace', side_effect=OSError('disk unavailable')):
            self.assertTrue(self.service.rune_editor()['available'])
        self.assertEqual(list(self.service.directory.glob('*.tmp')), [])

    def test_failing_atomic_icon_cache_keeps_image_in_memory_without_partial_file(self):
        self.service.catalog()
        with patch('game_assets.os.replace', side_effect=OSError('disk unavailable')):
            self.assertEqual(self.service.icon('perk', 8005), (png(), 'image/png'))
        self.assertEqual(list(self.service.directory.glob('*.tmp')), [])
        self.assertEqual(self.service.icon('perk', 8005), (png(), 'image/png'))
        self.assertEqual(len(self.client.assets), 1)


if __name__ == '__main__':
    unittest.main()
