"""Queue/party status stays read-only, transient and separate from real games."""
import copy
import json
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from server import CoachApp


def party():
    return {'available': True, 'fresh': True, 'phase': 'Matchmaking', 'queue_id': 440,
            'queue_type': 'ranked_flex', 'queue_label': 'Ranqueada Flex',
            'ranked_confirmed': True, 'search_state': 'searching', 'elapsed_seconds': 102,
            'party_size': 2, 'party_status': 'duo', 'message': 'Grupo confirmado no cliente.',
            'observed_at': '2026-10-26T04:15:00+00:00', 'age_seconds': 0}


class QueueIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.app = CoachApp(self.tmp.name, no_voice=True, no_notifications=True, no_overlay=True)
        self.addCleanup(self.app.close)
        self.service = self.app.queue_status = MagicMock()
        self.value = party()
        self.service.status.side_effect = lambda: self.value

    def test_current_queue_and_duo_are_visible_before_a_live_game_exists(self):
        self.app.settings['mode'] = 'live'
        self.app.connection = 'waiting'
        self.assertIsNone(self.app.snapshot)
        result = self.app.state()
        self.assertEqual(result['client_session']['queue_id'], 440)
        self.assertEqual(result['client_session']['party_size'], 2)
        self.assertTrue(result['client_session']['fresh'])
        self.assertIsNone(result['snapshot'])
        self.assertEqual(self.app.history, [])
        self.service.status.assert_called_once_with()
        self.service.step.assert_not_called()

    def test_demo_and_shutdown_hide_live_queue_without_reading_the_service(self):
        for mode, stopped in [('demo', False), ('live', True)]:
            with self.subTest(mode=mode, stopped=stopped):
                self.app.settings['mode'] = mode
                if stopped:
                    self.app.stop_event.set()
                result = self.app.state()['client_session']
                self.assertFalse(result['available'])
                self.assertFalse(result['fresh'])
                self.assertNotIn('party_size', result)
                self.assertNotIn('queue_id', result)
        self.service.status.assert_not_called()

    def test_state_is_a_copy_and_queue_data_never_enters_export_or_history(self):
        self.app.settings['mode'] = 'live'
        result = self.app.state()
        result['client_session']['party_size'] = 5
        self.assertEqual(self.value['party_size'], 2)
        exported = json.dumps(self.app.export())
        for field in ('client_session', 'party_size', 'queue_id', 'elapsed_seconds'):
            self.assertNotIn(field, exported)
        self.assertEqual(self.app.history, [])

    def test_mode_changes_invalidate_the_previous_group_immediately(self):
        before = copy.deepcopy(self.app.history)
        self.app.configure({'mode': 'live'})
        self.service.clear.assert_called_once_with()
        self.service.clear.reset_mock()
        self.app.configure({'mode': 'demo'})
        self.service.clear.assert_called_once_with()
        self.assertFalse(self.app.state()['client_session']['available'])
        self.assertEqual(self.app.history, before)

    def test_worker_lifecycle_is_independent_from_the_game_poll(self):
        self.app.configure({'mode': 'demo'})  # This fixture explicitly exercises Demo.
        with patch.object(self.app.patch_catalog, 'start'), patch.object(self.app.preparation, 'start'), patch.object(self.app.item_assets, 'start'), \
                patch.object(self.app.champion_assets, 'start'), \
                patch.object(self.app.player_profiles, 'start'), \
                patch.object(self.app.friend_highlights, 'start') as friends, \
                patch.object(self.app.lcu_history, 'start'), \
                patch('server.threading.Thread') as thread:
            self.app.start()
        self.service.start.assert_called_once_with()
        friends.assert_called_once_with()
        thread.return_value.start.assert_called_once_with()
        self.app.close()
        self.service.close.assert_called_once_with()


if __name__ == '__main__':
    unittest.main()
