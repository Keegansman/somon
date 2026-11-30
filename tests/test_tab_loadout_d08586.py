import copy
import json
import ssl
import unittest
from pathlib import Path

from demo import DemoSource
from engine import DEFAULT_SETTINGS, Engine, _tab_spell_id
from server import LiveData
from tests.test_engine import raw


class TabLoadoutTests(unittest.TestCase):
    def view(self, reading):
        return Engine(copy.deepcopy(DEFAULT_SETTINGS)).update(reading, now=1)['snapshot']

    def test_all_ten_players_and_source_immutability(self):
        reading = DemoSource(clock=lambda: 0).next()
        before = copy.deepcopy(reading)
        snapshot = self.view(reading)
        rows = snapshot['allies'] + snapshot['enemies']
        self.assertEqual(len(rows), 10)
        expected = {'Ahri': ([4, 14], 8112), 'Garen': ([4, 12], 8010), 'Vi': ([4, 11], 9923),
                    'Jinx': ([4, 21], 8008), 'Leona': ([4, 14], 8439), 'Lux': ([4, 21], 8229),
                    'Darius': ([4, 6], 8010), 'Lee Sin': ([4, 11], 8010),
                    'Caitlyn': ([4, 21], 8021), 'Nami': ([4, 3], 8214)}
        for row in rows:
            self.assertEqual((row['spells'], row['rune']), expected[row['champion']])
            self.assertNotIn('cooldown', json.dumps(row).lower())
            self.assertNotIn('summonerName', row)
            self.assertNotIn('rawDisplayName', row)
        self.assertEqual(reading, before)

    def test_live_raw_identifiers_and_localized_names(self):
        reading = raw()
        reading['allPlayers'][0]['summonerSpells'] = {
            'summonerSpellOne': {'rawDisplayName': 'GeneratedTip_SummonerSpell_SummonerFlash_DisplayName'},
            'summonerSpellTwo': {'displayName': 'Incendiar'},
        }
        reading['allPlayers'][0]['runes'] = {'keystone': {'id': 8112, 'displayName': 'Eletrocutar'}}
        reading['allPlayers'][1]['summonerSpells'] = {
            'summonerSpellOne': {'rawDisplayName': 'SummonerTeleport'},
            'summonerSpellTwo': {'displayName': 'Heal'},
        }
        reading['allPlayers'][1]['runes'] = {'keystone': {'id': 8229}}
        snapshot = self.view(reading)
        self.assertEqual(snapshot['allies'][0]['spells'], [4, 14])
        self.assertEqual(snapshot['allies'][0]['rune'], 8112)
        self.assertEqual(snapshot['enemies'][0]['spells'], [12, 7])
        self.assertEqual(snapshot['enemies'][0]['rune'], 8229)

    def test_missing_and_invalid_data_never_reuses_previous_reading(self):
        engine = Engine(copy.deepcopy(DEFAULT_SETTINGS))
        first = raw(at=30)
        first['allPlayers'][0].update(summonerSpells={'summonerSpellOne': {'id': 4},
                                                     'summonerSpellTwo': {'id': 11}},
                                     runes={'keystone': {'id': 8010}})
        engine.update(first, now=1)
        second = raw(at=32)
        second['allPlayers'][0].update(summonerSpells={'summonerSpellOne': {'id': 9999999},
                                                      'summonerSpellTwo': {'id': True}},
                                      runes={'keystone': {'id': 9999999}})
        snapshot = engine.update(second, now=2)['snapshot']
        self.assertEqual(snapshot['allies'][0]['spells'], [None, None])
        self.assertIsNone(snapshot['allies'][0]['rune'])
        self.assertEqual(snapshot['enemies'][0]['spells'], [None, None])
        self.assertIsNone(snapshot['enemies'][0]['rune'])
        for value in [None, [], 'bad', True, {'id': -1}, {'id': 4.0}, {'spellId': '4'},
                      {'rawDisplayName': 'Unknown', 'displayName': 'Flash'},
                      {'id': 999, 'rawDisplayName': 'SummonerFlash'},
                      {'rawDisplayName': 'X' * 10000}]:
            self.assertIsNone(_tab_spell_id(value))
        for value in [None, [], True, {'keystone': []}, {'keystone': {'id': True}},
                      {'keystone': {'id': '8010'}}, {'keystone': {'id': -1}}]:
            sample = raw()
            sample['allPlayers'][0]['runes'] = value
            self.assertIsNone(self.view(sample)['allies'][0]['rune'])

    def test_smite_variants_and_partial_slots(self):
        for key in ['SummonerSmiteAvatarOffensive', 'SummonerSmiteAvatarDefensive', 'SummonerSmiteAvatarUtility']:
            self.assertEqual(_tab_spell_id({'rawDisplayName': f'GeneratedTip_SummonerSpell_{key}_DisplayName'}), 11)
        reading = raw()
        reading['allPlayers'][0]['summonerSpells'] = {'summonerSpellTwo': {'spellId': 4}}
        self.assertEqual(self.view(reading)['allies'][0]['spells'], [None, 4])

    def test_demo_is_deterministic_and_does_not_leak_into_real(self):
        reading = DemoSource(clock=lambda: 0).next()
        self.assertEqual(reading, DemoSource(clock=lambda: 0).next())
        engine = Engine(copy.deepcopy(DEFAULT_SETTINGS))
        engine.update(reading, now=1)
        snapshot = engine.update(raw(at=10), now=2)['snapshot']
        self.assertEqual(snapshot['allies'][0]['spells'], [None, None])
        self.assertIsNone(snapshot['allies'][0]['rune'])

    def test_tls_configuration_remains_verified(self):
        context = LiveData().context
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)
        self.assertGreaterEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        self.assertTrue(Path('certs/riotgames.pem').is_file())


if __name__ == '__main__':
    unittest.main()
