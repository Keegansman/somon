import copy
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock

import engine
import server
from test_engine import raw, objective
from test_purchase_guide import FakeClient


class MatchPanelTests(unittest.TestCase):
    def setUp(self):
        self.app = server.CoachApp.__new__(server.CoachApp)
        self.app.engine = engine.Engine(copy.deepcopy(engine.DEFAULT_SETTINGS))
        self.app.settings = {'mode': 'live'}
        self.app.purchase_selection = {'saved': False, 'automatic': False}
        self.app.purchase_overlay_plan = None
        self.app.purchase_guide = Mock()
        self.app.purchase_guide._lock = threading.Lock()

    def update(self, reading, now):
        result = self.app.engine.update(reading, now=now)
        self.app.snapshot = result['snapshot']
        return self.app._build_match_panel(reading)

    def test_current_fields_are_not_filled_from_previous_reading(self):
        first = raw(at=30, gold=500)
        self.assertEqual(self.update(first, 30)['fields']['gold'], 500)
        second = raw(at=32, gold=500)
        del second['activePlayer']['currentGold']
        del second['allPlayers'][0]['scores']['creepScore']
        panel = self.update(second, 32)
        self.assertIsNone(panel['fields']['gold'])
        self.assertIsNone(panel['fields']['cs'])
        self.assertEqual(self.app.snapshot['player']['cs'], 80)

    def test_events_deduplicate_and_new_match_resets_them(self):
        event = objective(10, 20)
        self.update(raw(at=30, events=[event]), 30)
        panel = self.update(raw(at=32, events=[event]), 32)
        self.assertEqual(len(panel['events']), 1)
        panel = self.update(raw(at=1, champion='Lux'), 33)
        self.assertEqual(panel['events'], [])

    def test_backward_frame_does_not_replace_or_refresh_the_tab_reading(self):
        first = raw(at=30)
        first['allPlayers'][0]['items'] = [{'itemID': 1001, 'count': 1, 'slot': 0}]
        panel = self.app.match_panel = self.update(first, 30)
        snapshot = self.app.snapshot
        self.app.last_read_at = 100
        late = raw(at=29.5, gold=900)
        late['allPlayers'][0]['items'] = []
        self.app._consume(late, 'live', 31)
        self.assertIs(self.app.match_panel, panel)
        self.assertIs(self.app.snapshot, snapshot)
        self.assertEqual(self.app.last_read_at, 100)
        next_reading = copy.deepcopy(late)
        next_reading['gameData']['gameTime'] = 31
        self.update(next_reading, 32)
        self.assertEqual(self.app.snapshot['allies'][0]['items'], [])
        self.assertEqual(self.app.snapshot['game_time'], 31)

    def test_tab_objective_counts_survive_log_trimming_and_require_observed_data(self):
        towers = [objective(i, 20, 'LegacyName', 'TurretKilled') for i in range(41)]
        self.update(raw(at=30, events=towers), 30)
        snapshot = self.app.snapshot
        self.assertEqual(len(snapshot['objectives']), 40)
        self.assertEqual(snapshot['objective_totals']['Torre destruída'], {'ORDER': 41, 'CHAOS': 0, 'unknown': 0})
        missing = raw(at=31)
        del missing['events']
        self.update(missing, 31)
        self.assertIsNone(self.app.snapshot['objective_totals'])
        unattributed = objective(41, 31, '', 'HeraldKill')
        self.update(raw(at=32, events=towers + [unattributed]), 32)
        totals = self.app.snapshot['objective_totals']
        self.assertEqual(totals['Torre destruída'], {'ORDER': 41, 'CHAOS': 0, 'unknown': 0})
        self.assertEqual(totals['Arauto abatido'], {'ORDER': 0, 'CHAOS': 0, 'unknown': 1})
        self.update(raw(at=0), 33)
        self.assertEqual(self.app.snapshot['objective_totals']['Torre destruída'], {'ORDER': 0, 'CHAOS': 0, 'unknown': 0})

    def test_tab_keeps_confirmed_objectives_when_an_alias_is_ambiguous(self):
        events = [objective(1, 20, 'Duplicado'), objective(2, 21, 'Rafael#BR1'),
                  {**objective(3, 22, 'Duplicado'), 'KillerTeam': 'CHAOS'},
                  {**objective(4, 23, 'Rafael#BR1'), 'KillerTeam': 'CHAOS'}]
        reading = raw(at=30, events=events)
        for player in reading['allPlayers']:
            player['summonerName'] = 'Duplicado'
        self.update(reading, 30)
        self.assertEqual([event['team'] for event in self.app.snapshot['objectives']],
                         ['unknown', 'ORDER', 'CHAOS', 'unknown'])
        reading['gameData']['gameTime'] = 31
        self.update(reading, 31)
        self.assertEqual(self.app.snapshot['objective_totals']['Dragão abatido'],
                         {'ORDER': 1, 'CHAOS': 1, 'unknown': 2})

    def test_observed_local_role_is_separate_from_coach_preference(self):
        self.app.engine.configure({'role': 'SUPPORT'})
        self.update(raw(at=30, role='TOP'), 30)
        self.assertEqual(self.app.snapshot['allies'][0]['role'], 'SUPPORT')
        self.assertEqual(self.app.snapshot['allies'][0]['observed_role'], 'TOP')
        self.update(raw(at=31, role=''), 31)
        self.assertEqual(self.app.snapshot['allies'][0]['observed_role'], 'AUTO')

    def test_switching_to_live_starts_existing_price_worker_without_a_build(self):
        with tempfile.TemporaryDirectory() as directory:
            app = server.CoachApp(directory, no_voice=True, no_notifications=True, no_overlay=True)
            try:
                app.configure({'mode': 'demo'})
                app.worker = Mock()
                app.purchase_guide = Mock()
                app.configure({'mode': 'live'})
                app.purchase_guide.start.assert_called_once_with()
                self.assertIsNone(app.purchase_overlay_plan)
                self.assertIsNone(app.snapshot)
                app.configure({'mode': 'live'})
                app.purchase_guide.start.assert_called_once_with()
            finally:
                app.worker = None
                app.close()

    def test_editorial_purchase_status_uses_current_inventory_to_price_recipe(self):
        app = self.app
        app.settings['paused'] = False
        app.connection, app.current_complete = 'connected', False
        app.last_good_at = time.monotonic()
        app.purchase_guide = server.PurchaseGuide(FakeClient())
        self.assertTrue(app.purchase_guide.load_catalog())
        chosen = {'core_ids': [300], 'starter_ids': [], 'boots_ids': []}
        app.purchase_guide.set_build(103, 'MID', chosen, 'Ahri')
        app.purchase_overlay_plan = {'champion_id': 103, 'role': 'MID', 'build': chosen}
        app.complete_builds = {'builds': [{'id': 'fixture', 'champion_id': 103, 'role': 'MID',
                                          'mode': 'RIFT', 'items': {'core': [300], 'starter': [], 'boots': []}}]}
        reading = raw(at=30, gold=100)
        reading['allPlayers'][0]['items'] = [{'itemID': 100, 'count': 1, 'slot': 0}]
        self.update(reading, 30)
        status = app._purchase_status()
        self.assertEqual(status['editorial_core'][0]['id'], 300)
        self.assertEqual(status['target']['remaining_cost'], 1650)
        self.assertEqual(status['upcoming'][0]['missing_gold'], 250)
        reading['gameData']['gameTime'] = 31
        reading['allPlayers'][0]['items'].append({'itemID': 101, 'count': 1, 'slot': 1})
        self.update(reading, 31)
        self.assertEqual(app._purchase_status()['target']['remaining_cost'], 1250)
        del reading['activePlayer']['currentGold']
        reading['gameData']['gameTime'] = 32
        self.update(reading, 32)
        unavailable = app._purchase_status()
        self.assertFalse(unavailable['available'])
        self.assertIn('ouro atual', unavailable['message'])
        self.assertEqual(unavailable['editorial_name'], 'fixture')
        self.assertEqual(unavailable['editorial_core'], status['editorial_core'])
        self.assertIsNone(unavailable['target'])
        original = app.complete_builds['builds'][0]
        app.complete_builds['builds'].append({**original, 'id': 'alternative', 'name': 'Configuração alternativa'})
        ambiguous = app._purchase_status()
        self.assertIsNone(ambiguous['editorial_name'])
        self.assertEqual(ambiguous['editorial_core'], status['editorial_core'])
        app.purchase_selection['editorial_id'] = 'alternative'
        self.assertEqual(app._purchase_status()['editorial_name'], 'Configuração alternativa')
        self.app.snapshot['player']['role'] = 'TOP'
        self.app.snapshot['player']['gold_exact'] = 100
        mismatch = app._purchase_status()
        self.assertEqual(mismatch['editorial_context_message'], 'A build escolhida é de outra função.')

    def test_demo_and_automatic_build_remain_separate(self):
        self.app.purchase_overlay_plan = {'build': {'core_ids': [1001]}}
        self.app.purchase_selection = {'automatic': True}
        panel = self.update(raw(at=30), 30)
        self.assertEqual(panel['build'], [])
        self.app.settings['mode'] = 'demo'
        self.app.purchase_selection = {'automatic': False}
        panel = self.update(raw(at=32), 32)
        self.assertEqual(panel['state'], 'demonstração')
        self.assertEqual(panel['build'], [])

    def test_tab_only_projects_observed_prices_and_explicit_local_identity(self):
        reading = raw(at=30)
        reading['allPlayers'][0].update(riotIdGameName='Rafael', riotIdTagLine='BR1',
                                        items=[{'itemID': 1001, 'count': 1, 'slot': 0}])
        reading['allPlayers'][1].update(skinID=5, items=[{'itemID': 1055, 'count': 1, 'slot': 2},
                                                        {'itemID': 3340, 'count': 1, 'slot': 6}])
        self.app.purchase_guide.observed_prices.return_value = {1001: 300, 1055: 450}
        panel = self.update(reading, 30)
        self.app.purchase_guide.observed_prices.assert_called_once_with({1001, 1055})
        self.assertEqual(panel['tab']['equipment_prices'], {1001: 300, 1055: 450})
        self.assertEqual(panel['tab']['own_riot_id'], 'Rafael#BR1')
        self.assertNotIn('OpponentSecret', str(panel))
        self.assertNotIn('tab', self.app._build_match_panel(reading, include_tab=False))
        self.assertEqual(self.app.snapshot['enemies'][0]['skin_id'], 5)
        self.assertTrue(self.app.snapshot['enemies'][0]['items_available'])
        self.app.settings['mode'] = 'demo'
        self.assertEqual(self.update(reading, 31)['tab'], {'equipment_prices': {}})

    def test_tab_compound_identity_is_local_visible_and_consistent(self):
        reading = raw(at=30)
        self.assertEqual(self.update(reading, 30)['tab']['own_riot_id'], reading['activePlayer']['riotId'])
        own = reading['allPlayers'][0]
        for fields in ({'riotIdGameName': 'Outro'}, {'isAnonymous': True}, {'riotIdTagLine': 'XX'}):
            with self.subTest(fields=fields):
                rejected = copy.deepcopy(reading)
                rejected['allPlayers'][0].update(fields)
                self.assertNotIn('own_riot_id', self.app._build_match_panel(rejected)['tab'])
        reading['activePlayer']['isAnonymous'] = True
        self.assertNotIn('own_riot_id', self.app._build_match_panel(reading)['tab'])
        del reading['activePlayer']['isAnonymous']
        reading['allPlayers'].append(copy.deepcopy(own))
        self.assertIsNone(self.app._build_match_panel(reading))

    def test_selects_exact_editorial_build_through_existing_purchase_plan(self):
        app = self.app
        app.lock = threading.RLock()
        app.stop_event = threading.Event()
        app.saved_purchase_plans = Mock()
        app.purchase_guide.set_build.return_value = {}
        app._clear_purchase_overlay = Mock()
        app._purchase_context = Mock(return_value=('session', 'renekton', 'TOP', 11, 'RIFT'))
        app.offline_builds = {'champions': [{'id': 58, 'name': 'Renekton'}]}
        app.complete_builds = {'builds': [{'id': 'renekton_top_principal', 'champion_id': 58, 'role': 'TOP',
                                         'mode': 'RIFT', 'items': {'core': [6692, 3071], 'starter': [1055], 'boots': [3047]}}]}
        query = {'editorial_id': 'renekton_top_principal', 'champion_id': 58, 'role': 'TOP', 'mode': 'RIFT'}
        with self.assertRaises(server.PreparationError):
            app.preparation_plan({**query, 'role': 'MID'})
        app.purchase_guide.set_build.assert_not_called()
        app.preparation_plan(query)
        app.purchase_guide.set_build.assert_called_once_with(champion_id=58, champion_name='Renekton',
            role='TOP', mode='RIFT', build={'core_ids': [6692, 3071], 'starter_ids': [1055], 'boots_ids': [3047]})
        self.assertFalse(app.purchase_selection['automatic'])
        self.assertEqual(app.purchase_selection['editorial_id'], 'renekton_top_principal')
        self.assertNotIn('editorial_id', app.saved_purchase_plans.save.call_args.args[0])
