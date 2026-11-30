import hashlib
import tempfile
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from history_store import HistoryStore
from match_details import identity_key
from server import CoachApp


class CachedTeammatesTests(unittest.TestCase):
    def test_read_only_profile_identity_teams_and_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HistoryStore(directory, MagicMock())
            profiles = [{'id': 'p', 'puuid': 'a' * 40, 'region': 'BR1'},
                        {'id': 'other', 'puuid': 'b' * 40, 'region': 'BR1'}]
            for profile in profiles:
                for index in range(9):
                    match_id = f'BR1_{index + 1}'
                    store.add_official(profile['id'], match_id, {'profile_id': profile['id'], 'match_id': match_id,
                                                               'created_at': '2026-11-20T10:00:00Z'})
                    board = {'participants': [{'selected': True, 'team': 200, 'name': 'Self#TEST'},
                                              {'selected': False, 'team': 200, 'name': f'Friend{profile["id"]}#TEST'},
                                              {'selected': False, 'team': 100, 'name': 'Enemy#TEST'}]}
                    if index == 2:
                        board['participants'].append({'selected': True, 'team': 100, 'name': 'Ambiguous#TEST'})
                    store.add_official_details(profile['id'], match_id, identity_key(profile), {'scoreboard': board})
            before = hashlib.sha256(store.path.read_bytes()).hexdigest()
            data = store.cached_teammates('p', identity_key(profiles[0]))
            self.assertEqual(data, {f'BR1_{i}': ['Friendp#TEST'] for i in range(1, 10) if i != 3})
            self.assertEqual(len(data), 8)
            self.assertEqual(store.cached_teammates('p', identity_key(profiles[1])), {})
            accounts = {'selected_id': 'p', 'profiles': profiles}
            app = SimpleNamespace(lock=threading.RLock(), history_store=store,
                                  player_profiles=SimpleNamespace(accounts=lambda: accounts),
                                  lcu_history=SimpleNamespace(status=lambda: {}),
                                  _official_sync={'message': 'Sincronização não iniciada.'})
            payload = CoachApp.official_status(app)
            self.assertTrue(payload['cached_teammates_available'])
            self.assertEqual(payload['cached_teammates'], data)
            accounts['selected_id'] = 'other'
            self.assertEqual(CoachApp.official_status(app)['cached_teammates']['BR1_1'], ['Friendother#TEST'])
            self.assertEqual(hashlib.sha256(store.path.read_bytes()).hexdigest(), before)

    def test_missing_database_is_not_created(self):
        with tempfile.TemporaryDirectory() as directory:
            store = HistoryStore(directory, MagicMock())
            self.assertEqual(store.cached_teammates('p', 'identity'), {})
            self.assertFalse(store.path.exists())


if __name__ == '__main__':
    unittest.main()
