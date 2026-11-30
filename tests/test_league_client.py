import copy
import http.client
import json
from pathlib import Path
import ssl
import tempfile
import unittest
from unittest.mock import Mock, patch

from league_client import LeagueClient, LeagueClientError, MAX_RESPONSE


PAGE = {'name': '<b>Teste</b>\n\u202e', 'primaryStyleId': 8000, 'subStyleId': 8200,
        'selectedPerkIds': [8005, 9111, 9104, 8014, 8226, 8237, 5005, 5008, 5001]}
BLOCKS = [{'type': 'Principais', 'items': [{'id': '1001', 'count': 1}, {'id': '1055', 'count': 1}]}]


def style(style_id, perks):
    return {'id': style_id, 'allowedSubStyles': [8200 if style_id == 8000 else 8000], 'slots': [
        {'type': 'kKeyStone', 'perks': perks[:1]},
        *[{'type': 'kMixedRegularSplashable', 'perks': [perk]} for perk in perks[1:4]],
        {'type': 'kStatMod', 'perks': [5005, 5008]},
        {'type': 'kStatMod', 'perks': [5008, 5001]},
        {'type': 'kStatMod', 'perks': [5001]},
    ]}


class SimulatedClient(LeagueClient):
    """Fonte sintética; nenhum request real ou descoberta de credencial."""
    def __init__(self, backup=True):
        self.phase = 'ChampSelect'
        self.gameflow = {'gameData': {'queue': {'id': 420, 'mapId': 11, 'gameMode': 'CLASSIC'}}}
        local = {'summonerId': 123, 'puuid': 'PRIVATE_LOCAL_PUUID_123456789', 'summonerName': 'PRIVATE_SELF',
                 'isBot': False, 'isSpectator': False}
        friend = {'summonerId': 456, 'puuid': 'PRIVATE_OTHER_PUUID_123456789', 'summonerName': 'PRIVATE_FRIEND',
                  'isBot': False, 'isSpectator': False}
        self.lobby = {'gameConfig': {'queueId': 420, 'mapId': 11, 'gameMode': 'CLASSIC', 'isCustom': False},
                      'localMember': copy.deepcopy(local), 'members': [local, friend]}
        self.search = {'queueId': 420, 'searchState': 'Searching', 'timeInQueue': 31.5,
                       'isCurrentlyInQueue': True, 'lobbyId': 'PRIVATE_LOBBY_ID'}
        self.session = {'localPlayerCellId': 2, 'myTeam': [
            {'cellId': 0, 'championId': 1, 'assignedPosition': 'top', 'gameName': 'PRIVATE_OTHER'},
            {'cellId': 2, 'championId': 236, 'assignedPosition': 'bottom',
             'gameName': 'PRIVATE_SELF', 'tagLine': 'PRIVATE_TAG', 'puuid': 'PRIVATE_PUUID'}],
            'theirTeam': [{'gameName': 'PRIVATE_ENEMY'}]}
        self.styles = [style(8000, [8005, 9111, 9104, 8014]), style(8200, [8214, 8226, 8237, 8236])]
        self.perks = [{'id': perk} for perk in {8005, 9111, 9104, 8014, 8214, 8226, 8237, 8236, 5005, 5008, 5001}]
        self.inventory = {'canAddCustomPage': True, 'isCustomPageCreationUnlocked': True}
        self.pages = [{'id': 42, 'current': True, 'name': 'Página pessoal', 'isEditable': True, 'isDeletable': True, 'isTemporary': False, 'unknown': {'keep': 1}}]
        self.collection = {'accountId': 999, 'timestamp': 45, 'unknown': {'preserve': [1, 2]},
                           'itemSets': [{'uid': 'personal', 'title': 'Meu conjunto', 'extra': True}]}
        self.items = [{'id': item, 'inStore': True, 'displayInItemSets': True} for item in (1001, 1055)]
        self.backups = []
        self.writes = []
        self.calls = []
        self.on_backup = None
        callback = self.capture_backup if backup else None
        super().__init__(discovery=lambda: [], backup=callback)

    def capture_backup(self, kind, original):
        self.backups.append((kind, copy.deepcopy(original)))
        if self.on_backup:
            self.on_backup(kind, original)

    def _request(self, method, path, payload=None):
        self.calls.append((method, path))
        if method != 'GET':
            self.writes.append((method, path, copy.deepcopy(payload)))
            return {'id': 300}
        responses = {
            '/lol-gameflow/v1/gameflow-phase': self.phase,
            '/lol-gameflow/v1/session': self.gameflow,
            '/lol-lobby/v2/lobby': self.lobby,
            '/lol-matchmaking/v1/search': self.search,
            '/lol-champ-select/v1/session': self.session,
            '/lol-patch/v1/game-version': '16.21.123',
            '/lol-perks/v1/styles': self.styles,
            '/lol-perks/v1/perks': self.perks,
            '/lol-perks/v1/inventory': self.inventory,
            '/lol-perks/v1/pages': self.pages,
            '/lol-summoner/v1/current-summoner': {'summonerId': 123, 'gameName': 'PRIVATE_SELF'},
            '/lol-game-data/assets/v1/items.json': self.items,
            '/lol-item-sets/v1/item-sets/123/sets': self.collection,
        }
        return copy.deepcopy(responses[path])


class ContextTests(unittest.TestCase):
    def test_only_own_selected_champion_role_and_version_are_exposed(self):
        client = SimulatedClient()
        result = client.context()
        self.assertEqual(set(result), {'available', 'phase', 'champion_id', 'role', 'can_apply', 'message', 'game_version',
                                      'mode', 'map_id', 'queue_id'})
        self.assertEqual((result['champion_id'], result['role'], result['game_version']), (236, 'ADC', '16.21.123'))
        self.assertEqual((result['mode'], result['map_id'], result['queue_id']), ('RIFT', 11, 420))
        self.assertTrue(result['can_apply'])
        self.assertNotIn('PRIVATE', json.dumps(result))
        self.assertEqual(client.writes, [])

    def test_only_champselect_has_application_target(self):
        for phase in ['None', 'Lobby', 'Matchmaking', 'ReadyCheck', 'InProgress', 'GameStart', 'Reconnect', 'EndOfGame']:
            with self.subTest(phase=phase):
                client = SimulatedClient()
                client.phase = phase
                result = client.context()
                self.assertTrue(result['available'])
                self.assertFalse(result['can_apply'])
                self.assertEqual(result['champion_id'], 0)
                self.assertNotIn(('GET', '/lol-champ-select/v1/session'), client.calls)

    def test_missing_duplicate_self_spectator_and_boolean_champion_fail_closed(self):
        variants = [lambda session: session.update(localPlayerCellId=None),
                    lambda session: session['myTeam'].append(copy.deepcopy(session['myTeam'][1])),
                    lambda session: session.update(isSpectating=True)]
        for change in variants:
            client = SimulatedClient()
            change(client.session)
            self.assertFalse(client.context()['available'])
        client = SimulatedClient()
        client.session['myTeam'][1]['championId'] = True
        self.assertFalse(client.context()['can_apply'])

    def test_unknown_role_is_auto_and_pick_intent_is_not_selected_champion(self):
        client = SimulatedClient()
        client.session['myTeam'][1].update(championId=0, championPickIntent=236, assignedPosition='NONE')
        self.assertEqual(client.context()['role'], 'AUTO')
        self.assertFalse(client.context()['can_apply'])

    def test_phase_change_during_read_invalidates_context(self):
        client = SimulatedClient()
        original = client._request
        def request(method, path, payload=None):
            value = original(method, path, payload)
            if path == '/lol-champ-select/v1/session':
                client.phase = 'InProgress'
            return value
        client._request = request
        self.assertFalse(client.context()['available'])

    def test_catalog_is_curated_sanitized_and_no_identity(self):
        client = SimulatedClient()
        client._request = Mock(return_value=[
            {'id': -1, 'name': 'None', 'alias': 'None'},
            {'id': 236, 'name': '<b>Lucian</b>\n\u202e', 'alias': 'Lucian', 'puuid': 'PRIVATE'},
            {'id': True, 'name': 'Invalid', 'alias': 'Invalid'},
            {'id': 1, 'name': 'Invalid', 'alias': '../invalid'},
        ])
        self.assertEqual(client.catalog(), [{'id': 236, 'name': 'Lucian', 'key': 'Lucian'}])

    def test_aram_mode_comes_only_from_the_gameflow_queue_map_and_mode(self):
        for game_mode, queue_id in [('ARAM', 450), ('KIWI', 2400)]:
            with self.subTest(game_mode=game_mode):
                client = SimulatedClient()
                client.gameflow = {'gameData': {'queue': {'id': queue_id, 'mapId': 12, 'gameMode': game_mode,
                                                          'name': 'PRIVATE_QUEUE'}, 'teamOne': ['PRIVATE_PLAYER']}}
                client.session['myTeam'][1]['assignedPosition'] = ''
                result = client.context()
                self.assertEqual((result['mode'], result['role'], result['map_id'], result['queue_id']),
                                 ('ARAM', 'ARAM', 12, queue_id))
                self.assertTrue(result['can_apply'])
                self.assertNotIn('PRIVATE', json.dumps(result))
                self.assertEqual(client.writes, [])

    def test_missing_unknown_or_conflicting_map_mode_never_authorizes_either_mode(self):
        for flow in [None, [], {}, {'gameData': None}, {'gameData': {'queue': []}},
                     {'gameData': {'queue': {'id': 2400, 'name': 'ARAM: Desordem'}}},
                     *[{'gameData': {'queue': queue}} for queue in (
                         {'id': 450, 'mapId': 12}, {'id': 450, 'gameMode': 'ARAM'},
                         {'id': 450, 'mapId': True, 'gameMode': 'ARAM'},
                         {'id': 450, 'mapId': '12', 'gameMode': 'ARAM'},
                         {'id': 450, 'mapId': 11, 'gameMode': 'ARAM'},
                         {'id': 420, 'mapId': 12, 'gameMode': 'CLASSIC'},
                         {'id': 420, 'mapId': 11, 'gameMode': 'CHERRY'},
                         {'id': 450, 'mapId': 12, 'gameMode': 'aram'},
                         {'id': 1700, 'mapId': 30, 'gameMode': 'CHERRY'})]]:
            with self.subTest(flow=flow):
                client = SimulatedClient()
                client.gameflow = flow
                client.session['myTeam'][1]['assignedPosition'] = ''
                result = client.context()
                self.assertIsNone(result['mode'])
                self.assertFalse(result['can_apply'])
                for role, mode in [('ADC', 'RIFT'), ('ARAM', 'ARAM')]:
                    with self.assertRaises(LeagueClientError):
                        client.apply_runes(PAGE, 236, role, 42, mode=mode)
                self.assertEqual(client.backups, [])
                self.assertEqual(client.writes, [])

    def test_gameflow_read_failure_does_not_fall_back_to_rift_or_auto_role(self):
        client = SimulatedClient()
        original = client._request
        def request(method, path, payload=None):
            if path == '/lol-gameflow/v1/session':
                raise LeagueClientError('Modo não disponível.')
            return original(method, path, payload)
        client._request = request
        result = client.context()
        self.assertFalse(result['available'])
        self.assertIsNone(result['mode'])
        self.assertFalse(result['can_apply'])
        with self.assertRaises(LeagueClientError):
            client.apply_runes(PAGE, 236, 'ADC', 42)
        self.assertEqual(client.writes, [])

    def test_practice_rift_and_optional_queue_id_remain_supported(self):
        client = SimulatedClient()
        client.gameflow['gameData']['queue'] = {'mapId': 11, 'gameMode': 'PRACTICETOOL'}
        result = client.context()
        self.assertEqual(result['mode'], 'RIFT')
        self.assertIsNone(result['queue_id'])
        self.assertTrue(result['can_apply'])


class ExplicitApplicationTests(unittest.TestCase):
    def test_aram_runes_replace_only_the_chosen_existing_page_with_backup(self):
        client = SimulatedClient()
        client.gameflow['gameData']['queue'] = {'id': 450, 'mapId': 12, 'gameMode': 'ARAM'}
        client.session['myTeam'][1]['assignedPosition'] = ''
        original = copy.deepcopy(client.pages)
        self.assertTrue(client.apply_runes(PAGE, 236, 'ARAM', 42, mode='ARAM')['ok'])
        self.assertEqual(client.backups, [('runes', original)])
        self.assertEqual(client.pages, original)
        self.assertEqual(len(client.writes), 1)
        method, path, page = client.writes[0]
        self.assertEqual((method, path), ('PUT', '/lol-perks/v1/pages/42'))
        self.assertEqual(page['id'], 42)
        self.assertEqual(page['name'], original[0]['name'])
        self.assertEqual(page['unknown'], original[0]['unknown'])
        self.assertEqual(page['selectedPerkIds'], PAGE['selectedPerkIds'])
        self.assertTrue(page['current'])

        caos = SimulatedClient()
        caos.gameflow['gameData']['queue'] = {'id': 2400, 'mapId': 12, 'gameMode': 'KIWI'}
        with self.assertRaisesRegex(LeagueClientError, 'ARAM Caos não usa runas'):
            caos.apply_runes(PAGE, 236, 'ARAM', 42, mode='ARAM')
        self.assertEqual(caos.backups, [])
        self.assertEqual(caos.writes, [])

    def test_aram_and_rift_preview_targets_cannot_cross_modes(self):
        for actual, requested in [('RIFT', 'ARAM'), ('ARAM', 'RIFT')]:
            with self.subTest(actual=actual, requested=requested):
                client = SimulatedClient()
                if actual == 'ARAM':
                    client.gameflow['gameData']['queue'] = {'id': 450, 'mapId': 12, 'gameMode': 'ARAM'}
                role = 'ARAM' if requested == 'ARAM' else 'ADC'
                with self.assertRaisesRegex(LeagueClientError, 'modo'):
                    client.apply_runes(PAGE, 236, role, 42, mode=requested)
                self.assertEqual(client.backups, [])
                self.assertEqual(client.writes, [])
        client = SimulatedClient()
        client.gameflow['gameData']['queue'] = {'id': 450, 'mapId': 12, 'gameMode': 'ARAM'}
        with self.assertRaises(LeagueClientError):
            client.apply_build(BLOCKS, 236, 'ADC')
        self.assertEqual(client.backups, [])
        self.assertEqual(client.writes, [])

    def test_aram_requires_explicit_mode_and_aram_role_without_lane(self):
        for role, mode in [('MID', 'ARAM'), ('AUTO', 'ARAM'), ('ARAM', 'RIFT'),
                           ('ARAM', None), ('ARAM', True), ('ARAM', []), ('ARAM', 'KIWI')]:
            with self.subTest(role=role, mode=mode):
                client = SimulatedClient()
                client.gameflow['gameData']['queue'] = {'mapId': 12, 'gameMode': 'ARAM'}
                with self.assertRaises(LeagueClientError):
                    client.apply_runes(PAGE, 236, role, 42, mode=mode)
                self.assertEqual(client.calls, [])
                self.assertEqual(client.writes, [])

    def test_aram_phase_champion_and_mode_are_rechecked_after_backup_and_guard(self):
        changes = [lambda client: setattr(client, 'phase', 'InProgress'),
                   lambda client: client.session['myTeam'][1].update(championId=1),
                   lambda client: client.gameflow['gameData']['queue'].update(mapId=11, gameMode='CLASSIC'),
                   lambda client: setattr(client, 'gameflow', {})]
        for stage in ('backup', 'guard'):
            for index, change in enumerate(changes):
                with self.subTest(stage=stage, change=index):
                    client = SimulatedClient()
                    client.gameflow['gameData']['queue'] = {'id': 450, 'mapId': 12, 'gameMode': 'ARAM'}
                    if stage == 'backup':
                        client.on_backup = lambda *_: change(client)
                    else:
                        def guard():
                            change(client)
                            return True
                        client._before_write = guard
                    with self.assertRaises(LeagueClientError):
                        client.apply_runes(PAGE, 236, 'ARAM', 42, mode='ARAM')
                    self.assertEqual(len(client.backups), 1)
                    self.assertEqual(client.writes, [])

    def test_aram_invalid_runes_readonly_page_and_failed_backup_never_write(self):
        changes = [lambda client: setattr(client, '_backup', None),
                   lambda client: setattr(client, '_backup', Mock(return_value=False)),
                   lambda client: client.pages[0].update(isEditable=False),
                   lambda client: client.pages.append(copy.deepcopy(client.pages[0])),
                   lambda client: client.perks.clear()]
        for index, change in enumerate(changes):
            with self.subTest(change=index):
                client = SimulatedClient()
                client.gameflow['gameData']['queue'] = {'id': 450, 'mapId': 12, 'gameMode': 'ARAM'}
                change(client)
                with self.assertRaises(LeagueClientError):
                    client.apply_runes(PAGE, 236, 'ARAM', 42, mode='ARAM')
                self.assertEqual(client.writes, [])

    def test_aram_concurrent_page_change_keeps_backup_without_write(self):
        client = SimulatedClient()
        client.gameflow['gameData']['queue'] = {'id': 450, 'mapId': 12, 'gameMode': 'ARAM'}
        original = copy.deepcopy(client.pages)
        client.on_backup = lambda *_: client.pages[0].update(name='Changed externally')
        with self.assertRaisesRegex(LeagueClientError, 'mudaram'):
            client.apply_runes(PAGE, 236, 'ARAM', 42, mode='ARAM')
        self.assertEqual(client.backups, [('runes', original)])
        self.assertEqual(client.writes, [])

    def test_guard_is_rechecked_if_preview_expires_during_the_last_client_read(self):
        client = SimulatedClient()
        client.gameflow['gameData']['queue'] = {'id': 450, 'mapId': 12, 'gameMode': 'ARAM'}
        original = client._request
        permitted, context_reads = True, 0
        def request(method, path, payload=None):
            nonlocal permitted, context_reads
            value = original(method, path, payload)
            if path == '/lol-gameflow/v1/session':
                context_reads += 1
            if path == '/lol-gameflow/v1/gameflow-phase' and context_reads == 6:
                permitted = False
            return value
        client._request = request
        client._before_write = Mock(side_effect=lambda: permitted)
        with self.assertRaisesRegex(LeagueClientError, 'prévia'):
            client.apply_runes(PAGE, 236, 'ARAM', 42, mode='ARAM')
        self.assertEqual(context_reads, 6)
        self.assertEqual(client._before_write.call_count, 2)
        self.assertEqual(len(client.backups), 1)
        self.assertEqual(client.writes, [])

    def test_runes_replace_selected_existing_page_preserving_name_and_metadata(self):
        client = SimulatedClient()
        original = copy.deepcopy(client.pages)
        self.assertTrue(client.apply_runes(PAGE, 236, 'ADC', 42)['ok'])
        self.assertEqual(client.backups, [('runes', original)])
        self.assertEqual(client.pages, original)
        self.assertEqual(len(client.writes), 1)
        method, path, page = client.writes[0]
        self.assertEqual((method, path), ('PUT', '/lol-perks/v1/pages/42'))
        self.assertTrue(page['current'])
        self.assertEqual(page['name'], original[0]['name'])
        self.assertEqual(page['unknown'], original[0]['unknown'])
        self.assertEqual(page['selectedPerkIds'], PAGE['selectedPerkIds'])
        self.assertEqual(page['id'], 42)
        self.assertNotIn('PRIVATE', json.dumps(client.writes))

    def test_readonly_preset_missing_duplicate_or_invalid_target_never_writes(self):
        variants = [lambda client: client.pages[0].update(isEditable=False),
                    lambda client: client.pages[0].update(isDeletable=False),
                    lambda client: client.pages[0].update(isTemporary=True),
                    lambda client: client.pages[0].pop('isTemporary'),
                    lambda client: client.pages.clear(),
                    lambda client: client.pages.append(copy.deepcopy(client.pages[0]))]
        for change in variants:
            client = SimulatedClient()
            change(client)
            with self.assertRaises(LeagueClientError):
                client.apply_runes(PAGE, 236, 'ADC', 42)
            self.assertEqual(client.writes, [])
            self.assertEqual(client.backups, [])
        for target in (None, True, 0, -1, '42', 2**31):
            client = SimulatedClient()
            with self.assertRaises(LeagueClientError):
                client.apply_runes(PAGE, 236, 'ADC', target)
            self.assertEqual(client.calls, [])

    def test_full_inventory_does_not_block_existing_page_replacement(self):
        client = SimulatedClient()
        client.inventory = {'canAddCustomPage': False, 'isCustomPageCreationUnlocked': False}
        self.assertTrue(client.apply_runes(PAGE, 236, 'ADC', 42)['ok'])
        self.assertNotIn(('GET', '/lol-perks/v1/inventory'), client.calls)

    def test_concurrent_page_change_blocks_put_and_keeps_backup(self):
        client = SimulatedClient()
        original = copy.deepcopy(client.pages)
        client.on_backup = lambda *_: client.pages[0].update(name='Changed externally')
        with self.assertRaisesRegex(LeagueClientError, 'mudaram'):
            client.apply_runes(PAGE, 236, 'ADC', 42)
        self.assertEqual(client.writes, [])
        self.assertEqual(client.backups, [('runes', original)])

    def test_rune_id_slot_secondary_and_fragment_validation(self):
        variants = [dict(PAGE, primaryStyleId=8200, subStyleId=8200),
                    dict(PAGE, selectedPerkIds=PAGE['selectedPerkIds'][:8])]
        for index, replacement in [(0, True), (0, 999999), (0, 9111), (5, 8226), (6, 5001)]:
            selections = list(PAGE['selectedPerkIds'])
            selections[index] = replacement
            variants.append(dict(PAGE, selectedPerkIds=selections))
        for page in variants:
            with self.subTest(page=page):
                client = SimulatedClient()
                with self.assertRaises(LeagueClientError):
                    client.apply_runes(page, 236, 'ADC', 42)
                self.assertEqual(client.writes, [])

    def test_two_secondary_perks_in_same_slot_are_rejected(self):
        client = SimulatedClient()
        client.styles[1]['slots'][1]['perks'].append(8237)
        client.styles[1]['slots'][2]['perks'] = []
        with self.assertRaises(LeagueClientError):
            client.apply_runes(PAGE, 236, 'ADC', 42)
        self.assertEqual(client.writes, [])

    def test_missing_or_failed_backup_blocks_both_actions(self):
        for action, payload in [('apply_runes', PAGE), ('apply_build', BLOCKS)]:
            for callback in [None, Mock(return_value=False), Mock(side_effect=OSError('PRIVATE_TOKEN'))]:
                client = SimulatedClient()
                client._backup = callback
                with self.assertRaises(LeagueClientError) as caught:
                    getattr(client, action)(payload, 236, 'ADC', *([42] if action == 'apply_runes' else []))
                self.assertNotIn('PRIVATE', str(caught.exception))
                self.assertEqual(client.writes, [])

    def test_before_write_rechecks_coach_state_after_backup_and_fresh_target(self):
        for action, payload in [('apply_runes', PAGE), ('apply_build', BLOCKS)]:
            client = SimulatedClient()
            def guard():
                self.assertEqual(len(client.backups), 1)
                self.assertEqual(client.calls[-1], ('GET', '/lol-gameflow/v1/gameflow-phase'))
                self.assertEqual(client.writes, [])
                return True
            client._before_write = Mock(side_effect=guard)
            self.assertTrue(getattr(client, action)(payload, 236, 'ADC', *([42] if action == 'apply_runes' else []))['ok'])
            self.assertEqual(client._before_write.call_count, 2 if action == 'apply_runes' else 1)

    def test_before_write_false_or_exception_prevents_both_writes(self):
        for action, payload in [('apply_runes', PAGE), ('apply_build', BLOCKS)]:
            for guard in [Mock(return_value=False), Mock(side_effect=RuntimeError('PRIVATE_TOKEN'))]:
                client = SimulatedClient()
                client._before_write = guard
                with self.assertRaises(LeagueClientError) as caught:
                    getattr(client, action)(payload, 236, 'ADC', *([42] if action == 'apply_runes' else []))
                self.assertNotIn('PRIVATE', str(caught.exception))
                self.assertEqual(len(client.backups), 1)
                self.assertEqual(client.writes, [])

    def test_changed_target_or_phase_after_backup_blocks_both_actions(self):
        changes = [lambda client: setattr(client, 'phase', 'InProgress'),
                   lambda client: client.session['myTeam'][1].update(championId=1),
                   lambda client: client.session['myTeam'][1].update(assignedPosition='middle')]
        for action, payload in [('apply_runes', PAGE), ('apply_build', BLOCKS)]:
            for change in changes:
                client = SimulatedClient()
                client.on_backup = lambda kind, data: change(client)
                with self.assertRaises(LeagueClientError):
                    getattr(client, action)(payload, 236, 'ADC', *([42] if action == 'apply_runes' else []))
                self.assertEqual(client.writes, [])

    def test_unknown_client_role_allows_explicit_role_but_auto_does_not_apply(self):
        client = SimulatedClient()
        client.session['myTeam'][1]['assignedPosition'] = ''
        self.assertTrue(client.apply_runes(PAGE, 236, 'MID', 42)['ok'])
        client = SimulatedClient()
        for role in ('AUTO', 'INVALID', [], True):
            with self.assertRaises(LeagueClientError):
                client.apply_runes(PAGE, 236, role, 42)
        self.assertEqual(client.writes, [])

    def test_build_merge_preserves_every_personal_and_unknown_field(self):
        client = SimulatedClient()
        original = copy.deepcopy(client.collection)
        self.assertTrue(client.apply_build(BLOCKS, 236, 'ADC')['ok'])
        self.assertEqual(client.backups, [('itemsets', original)])
        self.assertEqual(client.collection, original)
        method, path, updated = client.writes[0]
        self.assertEqual((method, path), ('PUT', '/lol-item-sets/v1/item-sets/123/sets'))
        self.assertEqual(updated['unknown'], original['unknown'])
        self.assertEqual(updated['accountId'], original['accountId'])
        self.assertEqual(updated['timestamp'], original['timestamp'])
        self.assertEqual(updated['itemSets'][:-1], original['itemSets'])
        new = updated['itemSets'][-1]
        self.assertNotEqual(new['uid'], 'personal')
        self.assertEqual(new['associatedChampions'], [236])
        self.assertEqual(new['associatedMaps'], [11])
        self.assertEqual(new['blocks'][0]['items'], BLOCKS[0]['items'])

    def test_backup_callback_cannot_mutate_sent_collection(self):
        client = SimulatedClient()
        client.on_backup = lambda kind, original: original.clear()
        self.assertTrue(client.apply_build(BLOCKS, 236, 'ADC')['ok'])
        self.assertEqual(client.writes[0][2]['itemSets'][0]['uid'], 'personal')

    def test_concurrent_itemset_change_is_detected_without_put(self):
        client = SimulatedClient()
        client.on_backup = lambda kind, original: client.collection['itemSets'].append({'uid': 'added elsewhere'})
        with self.assertRaises(LeagueClientError):
            client.apply_build(BLOCKS, 236, 'ADC')
        self.assertEqual(client.writes, [])

    def test_build_rejects_unknown_items_and_invalid_bounds(self):
        variants = [[], BLOCKS * 6,
                    [{'type': 'x', 'items': BLOCKS[0]['items'] * 11}],
                    [{'type': 'x', 'items': [{'id': '999999', 'count': 1}]}],
                    [{'type': 'x', 'items': [{'id': '1001', 'count': True}]}],
                    [{'type': 'x', 'items': [{'id': '1001', 'count': 11}]}],
                    [{'type': 'x', 'items': [{'id': '../1001', 'count': 1}]}]]
        for blocks in variants:
            client = SimulatedClient()
            with self.assertRaises(LeagueClientError):
                client.apply_build(blocks, 236, 'ADC')
            self.assertEqual(client.writes, [])

    def test_unavailable_item_or_malformed_collection_blocks_write(self):
        client = SimulatedClient()
        client.items[0]['inStore'] = False
        with self.assertRaises(LeagueClientError):
            client.apply_build(BLOCKS, 236, 'ADC')
        self.assertEqual(client.writes, [])
        client = SimulatedClient()
        client.collection.pop('itemSets')
        with self.assertRaises(LeagueClientError):
            client.apply_build(BLOCKS, 236, 'ADC')
        self.assertEqual(client.writes, [])


class QueueStateTests(unittest.TestCase):
    def client(self, identifier=440, phase='Matchmaking'):
        client = SimulatedClient()
        client.phase = phase
        client.lobby['gameConfig']['queueId'] = identifier
        client.gameflow['gameData']['queue']['id'] = identifier
        client.search['queueId'] = identifier
        return client

    def assert_cleared(self, result):
        self.assertIsNone(result['queue_id'])
        self.assertFalse(result['ranked_confirmed'])
        self.assertEqual(result['party_status'], 'unknown')
        self.assertIsNone(result['party_size'])
        self.assertIsNone(result['elapsed_seconds'])

    def test_ranked_flex_duo_is_based_on_the_actual_lobby_and_no_private_fields_escape(self):
        client = self.client()
        result = client.queue_state()
        self.assertTrue(result['available'])
        self.assertEqual((result['phase'], result['queue_id'], result['queue_type'], result['queue_label']),
                         ('Matchmaking', 440, 'ranked_flex', 'Ranqueada Flex'))
        self.assertTrue(result['ranked_confirmed'])
        self.assertEqual((result['party_size'], result['party_status']), (2, 'duo'))
        self.assertEqual((result['search_state'], result['elapsed_seconds']), ('searching', 31.5))
        self.assertEqual(set(result), {'available', 'phase', 'queue_id', 'queue_type', 'queue_label',
                                      'ranked_confirmed', 'search_state', 'elapsed_seconds',
                                      'party_size', 'party_status', 'message'})
        self.assertNotIn('PRIVATE', json.dumps(result))
        self.assertEqual(client.writes, [])
        self.assertEqual(client.backups, [])

    def test_solo_duo_and_group_count_only_unique_humans_including_the_local_member(self):
        for count, status in [(1, 'solo'), (2, 'duo'), (3, 'group'), (5, 'group')]:
            with self.subTest(count=count):
                client = self.client(420)
                local = client.lobby['members'][0]
                client.lobby['members'] = [copy.deepcopy(local)]
                for index in range(1, count):
                    client.lobby['members'].append(dict(local, summonerId=123 + index,
                                                        puuid='PRIVATE_MEMBER_PUUID_' + str(index).zfill(10)))
                result = client.queue_state()
                self.assertEqual((result['party_size'], result['party_status']), (count, status))
                self.assertEqual(result['queue_type'], 'ranked_solo_duo')
                self.assertEqual(result['queue_label'], 'Ranqueada Solo/Duo')

    def test_malformed_custom_duplicate_bot_spectator_or_unconfirmed_lobby_has_unknown_party(self):
        changes = [lambda client: setattr(client, 'lobby', None),
                   lambda client: client.lobby.update(localMember=None),
                   lambda client: client.lobby.update(members={}),
                   lambda client: client.lobby.update(members=[]),
                   lambda client: client.lobby['gameConfig'].update(isCustom=True),
                   lambda client: client.lobby['localMember'].update(summonerId=True),
                   lambda client: client.lobby['localMember'].update(summonerId=999),
                   lambda client: client.lobby['localMember'].update(puuid='PRIVATE_WRONG_PUUID_123456789'),
                   lambda client: client.lobby['members'][0].update(isBot=True),
                   lambda client: client.lobby['members'][1].update(isSpectator=True),
                   lambda client: client.lobby['members'][1].pop('isBot'),
                   lambda client: client.lobby['members'][1].update(summonerId=123),
                   lambda client: client.lobby['members'][1].update(puuid=client.lobby['members'][0]['puuid']),
                   lambda client: client.lobby['members'].append(copy.deepcopy(client.lobby['members'][0]))]
        for index, change in enumerate(changes):
            with self.subTest(change=index):
                client = self.client()
                change(client)
                result = client.queue_state()
                self.assertIsNone(result['party_size'])
                self.assertEqual(result['party_status'], 'unknown')
                self.assertNotIn('PRIVATE', json.dumps(result))

    def test_champselect_team_of_five_is_not_used_to_infer_the_party_or_elapsed_time(self):
        client = self.client(phase='ChampSelect')
        client.session['myTeam'] = [{'cellId': index} for index in range(5)]
        client.gameflow['gameData']['teamOne'] = [{'summonerName': 'PRIVATE'}] * 5
        client.search.update(searchState='Found', timeInQueue=102, isCurrentlyInQueue=True)
        result = client.queue_state()
        self.assertEqual((result['party_size'], result['party_status']), (2, 'duo'))
        self.assertEqual(result['search_state'], 'found')
        self.assertIsNone(result['elapsed_seconds'])
        self.assertIn(('GET', '/lol-champ-select/v1/session'), client.calls)
        self.assertNotIn('PRIVATE', json.dumps(result))

    def test_readycheck_and_lobby_do_not_reuse_the_matchmaking_timer(self):
        for phase, state in [('ReadyCheck', 'found'), ('Lobby', 'idle')]:
            client = self.client(phase=phase)
            result = client.queue_state()
            self.assertEqual(result['search_state'], state)
            self.assertIsNone(result['elapsed_seconds'])

    def test_invalid_or_inactive_search_never_has_elapsed_time(self):
        for values in [{'isCurrentlyInQueue': False}, {'isCurrentlyInQueue': 1},
                       {'searchState': 'Found'}, {'searchState': 'Canceled'}, {'searchState': 'Error'},
                       {'searchState': 'PRIVATE_STATE'}, {'searchState': []}, {'queueId': None}]:
            with self.subTest(values=values):
                client = self.client()
                client.search.update(values)
                result = client.queue_state()
                self.assertIsNone(result['elapsed_seconds'])
                self.assertNotIn('PRIVATE', json.dumps(result))
        for elapsed in [None, True, '31', -1, float('nan'), float('inf'), 86401, 10**1000]:
            client = self.client()
            client.search['timeInQueue'] = elapsed
            self.assertIsNone(client.queue_state()['elapsed_seconds'])

    def test_contradictory_queue_ids_or_ranked_metadata_clear_the_whole_context(self):
        changes = [lambda client: client.lobby['gameConfig'].update(queueId=420),
                   lambda client: client.gameflow['gameData']['queue'].update(id=2400),
                   lambda client: client.search.update(queueId=420),
                   lambda client: client.lobby['gameConfig'].update(mapId=12),
                   lambda client: client.gameflow['gameData']['queue'].update(gameMode='ARAM'),
                   lambda client: client.gameflow['gameData']['queue'].update(isRanked=False)]
        for index, change in enumerate(changes):
            with self.subTest(change=index):
                client = self.client()
                change(client)
                result = client.queue_state()
                self.assert_cleared(result)
                self.assertEqual(result['search_state'], 'unknown')

    def test_phase_transition_returns_clean_unavailable_state(self):
        client = self.client()
        original = client._request
        def request(method, path, payload=None):
            result = original(method, path, payload)
            if path == '/lol-lobby/v2/lobby':
                client.phase = 'ChampSelect'
            return result
        client._request = request
        result = client.queue_state()
        self.assertFalse(result['available'])
        self.assertEqual(result['phase'], '')
        self.assert_cleared(result)

    def test_leave_queue_and_game_start_clear_previous_party_and_timer(self):
        client = self.client()
        self.assertEqual(client.queue_state()['party_size'], 2)
        client.phase = 'None'
        client.calls.clear()
        result = client.queue_state()
        self.assertTrue(result['available'])
        self.assertEqual(result['phase'], 'None')
        self.assert_cleared(result)
        self.assertEqual(client.calls, [('GET', '/lol-gameflow/v1/gameflow-phase')] * 2)
        for phase in ('GameStart', 'InProgress', 'Reconnect'):
            client.phase = phase
            client.calls.clear()
            result = client.queue_state()
            self.assertEqual((result['queue_id'], result['queue_label']), (440, 'Ranqueada Flex'))
            self.assertIsNone(result['party_size'])
            self.assertIsNone(result['elapsed_seconds'])
            self.assertNotIn(('GET', '/lol-lobby/v2/lobby'), client.calls)
            self.assertNotIn(('GET', '/lol-matchmaking/v1/search'), client.calls)

    def test_unknown_queue_id_never_inherits_ranked_or_a_source_supplied_label(self):
        client = self.client(1700)
        client.gameflow['gameData']['queue'].update(type='RANKED_FLEX_SR', isRanked=True, name='PRIVATE_QUEUE')
        result = client.queue_state()
        self.assertEqual((result['queue_id'], result['queue_type'], result['queue_label']), (1700, 'other', 'Outra fila'))
        self.assertFalse(result['ranked_confirmed'])
        self.assertNotIn('PRIVATE', json.dumps(result))

    def test_failed_optional_source_cannot_reuse_its_previous_data(self):
        for failed_path, missing_field in [('/lol-lobby/v2/lobby', 'party_size'),
                                            ('/lol-matchmaking/v1/search', 'elapsed_seconds')]:
            client = self.client()
            self.assertEqual(client.queue_state()['party_size'], 2)
            original = client._request
            def request(method, path, payload=None):
                if path == failed_path:
                    raise LeagueClientError('PRIVATE_ERROR')
                return original(method, path, payload)
            client._request = request
            result = client.queue_state()
            self.assertIsNone(result[missing_field])
            self.assertNotIn('PRIVATE', json.dumps(result))

    def test_missing_or_malformed_all_sources_and_invalid_phase_fail_cleanly(self):
        for value in (None, [], {}, True, 'PRIVATE'):
            client = self.client()
            client.lobby = client.search = client.gameflow = value
            result = client.queue_state()
            self.assert_cleared(result)
            self.assertNotIn('PRIVATE', json.dumps(result))
        for phase in (None, [], 'PRIVATE_PHASE', True):
            client = self.client()
            client.phase = phase
            result = client.queue_state()
            self.assertFalse(result['available'])
            self.assert_cleared(result)
        client = self.client()
        client._request = Mock(side_effect=LeagueClientError('PRIVATE_ERROR'))
        result = client.queue_state()
        self.assertFalse(result['available'])
        self.assert_cleared(result)
        self.assertNotIn('PRIVATE', json.dumps(result))


class TransportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.lockfile = Path(self.temp.name) / 'lockfile'
        self.lockfile.write_text('LeagueClient:123:45678:PRIVATE_PASSWORD:https', encoding='utf-8')
        self.client = LeagueClient(discovery=lambda: self.lockfile)

    def response(self, status=200, value='ChampSelect', raw=None):
        response = Mock(status=status)
        response.read.return_value = json.dumps(value).encode() if raw is None else raw
        connection = Mock()
        connection.getresponse.return_value = response
        return connection

    def test_fixed_loopback_verified_tls_no_proxy_and_secret_only_in_header(self):
        connection = self.response()
        with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
            self.assertEqual(self.client._request('GET', '/lol-gameflow/v1/gameflow-phase'), 'ChampSelect')
        self.assertEqual(factory.call_args.args, ('127.0.0.1', 45678))
        context = factory.call_args.kwargs['context']
        self.assertTrue(context.check_hostname)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(context.minimum_version, ssl.TLSVersion.TLSv1_2)
        headers = connection.request.call_args.kwargs['headers']
        self.assertTrue(headers['Authorization'].startswith('Basic '))
        self.assertNotIn('PRIVATE', repr(self.client))
        connection.close.assert_called_once()

    def test_lockfile_rejects_invalid_shape_protocol_port_or_header_input(self):
        for content in ['x', 'LeagueClient:123:0:secret:https', 'LeagueClient:123:65536:secret:https',
                        'LeagueClient:123:444:secret:http', 'Other:123:444:secret:https',
                        'LeagueClient:123:444:secret\r\nInjected:https', 'x' * 4097]:
            with self.subTest(content=content[:30]):
                self.lockfile.write_text(content, encoding='utf-8')
                with patch('league_client.http.client.HTTPSConnection') as factory:
                    with self.assertRaises(LeagueClientError):
                        self.client._request('GET', '/lol-gameflow/v1/gameflow-phase')
                factory.assert_not_called()

    def test_queue_resources_are_only_fixed_readonly_gets_with_existing_tls_transport(self):
        for path in ('/lol-lobby/v2/lobby', '/lol-matchmaking/v1/search', '/lol-gameflow/v1/session'):
            connection = self.response(value={'safe': True})
            with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
                self.assertEqual(self.client._request('GET', path), {'safe': True})
            self.assertEqual(factory.call_args.args[0], '127.0.0.1')
            self.assertEqual(factory.call_args.kwargs['context'].verify_mode, ssl.CERT_REQUIRED)
            self.assertEqual(connection.request.call_args.args[:2], ('GET', path))
            for method, forbidden in [('POST', path), ('PUT', path), ('DELETE', path),
                                      ('GET', path + '?queueId=440'), ('GET', path + '/PRIVATE')]:
                with self.assertRaises(LeagueClientError):
                    self.client._request(method, forbidden)

    def test_method_and_path_allowlist_rejects_arbitrary_host_delete_create_or_invalid_page(self):
        for method, path in [('GET', 'https://example.com/'), ('GET', '//example.com/path'),
                             ('DELETE', '/lol-perks/v1/pages/42'), ('POST', '/lol-perks/v1/pages'),
                             ('PUT', '/lol-perks/v1/pages/0'), ('PUT', '/lol-perks/v1/pages/42?x'),
                             ('POST', '/lol-gameflow/v1/session/dodge'),
                             ('GET', '/lol-item-sets/v1/item-sets/123/sets?redirect=x')]:
            with self.assertRaises(LeagueClientError):
                self.client._request(method, path)

    def test_native_recommendations_are_read_only_fixed_map_and_known_positions(self):
        connection = self.response(value=[])
        with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
            self.assertEqual(self.client._request('GET', '/lol-perks/v1/recommended-champion-positions'), [])
            path = '/lol-perks/v1/recommended-pages/champion/238/position/MIDDLE/map/11'
            self.assertEqual(self.client._request('GET', path), [])
            self.assertEqual(factory.call_count, 2)
            self.assertEqual(factory.call_args.args, ('127.0.0.1', 45678))
        for path in (path + '?x=1', path.replace('MIDDLE', 'MID'), path.replace('/11', '/12'),
                     path.replace('/238/', '/0/'), path.replace('/238/', '/../')):
            with self.subTest(path=path), patch('league_client.http.client.HTTPSConnection') as factory:
                with self.assertRaises(LeagueClientError): self.client._request('GET', path)
                factory.assert_not_called()
        with self.assertRaises(LeagueClientError):
            self.client._request('POST', '/lol-perks/v1/recommended-pages/position/champion/238/position/MIDDLE')

    def test_http_errors_and_redirects_do_not_expose_response_or_retry(self):
        for status in (302, 401, 403, 404, 500):
            connection = self.response(status=status, raw=b'PRIVATE_PASSWORD PRIVATE_ACCOUNT')
            with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
                with self.assertRaises(LeagueClientError) as caught:
                    self.client._request('GET', '/lol-gameflow/v1/gameflow-phase')
            self.assertNotIn('PRIVATE', str(caught.exception))
            factory.assert_called_once()
            connection.request.assert_called_once()

    def test_tls_verification_failure_is_public_safe_and_never_retried(self):
        connection = self.response()
        connection.request.side_effect = ssl.SSLCertVerificationError('PRIVATE_PASSWORD')
        with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
            with self.assertRaisesRegex(LeagueClientError, 'certificado') as caught:
                self.client._request('GET', '/lol-gameflow/v1/gameflow-phase')
        self.assertNotIn('PRIVATE', str(caught.exception))
        factory.assert_called_once()

    def test_malformed_oversized_and_disconnected_response_are_safe(self):
        for raw in (b'{PRIVATE_PASSWORD', b'x' * (MAX_RESPONSE + 1)):
            connection = self.response(raw=raw)
            with patch('league_client.http.client.HTTPSConnection', return_value=connection):
                with self.assertRaises(LeagueClientError) as caught:
                    self.client._request('GET', '/lol-gameflow/v1/gameflow-phase')
            self.assertNotIn('PRIVATE', str(caught.exception))
            connection.close.assert_called_once()

    def test_write_timeout_reports_uncertain_outcome_without_retry(self):
        connection = self.response()
        connection.getresponse.side_effect = TimeoutError('PRIVATE_PASSWORD')
        with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
            with self.assertRaisesRegex(LeagueClientError, 'Confira o cliente') as caught:
                self.client._request('PUT', '/lol-perks/v1/pages/42', {'name': 'Setup Coach'})
        self.assertNotIn('PRIVATE', str(caught.exception))
        factory.assert_called_once()
        connection.request.assert_called_once()

    def test_binary_icon_uses_only_catalog_png_path_with_verified_tls_and_bounded_read(self):
        from test_game_assets import png
        path = '/lol-game-data/assets/v1/perk-images/Styles/Test/8005.png'
        self.client._register_asset_paths([{'id': 8005, 'iconPath': path}])
        connection = self.response(raw=png())
        with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
            self.assertEqual(self.client._asset_request(path), png())
        self.assertEqual(factory.call_args.args, ('127.0.0.1', 45678))
        self.assertEqual(factory.call_args.kwargs['context'].verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(connection.request.call_args.args, ('GET', path))
        self.assertEqual(connection.request.call_args.kwargs['headers']['Accept'], 'application/octet-stream')
        connection.close.assert_called_once()

    def test_binary_icon_rejects_unknown_path_external_svg_traversal_redirect_and_bad_png(self):
        from test_game_assets import png
        path = '/lol-game-data/assets/v1/perk-images/Styles/Test/8005.png'
        self.client._register_asset_paths([{'id': 8005, 'iconPath': path}])
        variants = ['https://example.com/test.png', path + '?x', path.replace('8005', '../8005'),
                    path.replace('.png', '.svg'), path.replace('8005', '9999')]
        for candidate in variants:
            with patch('league_client.http.client.HTTPSConnection') as factory:
                with self.assertRaises(LeagueClientError):
                    self.client._asset_request(candidate)
                factory.assert_not_called()
        for status, raw in [(302, png()), (404, b'PRIVATE_ACCOUNT'), (200, b'<svg>test</svg>'),
                            (200, png() + b'after IEND'), (200, png()[:-12])]:
            connection = self.response(status=status, raw=raw)
            with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
                with self.assertRaises(LeagueClientError) as caught:
                    self.client._asset_request(path)
            self.assertNotIn('PRIVATE', str(caught.exception))
            factory.assert_called_once()
            connection.close.assert_called_once()

    def test_item_catalog_get_registers_only_current_item_paths_and_preserves_perks(self):
        from test_item_assets import PATH, png
        perk = '/lol-game-data/assets/v1/perk-images/Styles/Test/8005.png'
        self.client._register_asset_paths([{'id': 8005, 'iconPath': perk}])
        values = [{'id': 1001, 'iconPath': PATH}, {'id': 9999, 'iconPath': 'https://example.com/image.png'}]
        connection = self.response(value=values)
        with patch('league_client.http.client.HTTPSConnection', return_value=connection):
            self.client._request('GET', '/lol-game-data/assets/v1/items.json')
        self.assertEqual(self.client._item_asset_paths, {PATH})
        self.assertEqual(self.client._asset_paths, {perk})
        connection = self.response(raw=png())
        with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
            self.assertEqual(self.client._asset_request(PATH), png())
        self.assertEqual(factory.call_args.args, ('127.0.0.1', 45678))
        self.assertEqual(factory.call_args.kwargs['context'].verify_mode, ssl.CERT_REQUIRED)
        self.assertEqual(connection.request.call_args.args, ('GET', PATH))
        self.assertEqual(connection.request.call_args.kwargs['headers']['Accept'], 'application/octet-stream')
        self.client._register_item_asset_paths([{'id': 1036, 'iconPath': PATH.replace('1001', '1036')}])
        with patch('league_client.http.client.HTTPSConnection') as factory:
            with self.assertRaises(LeagueClientError):
                self.client._asset_request(PATH)
            factory.assert_not_called()

    def test_item_path_requires_catalog_registration_and_never_grants_other_apis_or_methods(self):
        from test_item_assets import PATH
        with patch('league_client.http.client.HTTPSConnection') as factory:
            with self.assertRaises(LeagueClientError):
                self.client._asset_request(PATH)
            factory.assert_not_called()
        self.client._register_item_asset_paths([{'id': 1001, 'iconPath': PATH}])
        for path in (PATH + '?x', PATH + '#x', PATH.replace('/Items/', '/Characters/'),
                     PATH.replace('/Items/', '/Items/../'), PATH.replace('1001', '9999'),
                     PATH.replace('.png', '.svg'), PATH.replace('1001', '%31'),
                     'https://127.0.0.1' + PATH):
            with self.subTest(path=path), patch('league_client.http.client.HTTPSConnection') as factory:
                with self.assertRaises(LeagueClientError):
                    self.client._asset_request(path)
                factory.assert_not_called()
        with patch('league_client.http.client.HTTPSConnection') as factory:
            for method in ('GET', 'POST', 'PUT', 'DELETE'):
                with self.assertRaises(LeagueClientError):
                    self.client._request(method, PATH)
            for method in ('POST', 'PUT', 'DELETE'):
                with self.assertRaises(LeagueClientError):
                    self.client._request(method, '/lol-game-data/assets/v1/items.json', {})
            factory.assert_not_called()

    def test_item_png_dimensions_redirect_and_tls_failure_are_bounded_safe(self):
        from test_item_assets import PATH, png
        self.client._register_item_asset_paths([{'id': 1001, 'iconPath': PATH}])
        for status, raw in ((200, png(257)), (302, png()), (200, b'PRIVATE_RESPONSE')):
            connection = self.response(status=status, raw=raw)
            with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
                with self.assertRaises(LeagueClientError) as caught:
                    self.client._asset_request(PATH)
            self.assertNotIn('PRIVATE', str(caught.exception))
            factory.assert_called_once()
            connection.close.assert_called_once()
        connection = self.response()
        connection.request.side_effect = ssl.SSLCertVerificationError('PRIVATE_TOKEN')
        with patch('league_client.http.client.HTTPSConnection', return_value=connection) as factory:
            with self.assertRaisesRegex(LeagueClientError, 'certificado'):
                self.client._asset_request(PATH)
        factory.assert_called_once()


class PlayerReadTests(unittest.TestCase):
    def setUp(self):
        self.client = LeagueClient(discovery=lambda: [])

    def test_public_name_lookup_encodes_query_without_changing_identity(self):
        with patch.object(self.client, '_request', return_value={'privacy': 'PUBLIC'}) as request:
            self.assertEqual(self.client.lookup_summoner('Jogador á&b#BR1'), {'privacy': 'PUBLIC'})
            request.assert_called_once_with('GET', '/lol-summoner/v1/summoners?name=Jogador%20%C3%A1%26b%23BR1')
        for value in (None, True, 'Sem tag', 'nome##tag', 'nome#', '#tag', ' nome#tag', '<b>nome</b>#tag'):
            with self.subTest(value=value), patch.object(self.client, '_request') as request:
                with self.assertRaises(LeagueClientError):
                    self.client.lookup_summoner(value)
                request.assert_not_called()

    def test_profile_reads_use_only_fixed_resources_and_bounded_history(self):
        identifier = 'P' * 40
        with patch.object(self.client, '_request', return_value={}) as request:
            self.client.player_phase()
            self.client.ranked_stats(identifier)
            self.client.recent_matches(identifier)
            self.assertEqual(request.call_args_list, [
                unittest.mock.call('GET', '/lol-gameflow/v1/gameflow-phase'),
                unittest.mock.call('GET', '/lol-ranked/v1/ranked-stats/' + identifier),
                unittest.mock.call('GET', '/lol-match-history/v1/products/lol/' + identifier + '/matches?begIndex=0&endIndex=19')])
        for value in (None, True, '../private', 'A' * 129, 'P' * 40 + '?other=1'):
            for method in (self.client.ranked_stats, self.client.recent_matches):
                with self.subTest(value=value), patch.object(self.client, '_request') as request:
                    with self.assertRaises(LeagueClientError):
                        method(value)
                    request.assert_not_called()

    def test_profile_allowlist_rejects_writes_redirects_and_unbounded_queries(self):
        identifier = 'P' * 40
        paths = ['/lol-ranked/v1/ranked-stats/' + identifier,
                 '/lol-summoner/v1/summoners?name=Nome%23BR1',
                 '/lol-match-history/v1/products/lol/' + identifier + '/matches?begIndex=0&endIndex=19']
        for path in paths:
            with patch.object(self.client, '_credentials', side_effect=RuntimeError('allowed')):
                with self.assertRaisesRegex(RuntimeError, 'allowed'):
                    self.client._request('GET', path)
            with patch.object(self.client, '_credentials') as credentials:
                for method in ('POST', 'PUT', 'DELETE'):
                    with self.assertRaises(LeagueClientError):
                        self.client._request(method, path, {})
                credentials.assert_not_called()
        for path in ('https://example.com/player', '/lol-summoner/v1/summoners?name=A&extra=B',
                     '/lol-ranked/v1/ranked-stats/' + identifier + '/x',
                     paths[2].replace('endIndex=19', 'endIndex=999'), paths[2] + '&other=1'):
            with self.subTest(path=path), patch.object(self.client, '_credentials') as credentials:
                with self.assertRaises(LeagueClientError):
                    self.client._request('GET', path)
                credentials.assert_not_called()


if __name__ == '__main__':
    unittest.main()
