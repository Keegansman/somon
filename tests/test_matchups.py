import copy
import json
from pathlib import Path
import tempfile
import unittest

from matchups import Matchups
from champion_assets import ChampionAssetsError


class Store:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.warning = ''

    def read(self, name, fallback):
        path = self.directory / name
        return json.loads(path.read_text(encoding='utf-8')) if path.exists() else copy.deepcopy(fallback)

    def write(self, name, value):
        path = self.directory / name
        temporary = path.with_suffix('.tmp')
        temporary.write_text(json.dumps(value), encoding='utf-8')
        temporary.replace(path)
        return True


class Assets:
    version = '16.21.1'

    def status(self):
        return {'version': self.version, 'available': True, 'champions': [
            {'id': 22, 'key': 'Ashe', 'name': 'Ashe'},
            {'id': 238, 'key': 'Zed', 'name': 'Zed'}]}


def details(path, limit):
    assert limit == 500_000
    key = path.split('/')[-1][:-5]
    assert key in {'Ashe', 'Zed'}
    ident = '22' if key == 'Ashe' else '238'
    return json.dumps({'data': {key: {'key': ident, 'passive': {'name': 'Passiva', 'description': 'Descrição geral'},
        'spells': [{'name': f'Habilidade {slot}', 'description': '<b>Texto público</b> do campeão.'}
                   for slot in 'QWER']}}}).encode()


class MatchupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = Store(self.temp.name)
        self.assets = Assets()
        self.guide = Matchups(self.store, self.assets, details)
        self.context = {'champion_id': 22, 'opponent_id': 238, 'mode': 'RIFT', 'role': 'MID'}

    def test_official_abilities_are_general_and_cached(self):
        result = self.guide.view(22, 238, 'RIFT', 'MID')
        self.assertEqual(result['patch'], '16.21.1')
        self.assertEqual(len(result['champion']['guide']['abilities']), 5)
        self.assertEqual(result['champion']['guide']['abilities'][1]['description'], 'Texto público do campeão.')
        self.assertIn('não contém um guia específico', result['message'])
        def offline(*_):
            raise ChampionAssetsError('offline')
        restarted = Matchups(self.store, self.assets, offline)
        self.assertFalse(restarted.view(22, 238, 'RIFT', 'MID')['opponent']['stale'])
        self.assets.version = '16.22.1'
        old = restarted.view(22, 238, 'RIFT', 'MID')
        self.assertTrue(old['champion']['stale'])
        self.assertEqual(old['champion']['guide']['version'], '16.21.1')

    def test_notes_persist_and_are_separated_by_mode_and_role(self):
        saved = self.guide.change_note({**self.context, 'text': 'Minha observação.'})
        self.assertEqual(saved['note']['text'], 'Minha observação.')
        again = Matchups(self.store, self.assets, details)
        self.assertEqual(again.view(22, 238, 'RIFT', 'MID')['note']['text'], 'Minha observação.')
        self.assertIsNone(again.view(22, 238, 'RIFT', 'TOP')['note'])
        aram = again.view(22, 238, 'ARAM', 'ARAM')
        self.assertIsNone(aram['note'])
        self.assertIn('modificadores de ARAM não foram confirmados', aram['message'])
        again.change_note({**self.context, 'text': 'Editada.'})
        self.assertEqual(again.view(22, 238, 'RIFT', 'MID')['note']['text'], 'Editada.')
        again.change_note({**self.context, 'text': ''})
        self.assertIsNone(again.view(22, 238, 'RIFT', 'MID')['note'])

    def test_invalid_inputs_and_file_preservation(self):
        with self.assertRaises(ValueError):
            self.guide.view(22, 22, 'RIFT', 'MID')
        with self.assertRaises(ValueError):
            self.guide.view(22, 238, 'ARAM', 'MID')
        with self.assertRaises(ValueError):
            self.guide.change_note({**self.context, 'text': 'x' * 4001})
        path = Path(self.temp.name) / 'matchup-notes.json'
        path.write_text('{"version": 9, "notes": {}}', encoding='utf-8')
        blocked = Matchups(self.store, self.assets, details)
        with self.assertRaises(ValueError):
            blocked.change_note({**self.context, 'text': 'não escrever'})
        self.assertEqual(path.read_text(encoding='utf-8'), '{"version": 9, "notes": {}}')

    def test_note_metadata_is_optional_and_visible_with_manual_statistics(self):
        note = self.guide.change_note({**self.context, 'text': 'Minha análise pessoal.',
                                      'sources': ['https://example.invalid/fonte'], 'date': '2026-11-09'})['note']
        self.assertEqual(note['date'], '2026-11-09')
        self.assertEqual(note['sources'], ['https://example.invalid/fonte'])
        saved = self.guide.change_note({**self.context, 'text': 'Editada.'})['note']
        self.assertEqual(saved['sources'], note['sources'])
        class Statistics:
            def query(self, context):
                return {'method': 'wilson', 'rows': [{'champion_id': 22, 'evidence': {'wins': 121}}]}
        restarted = Matchups(self.store, self.assets, details, statistics=Statistics())
        context = {key: value for key, value in self.context.items() if key != 'champion_id'}
        row = restarted.statistics_view(context)['rows'][0]
        self.assertEqual(row['name'], 'Ashe')
        self.assertEqual(row['note']['text'], 'Editada.')
        self.assertEqual(row['evidence'], {'wins': 121})
        self.assertIsNone(restarted.statistics_view({**context, 'role': 'TOP'})['rows'][0]['note'])
        for field in ({'sources':['javascript:alert(1)']}, {'date':'2026-02-30'}):
            with self.assertRaises(ValueError):
                restarted.change_note({**self.context, 'text': 'Inválida.', **field})
        restarted.change_note({**self.context, 'text': ''})
        self.assertIsNone(restarted.statistics_view(context)['rows'][0]['note'])


if __name__ == '__main__':
    unittest.main()
