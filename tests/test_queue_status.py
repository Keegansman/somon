"""Queue worker checks use public DTO fixtures, RAM and no live LCU calls."""
import copy
from datetime import datetime
import threading
import time
import unittest
from unittest.mock import patch

from queue_status import QueueStatus, TTL_SECONDS


def reading(**changes):
    value = {'available': True, 'phase': 'Matchmaking', 'queue_id': 440,
             'queue_type': 'ranked_flex', 'queue_label': 'Ranqueada Flex',
             'ranked_confirmed': True, 'search_state': 'searching',
             'elapsed_seconds': 42.5, 'party_size': 2, 'party_status': 'duo',
             'message': 'Mensagem pública da fonte.'}
    value.update(changes)
    return value


class Clock:
    def __init__(self): self.now = 100.0
    def __call__(self): return self.now
    def advance(self, amount): self.now += amount


class Client:
    def __init__(self):
        self.value = reading()
        self.calls = 0
        self.entered = threading.Event()
        self.release = None
    def queue_state(self):
        self.calls += 1
        value = copy.deepcopy(self.value)
        self.entered.set()
        if self.release is not None and not self.release.wait(5):
            raise RuntimeError('Test request was not released.')
        if isinstance(value, Exception):
            raise value
        return value


class QueueStatusTests(unittest.TestCase):
    def setUp(self):
        self.clock, self.client = Clock(), Client()
        self.enabled = True
        self.queue = QueueStatus(self.client, enabled=lambda: self.enabled, clock=self.clock)
        self.addCleanup(self.queue.close)

    def assert_cleared(self, value):
        self.assertFalse(value['available'])
        self.assertFalse(value['fresh'])
        self.assertIsNone(value['phase'])
        self.assertIsNone(value['queue_id'])
        self.assertEqual(value['queue_type'], 'unknown')
        self.assertFalse(value['ranked_confirmed'])
        self.assertEqual(value['search_state'], 'unknown')
        self.assertIsNone(value['elapsed_seconds'])
        self.assertIsNone(value['party_size'])
        self.assertEqual(value['party_status'], 'unknown')
        self.assertIsNone(value['observed_at'])
        self.assertIsNone(value['age_seconds'])

    def test_initial_state_is_explicitly_unknown_and_does_not_query(self):
        self.assert_cleared(self.queue.status())
        self.assertEqual(self.client.calls, 0)

    def test_success_is_fresh_public_only_and_deep_copied(self):
        self.client.value.update(puuid='PRIVATE_PUUID', members=[{'name': 'PRIVATE_NAME'}],
                                 raw={'secret': 'PRIVATE_TOKEN'}, queue_label='PRIVATE_LABEL', message='PRIVATE_BODY')
        self.assertTrue(self.queue.step())
        value = self.queue.status()
        self.assertEqual(set(value), set(reading()) | {'fresh', 'observed_at', 'age_seconds'})
        self.assertTrue(value['fresh'])
        self.assertEqual(value['queue_label'], 'Ranqueada Flex')
        self.assertEqual(value['party_status'], 'duo')
        self.assertEqual(value['elapsed_seconds'], 42.5)
        self.assertEqual(value['age_seconds'], 0)
        self.assertIsNotNone(datetime.fromisoformat(value['observed_at']).tzinfo)
        self.assertNotIn('PRIVATE', repr(value))
        value['message'] = 'modified'; value['party_size'] = 5
        self.assertEqual(self.queue.status()['party_size'], 2)
        self.assertNotEqual(self.queue.status()['message'], 'modified')

    def test_queue_types_require_exact_confirmed_id_and_keep_fixed_labels(self):
        for identifier, kind, ranked, label in (
                (420, 'ranked_solo_duo', True, 'Ranqueada Solo/Duo'),
                (440, 'ranked_flex', True, 'Ranqueada Flex'),
                (450, 'other', False, 'Outra fila'),
                (None, 'unknown', False, 'Fila não confirmada')):
            self.queue.clear()
            self.client.value = reading(queue_id=identifier, queue_type=kind, ranked_confirmed=ranked)
            with self.subTest(queue=identifier):
                self.assertTrue(self.queue.step())
                self.assertEqual(self.queue.status()['queue_label'], label)
                self.assertEqual(self.queue.status()['ranked_confirmed'], ranked)

    def test_invalid_or_ambiguous_dto_clears_previous_context_without_raw_errors(self):
        for value in (None, [], 'PRIVATE', {}, reading(available=False), reading(available=1),
                      reading(phase='PRIVATE_NAME'), reading(phase=['Lobby']), reading(phase='TerminatedInError'),
                      reading(search_state='PRIVATE'), reading(search_state='error'),
                      reading(queue_id=True), reading(queue_id=-1), reading(queue_id=100001),
                      reading(queue_id=420, queue_type='ranked_flex'), reading(ranked_confirmed=False),
                      reading(queue_id=450, queue_type='other', ranked_confirmed=True)):
            self.queue.clear(); self.client.value = reading(); self.queue.step()
            self.clock.advance(2)
            self.client.value = value
            with self.subTest(value=value):
                self.assertTrue(self.queue.step())
                result = self.queue.status()
                self.assert_cleared(result)
                self.assertNotIn('PRIVATE', repr(result))

    def test_unknown_search_does_not_invent_a_timer_or_discard_confirmed_group(self):
        self.client.value = reading(search_state='unknown', elapsed_seconds=99)
        self.queue.step()
        result = self.queue.status()
        self.assertTrue(result['available'])
        self.assertEqual(result['queue_id'], 440)
        self.assertEqual(result['party_size'], 2)
        self.assertEqual(result['search_state'], 'unknown')
        self.assertIsNone(result['elapsed_seconds'])

    def test_party_is_derived_only_from_current_valid_size_never_previous_group(self):
        for size, expected in ((1, 'solo'), (2, 'duo'), (3, 'group'), (5, 'group'),
                               (None, 'unknown'), (0, 'unknown'), (6, 'unknown'),
                               (True, 'unknown'), ('2', 'unknown')):
            self.queue.clear()
            self.client.value = reading(party_size=size, party_status='PRIVATE')
            self.queue.step()
            value = self.queue.status()
            with self.subTest(size=size):
                self.assertEqual(value['party_status'], expected)
                self.assertEqual(value['party_size'], size if expected != 'unknown' else None)
        self.queue.clear(); self.client.value = reading(); self.queue.step()
        self.clock.advance(2); self.client.value = reading(party_size=None); self.queue.step()
        self.assertIsNone(self.queue.status()['party_size'])

    def test_leaving_lobby_phases_removes_party_and_timer_even_if_source_repeats_them(self):
        for phase in ('GameStart', 'InProgress', 'Reconnect', 'WaitingForStats',
                      'PreEndOfGame', 'EndOfGame', 'None', 'CheckedIntoTournament'):
            self.queue.clear()
            self.client.value = reading(phase=phase)
            self.queue.step()
            value = self.queue.status()
            with self.subTest(phase=phase):
                self.assertTrue(value['available'])
                self.assertEqual(value['queue_id'], 440)
                self.assertIsNone(value['party_size'])
                self.assertEqual(value['party_status'], 'unknown')
                self.assertIsNone(value['elapsed_seconds'])
                self.assertEqual(value['search_state'], 'unknown')

    def test_timer_requires_searching_matchmaking_and_finite_nonnegative_number(self):
        for elapsed in (None, True, '12', -1, float('nan'), float('inf')):
            self.queue.clear(); self.client.value = reading(elapsed_seconds=elapsed); self.queue.step()
            with self.subTest(elapsed=elapsed): self.assertIsNone(self.queue.status()['elapsed_seconds'])
        for fields in ({'search_state': 'found'}, {'search_state': 'idle'},
                       {'search_state': 'canceled'}, {'phase': 'ReadyCheck'}, {'phase': 'ChampSelect'}):
            self.queue.clear(); self.client.value = reading(**fields); self.queue.step()
            with self.subTest(fields=fields): self.assertIsNone(self.queue.status()['elapsed_seconds'])
        self.queue.clear(); self.client.value = reading(elapsed_seconds=0); self.queue.step()
        self.assertEqual(self.queue.status()['elapsed_seconds'], 0)

    def test_ttl_expiry_clears_all_context_at_six_seconds_without_io(self):
        self.queue.step(); self.clock.advance(TTL_SECONDS - .001)
        self.assertTrue(self.queue.status()['fresh'])
        self.clock.advance(.001)
        self.assert_cleared(self.queue.status())
        self.assertEqual(self.client.calls, 1)

    def test_clock_going_backwards_invalidates_context(self):
        self.queue.step(); self.clock.advance(-1)
        self.assert_cleared(self.queue.status())

    def test_error_removes_previous_success_and_retry_is_bounded_then_resets_on_recovery(self):
        self.queue.step(); self.clock.advance(2)
        self.client.value = RuntimeError('PRIVATE token path /lockfile')
        self.assertTrue(self.queue.step())
        self.assert_cleared(self.queue.status())
        self.assertNotIn('PRIVATE', repr(self.queue.status()))
        for delay in (2, 4, 8, 16, 30, 30):
            previous = self.client.calls
            self.clock.advance(delay - .1)
            self.assertFalse(self.queue.step()); self.assertEqual(self.client.calls, previous)
            self.clock.advance(.1)
            self.assertTrue(self.queue.step()); self.assertEqual(self.client.calls, previous + 1)
        self.client.value = reading(party_size=1)
        self.clock.advance(30); self.assertTrue(self.queue.step())
        self.assertEqual(self.queue.status()['party_status'], 'solo')
        self.clock.advance(1.9); self.assertFalse(self.queue.step())
        self.clock.advance(.1); self.assertTrue(self.queue.step())

    def test_status_is_ram_only_and_does_not_query_or_open_files(self):
        self.queue.step()
        with (patch.object(self.client, 'queue_state', side_effect=AssertionError('network from status')),
              patch('builtins.open', side_effect=AssertionError('disk from status'))):
            for _ in range(10): self.assertTrue(self.queue.status()['fresh'])

    def test_disabled_mode_never_queries_and_clears_existing_context_immediately(self):
        self.enabled = False
        self.assertFalse(self.queue.step()); self.assertEqual(self.client.calls, 0)
        self.assert_cleared(self.queue.status())
        self.enabled = True; self.clock.advance(2); self.queue.step()
        self.assertTrue(self.queue.status()['available'])
        self.enabled = False
        self.assert_cleared(self.queue.status()); self.assertEqual(self.client.calls, 1)

    def test_enabled_callback_is_always_outside_state_lock_and_failure_disables(self):
        checks = []
        def enabled():
            acquired = self.queue._lock.acquire(blocking=False)
            checks.append(acquired)
            if acquired: self.queue._lock.release()
            return acquired
        self.queue._enabled = enabled
        self.queue.step(); self.queue.status()
        self.assertEqual(checks, [True, True, True, True])
        self.queue._enabled = lambda: (_ for _ in ()).throw(RuntimeError('PRIVATE'))
        self.assert_cleared(self.queue.status())
        self.assertFalse(self.queue.step())

    def test_mode_change_after_initial_check_prevents_the_reserved_network_request(self):
        calls = []
        def enabled():
            calls.append(True)
            return len(calls) == 1
        self.queue._enabled = enabled
        self.assertFalse(self.queue.step())
        self.assertEqual(self.client.calls, 0)
        self.assert_cleared(self.queue.status())

    def blocked_step(self):
        self.client.release = threading.Event()
        thread = threading.Thread(target=self.queue.step)
        thread.start()
        self.assertTrue(self.client.entered.wait(1))
        self.addCleanup(self.client.release.set)
        self.addCleanup(lambda: thread.join(timeout=2))
        return thread

    def test_disable_during_request_discards_late_result_and_never_restores_old_group(self):
        thread = self.blocked_step()
        self.enabled = False
        self.client.release.set(); thread.join(timeout=1)
        self.assertFalse(thread.is_alive()); self.assert_cleared(self.queue.status())
        self.enabled = True
        self.assert_cleared(self.queue.status())

    def test_clear_is_generation_barrier_even_if_mode_returns_to_live_before_response(self):
        thread = self.blocked_step()
        self.queue.clear()
        self.enabled = False; self.enabled = True
        self.client.release.set(); thread.join(timeout=1)
        self.assert_cleared(self.queue.status())
        self.client.value = reading(party_size=1)
        self.assertTrue(self.queue.step())
        self.assertEqual(self.queue.status()['party_status'], 'solo')

    def test_status_disable_is_also_a_barrier_for_an_inflight_response(self):
        thread = self.blocked_step()
        self.enabled = False; self.assert_cleared(self.queue.status())
        self.enabled = True
        self.client.release.set(); thread.join(timeout=1)
        self.assert_cleared(self.queue.status())

    def test_blocked_request_does_not_block_status_or_allow_a_concurrent_step(self):
        thread = self.blocked_step()
        self.clock.advance(10)
        start = time.monotonic()
        self.assert_cleared(self.queue.status())
        self.assertFalse(self.queue.step())
        self.assertLess(time.monotonic() - start, .1)
        self.assertEqual(self.client.calls, 1)
        self.client.release.set(); thread.join(timeout=1)

    def test_close_discards_response_and_cannot_restart_worker(self):
        thread = self.blocked_step()
        self.queue.close()
        self.client.release.set(); thread.join(timeout=1)
        self.assert_cleared(self.queue.status())
        self.queue.start(); self.assertIsNone(self.queue._thread)
        self.assertFalse(self.queue.step()); self.assertEqual(self.client.calls, 1)

    def test_worker_start_is_idempotent_and_close_join_is_bounded_for_a_stuck_request(self):
        self.client.release = threading.Event()
        try:
            self.queue.start(); first = self.queue._thread; self.queue.start()
            self.assertIs(first, self.queue._thread)
            self.assertTrue(self.client.entered.wait(1))
            self.assertEqual(self.client.calls, 1)
            start = time.monotonic(); self.queue.close()
            self.assertLess(time.monotonic() - start, 1.4)
            self.assert_cleared(self.queue.status())
        finally:
            self.client.release.set()
            if self.queue._thread: self.queue._thread.join(timeout=1)
        self.assertFalse(self.queue._thread.is_alive())
        self.assertEqual(self.client.calls, 1)

    def test_constructor_rejects_unbounded_intervals_and_uses_own_default_client(self):
        for interval in (None, True, 0, -.1, .01, 31, float('nan'), float('inf'), '2'):
            with self.subTest(interval=interval), self.assertRaises(ValueError):
                QueueStatus(client=self.client, interval=interval)
        with patch('queue_status.LeagueClient', return_value=self.client) as factory:
            queue = QueueStatus(enabled=False)
            try:
                factory.assert_called_once_with()
                self.assertFalse(queue.step())
            finally: queue.close()


if __name__ == '__main__':
    unittest.main()
