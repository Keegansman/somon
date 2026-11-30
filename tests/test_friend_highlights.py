import copy
import json
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from friend_highlights import FriendHighlights
from league_client import LeagueClient, LeagueClientError

FRIEND = 'F' * 24
OTHER = 'O' * 24


def player(name, champion, team='ORDER', **fields):
    return dict(riotIdGameName=name, riotIdTagLine='BR1', riotId=name + '#BR1',
                championName=champion, team=team, **fields)


def raw():
    own = player('Own', 'Varus')
    return {'activePlayer': own, 'allPlayers': [own, player('Ally', 'Malphite'),
                                               player('Other', 'Yone'), player('Enemy', 'Ahri', 'CHAOS')]}


class Client:
    def __init__(self):
        self.calls = []
        self.phase = 'InProgress'
        self.friends = frozenset({FRIEND})
        self.hook = None

    def player_phase(self):
        self.calls.append('phase')
        return self.phase

    def friend_puuids(self):
        self.calls.append('friends')
        if self.hook:
            self.hook()
        return self.friends

    def lookup_summoner(self, identity):
        self.calls.append(identity)
        name, tag = identity.split('#')
        return {'gameName': name, 'tagLine': tag, 'puuid': FRIEND if name == 'Ally' else OTHER}


class FriendHighlightTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.client = Client()
        self.service = FriendHighlights(self.client, clock=lambda: self.now)
        self.addCleanup(self.service.close)
        self.reading = raw()
        self.service.observe(self.reading, {}, 'game-1')

    def test_exact_friend_ally_only_and_no_private_data_in_status(self):
        self.assertTrue(self.service.step())
        state = self.service.status()
        self.assertEqual(state['players'], [{'team': 'ally', 'champion': 'Malphite',
                                            'champion_id': None, 'self': False, 'friend': True}])
        self.assertNotIn('Own#BR1', self.client.calls)
        self.assertNotIn('Enemy#BR1', self.client.calls)
        encoded = json.dumps(state)
        for secret in (FRIEND, OTHER, 'Ally#BR1', 'puuid', 'riotId'):
            self.assertNotIn(secret, encoded)

    def test_status_only_reads_ram_and_returns_copies(self):
        self.service.step()
        calls = list(self.client.calls)
        state = self.service.status()
        state['players'].clear()
        self.assertEqual(len(self.service.status()['players']), 1)
        self.assertEqual(self.client.calls, calls)

    def test_missing_tag_hidden_identity_and_duplicate_identity_are_never_looked_up(self):
        for alter in ('tag', 'hidden', 'duplicate'):
            with self.subTest(alter=alter):
                reading = raw()
                if alter == 'tag':
                    reading['allPlayers'][1].pop('riotIdTagLine')
                elif alter == 'hidden':
                    reading['allPlayers'][1]['isAnonymized'] = True
                else:
                    reading['allPlayers'].append(copy.deepcopy(reading['allPlayers'][1]))
                self.service.clear()
                self.client.calls.clear()
                self.service.observe(reading, {}, 'game-1')
                self.service.step()
                self.assertNotIn('Ally#BR1', self.client.calls)
                self.assertEqual(self.service.status()['players'], [])

    def test_lookup_name_or_tag_mismatch_cannot_confirm_a_friend(self):
        with patch.object(self.client, 'lookup_summoner', return_value={
                'gameName': 'Ally', 'tagLine': 'OTHER', 'puuid': FRIEND}):
            self.service.step()
        self.assertEqual(self.service.status()['players'], [])

    def test_duplicate_champion_rows_are_not_marked(self):
        self.reading['allPlayers'][2]['championName'] = 'Malphite'
        self.service.observe(self.reading, {}, 'game-1')
        self.service.step()
        self.assertEqual(self.service.status()['players'], [])

    def test_stale_pause_or_new_session_clears_marks(self):
        self.service.step()
        self.assertTrue(self.service.status()['players'])
        self.now += 5
        self.assertFalse(self.service.status()['available'])
        self.service.observe(self.reading, {}, 'game-2')
        self.assertEqual(self.service.status()['players'], [])
        self.service.step()
        self.assertEqual(self.service.status(allowed=False)['players'], [])

    def test_failure_or_phase_change_does_not_retain_previous_mark(self):
        self.service.step()
        self.now += 15
        self.service.observe(self.reading, {}, 'game-1')
        with patch.object(self.client, 'friend_puuids', side_effect=RuntimeError('PRIVATE_TOKEN')):
            self.service.step()
        self.assertFalse(self.service.status()['available'])
        self.now += 5
        self.service.observe(self.reading, {}, 'game-1')
        self.client.hook = lambda: setattr(self.client, 'phase', 'EndOfGame')
        self.service.step()
        self.assertEqual(self.service.status()['players'], [])

    def test_clear_during_request_discards_late_result(self):
        self.client.hook = self.service.clear
        self.service.step()
        self.assertFalse(self.service.status()['fresh'])

    def test_friend_removal_is_refreshed_after_new_reading(self):
        self.service.step()
        self.client.friends = frozenset()
        self.now += 15
        self.service.observe(self.reading, {}, 'game-1')
        # A stale observation deliberately invalidates identity caches as well.
        self.service.step()
        self.assertEqual(self.service.status()['players'], [])

    def test_repeated_fresh_observation_keeps_identity_cache_bounded_to_allies(self):
        self.service.step()
        for _ in range(15):
            self.now += 1
            self.service.observe(self.reading, {}, 'game-1')
        self.service.step()
        self.assertEqual(self.client.calls.count('Ally#BR1'), 1)
        self.assertEqual(self.client.calls.count('Other#BR1'), 1)
        self.assertLessEqual(len(self.service.identities), 4)


class FriendSourceTests(unittest.TestCase):
    def setUp(self):
        self.client = LeagueClient(discovery=lambda: [])

    def test_only_confirmed_friend_relationships_count(self):
        with patch.object(self.client, '_request', return_value=[
            {'relationshipOnRiot': 'friend', 'puuid': FRIEND},
            {'relationshipOnRiot': 'none', 'puuid': OTHER},
            {'relationshipOnRiot': 'pending', 'puuid': OTHER},
        ]) as request:
            self.assertEqual(self.client.friend_puuids(), frozenset({FRIEND}))
            request.assert_called_once_with('GET', '/lol-chat/v1/friends')

    def test_malformed_friend_list_fails_closed(self):
        for value in ({}, [None], [{'relationshipOnRiot': 'friend', 'puuid': '../private'}]):
            with self.subTest(value=value), patch.object(self.client, '_request', return_value=value):
                with self.assertRaises(LeagueClientError):
                    self.client.friend_puuids()

    def test_friend_api_is_read_only_fixed_path(self):
        with patch.object(self.client, '_credentials') as credentials:
            for method, path in [('POST', '/lol-chat/v1/friends'), ('DELETE', '/lol-chat/v1/friends'),
                                 ('GET', '/lol-chat/v1/friends?name=other')]:
                with self.assertRaises(LeagueClientError):
                    self.client._request(method, path)
            credentials.assert_not_called()


class FriendAppIntegrationTests(unittest.TestCase):
    def setUp(self):
        from server import CoachApp
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        self.addCleanup(self.app.close)
        self.service = self.app.friend_highlights = MagicMock()
        self.service.status.return_value = {'available': True, 'fresh': True, 'players': []}
        self.app.settings['mode'] = 'live'
        self.app.connection = 'connected'
        self.app.snapshot = {'game_time': 100, 'allies': []}
        self.app.last_good_at = time.monotonic()

    def test_public_friend_status_is_transient_and_export_excludes_it(self):
        self.assertIn('friend_highlights', self.app.state())
        self.service.status.assert_called_once_with(allowed=True)
        self.assertNotIn('friend_highlights', self.app.export())
        self.assertEqual(self.app.history, [])

    def test_inactive_match_blocks_friend_status(self):
        for attr, value in [('current_complete', True), ('connection', 'disconnected'),
                            ('last_good_at', time.monotonic() - 6), ('snapshot', None)]:
            with self.subTest(attr=attr):
                old = getattr(self.app, attr)
                setattr(self.app, attr, value)
                self.app.state()
                self.service.status.assert_called_with(allowed=False)
                setattr(self.app, attr, old)

    def test_pause_and_mode_changes_clear_friend_matches(self):
        self.app.configure({'paused': True})
        self.assertTrue(self.service.clear.called)
        self.app.state()
        self.service.status.assert_called_with(allowed=False)
        self.service.clear.reset_mock()
        self.app.configure({'mode': 'demo'})
        self.assertTrue(self.service.clear.called)

    def test_match_session_is_only_the_current_opaque_session_and_not_exported(self):
        self.app.engine.session_id = 'opaque-session-one'
        self.assertEqual(self.app.state()['app']['match_session'], 'opaque-session-one')
        self.app.engine.session_id = 'opaque-session-two'
        self.assertEqual(self.app.state()['app']['match_session'], 'opaque-session-two')
        self.assertNotIn('match_session', self.app.export())
        self.assertNotIn('match_session', self.app.export().get('settings', {}))
        self.assertEqual(self.app.history, [])

    def test_inactive_or_stale_context_hides_match_session(self):
        self.app.engine.session_id = 'opaque-session'
        for attr, value in [('current_complete', True), ('connection', 'disconnected'),
                            ('last_good_at', time.monotonic() - 6), ('snapshot', None)]:
            with self.subTest(attr=attr):
                old = getattr(self.app, attr)
                setattr(self.app, attr, value)
                self.assertIsNone(self.app.state()['app']['match_session'])
                setattr(self.app, attr, old)
        for key, value in [('mode', 'demo'), ('paused', True)]:
            old = self.app.settings[key]
            self.app.settings[key] = value
            self.assertIsNone(self.app.state()['app']['match_session'])
            self.app.settings[key] = old
        self.app.stop_event.set()
        self.assertIsNone(self.app.state()['app']['match_session'])
