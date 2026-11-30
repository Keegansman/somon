import copy
import json
import threading
import time
import unittest

from player_profiles import (BACKOFF, FLEX, MAX_ATTEMPTS, MIN_SPACING, PlayerProfiles,
                             QUEUE, parse_ranked, parse_recent)


PUUID = 'PublicAccount_PUUID_1234567890'


def player(name='ContaReal', tag='BR1', team='ORDER', champion='Ahri', **fields):
    return dict(riotIdGameName=name, riotIdTagLine=tag, riotId=name + '#' + tag,
                team=team, championName=champion, **fields)


def reading(*others):
    own = player()
    return {'activePlayer': copy.deepcopy(own), 'allPlayers': [own] + list(others)}


def ranked(**fields):
    return {'queueMap': {QUEUE: dict(queueType=QUEUE, tier='GOLD', division='II',
                                    leaguePoints=41, wins=6, losses=4, **fields)}}


def match(number=1, won=True, kills=5, deaths=2, assists=3, champion=103, **fields):
    return dict(gameId=number, gameCreation=number * 1000, queueId=420,
                gameDuration=1500, participantIdentities=[
                    {'participantId': 7, 'player': {'puuid': 'OtherAccount_123456789012345'}},
                    {'participantId': 8, 'player': {'puuid': PUUID}}],
                participants=[{'participantId': 7, 'championId': 238,
                               'stats': {'win': not won, 'kills': 99, 'deaths': 1, 'assists': 99}},
                              {'participantId': 8, 'championId': champion,
                               'stats': {'win': won, 'kills': kills, 'deaths': deaths, 'assists': assists}}],
                **fields)


def history(*games):
    return {'games': {'games': list(games)}}


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class Client:
    def __init__(self, clock):
        self.clock, self.calls = clock, []
        self.phase = 'InProgress'
        self.privacy = 'PUBLIC'
        self.dto = {}
        self.rank = ranked()
        self.history = history(match())
        self.fail = None
        self.hook = None

    def call(self, name, argument=None):
        self.calls.append((name, argument, self.clock()))
        self.clock.now += MIN_SPACING
        if self.hook:
            self.hook(name)
        if self.fail == name:
            raise RuntimeError('DO_NOT_EXPORT token name#tag PUUID failure')

    def player_phase(self):
        self.call('phase')
        return self.phase

    def lookup_summoner(self, riot_id):
        self.call('lookup', riot_id)
        name, tag = riot_id.rsplit('#', 1)
        return dict(gameName=name, tagLine=tag, puuid=PUUID, privacy=self.privacy, **self.dto)

    def ranked_stats(self, puuid):
        self.call('ranked', puuid)
        return copy.deepcopy(self.rank)

    def recent_matches(self, puuid):
        self.call('recent', puuid)
        return copy.deepcopy(self.history)


class RankedParserTests(unittest.TestCase):
    def test_exact_queue_and_percentage(self):
        result = parse_ranked(ranked())
        self.assertTrue(result['available'])
        self.assertEqual((result['wins'], result['losses'], result['win_rate']), (6, 4, 60.0))

    def test_queues_schema(self):
        result = parse_ranked({'queues': [ranked()['queueMap'][QUEUE]]})
        self.assertTrue(result['available'])

    def test_uses_flex_when_solo_is_missing(self):
        entry = dict(ranked()['queueMap'][QUEUE], queueType=FLEX)
        result = parse_ranked({'queueMap': {FLEX: entry}})
        self.assertEqual((result['queue'], result['tier'], result['win_rate']), (FLEX, 'GOLD', 60))

    def test_missing_solo_queue_is_not_unranked(self):
        result = parse_ranked({'queueMap': {'RANKED_FLEX_SR': ranked()['queueMap'][QUEUE]}})
        self.assertFalse(result['available'])
        self.assertIsNone(result['tier'])
        self.assertIsNone(result['wins'])
        self.assertNotIn('Sem classificação', result['reason'])

    def test_explicit_unranked_without_fabricated_percentage(self):
        value = ranked()
        value['queueMap'][QUEUE].update(tier='NONE', division='NA', wins=0, losses=0, leaguePoints=0)
        result = parse_ranked(value)
        self.assertTrue(result['available'])
        self.assertEqual(result['tier'], 'UNRANKED')
        self.assertIsNone(result['win_rate'])

    def test_invalid_fields_are_not_defaults(self):
        for key, bad in [('wins', True), ('losses', -1), ('tier', 'UNKNOWN'),
                         ('leaguePoints', None), ('division', 'VI'), ('queueType', 'RANKED_FLEX_SR')]:
            with self.subTest(key=key):
                value = ranked()
                value['queueMap'][QUEUE][key] = bad
                result = parse_ranked(value)
                if key in ('tier', 'queueType'):
                    self.assertFalse(result['available'])
                elif key in ('wins', 'losses'):
                    self.assertTrue(result['available'])
                    self.assertIsNone(result['win_rate'])
                else:
                    self.assertTrue(result['available'])
                    self.assertIsNone(result['lp' if key == 'leaguePoints' else key])
        value = ranked()
        del value['queueMap'][QUEUE]['wins']
        self.assertIsNone(parse_ranked(value)['wins'])

    def test_duplicate_solo_entries_are_ambiguous(self):
        self.assertFalse(parse_ranked({'queues': [ranked()['queueMap'][QUEUE]] * 2})['available'])


class RecentParserTests(unittest.TestCase):
    def test_matches_exact_participant_not_first(self):
        result = parse_recent(history(match()), PUUID, 103)
        self.assertEqual((result['kills'], result['deaths'], result['assists'], result['kda']), (5, 2, 3, 4.0))
        self.assertEqual((result['games'], result['win_rate'], result['champion_games']), (1, 100.0, 1))

    def test_aggregate_kda_is_ratio_of_totals(self):
        result = parse_recent(history(match(1, kills=10, deaths=1, assists=0),
                                      match(2, won=False, kills=0, deaths=9, assists=0)), PUUID)
        self.assertEqual(result['kda'], 1.0)
        self.assertEqual((result['kills'], result['deaths'], result['win_rate']), (5, 5, 50))

    def test_no_deaths_has_label_and_no_infinite_or_invented_kda(self):
        result = parse_recent(history(match(deaths=0)), PUUID)
        self.assertIsNone(result['kda'])
        self.assertEqual(result['kda_label'], 'Sem mortes na amostra')
        json.dumps(result, allow_nan=False)

    def test_filters_remakes_and_other_queues(self):
        short, other = match(2), match(3)
        short['gameDuration'], other['queueId'] = 299, 1700
        result = parse_recent(history(match(), short, other), PUUID)
        self.assertEqual(result['games'], 1)
        self.assertEqual(result['win_rate'], 100)

    def test_aram_is_available_without_solo(self):
        other = match()
        other['queueId'] = 2400
        result = parse_recent(history(other), PUUID)
        self.assertTrue(result['available'])
        self.assertEqual((result['games'], result['win_rate']), (1, 100))

    def test_last_twenty_are_deduplicated(self):
        games = [match(number, won=number > 10) for number in range(1, 20)]
        games.append(copy.deepcopy(games[-1]))
        result = parse_recent(history(*games), PUUID)
        self.assertEqual((result['games'], result['wins'], result['win_rate']), (19, 9, 47.4))

    def test_champion_sample_uses_exact_id(self):
        result = parse_recent(history(match(1, champion=238), match(2, won=False), match(3)), PUUID, 103)
        self.assertEqual((result['champion_games'], result['champion_win_rate']), (2, 50))
        unknown = parse_recent(history(match()), PUUID)
        self.assertIsNone(unknown['champion_games'])
        self.assertIsNone(unknown['champion_win_rate'])

    def test_missing_or_duplicate_identity_never_assumes_first(self):
        for mode in ('missing', 'duplicate', 'wrong-participant', 'duplicate-participant'):
            with self.subTest(mode=mode):
                game = match()
                if mode == 'missing':
                    game['participantIdentities'][1]['player']['puuid'] = 'someone-else'
                elif mode == 'duplicate':
                    game['participantIdentities'].append(copy.deepcopy(game['participantIdentities'][1]))
                elif mode == 'wrong-participant':
                    game['participantIdentities'][1]['participantId'] = 99
                else:
                    game['participants'].append(copy.deepcopy(game['participants'][1]))
                self.assertFalse(parse_recent(history(game), PUUID)['available'])

    def test_invalid_win_kda_and_identifiers_are_unavailable(self):
        for key, value in [('win', 'Win'), ('kills', True), ('deaths', -1), ('assists', None)]:
            with self.subTest(key=key):
                game = match()
                game['participants'][1]['stats'][key] = value
                self.assertFalse(parse_recent(history(game), PUUID)['available'])
        for key, value in [('gameId', True), ('gameCreation', '1'), ('gameDuration', float('nan'))]:
            game = match()
            game[key] = value
            self.assertFalse(parse_recent(history(game), PUUID)['available'])

    def test_oversized_or_wrong_schema_is_unavailable(self):
        for value in ([], {'games': []}, history(*[match(number) for number in range(1, 22)])):
            self.assertFalse(parse_recent(value, PUUID)['available'])


class PlayerProfilesTests(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.client = Client(self.clock)
        self.profiles = PlayerProfiles(client=self.client, clock=self.clock, wall_clock=lambda: 1_700_000_000)
        self.addCleanup(self.profiles.close)
        self.raw, self.snapshot = reading(), {'game_time': 100, 'player': {'champion': 'Ahri'}}

    def observe(self, raw=None, session='session-1'):
        self.profiles.observe(raw or self.raw, self.snapshot, session)

    def run_once(self):
        self.observe()
        self.assertTrue(self.profiles._work_once())
        return self.profiles.status()

    def test_observe_and_status_do_not_perform_io(self):
        self.observe()
        self.assertEqual(self.profiles.status()['state'], 'loading')
        self.assertEqual(self.client.calls, [])

    def test_integrated_scouting_tags_premades_and_team_summary(self):
        raw = reading(player('Dupla', champion='Lux', championId=99, position='MIDDLE'),
                      player('Rival', champion='Leona', championId=89, position='UTILITY'),
                      player('OutraEquipe', champion='Zed', championId=238, team='CHAOS', position='MIDDLE'))
        raw['allPlayers'][0].update(championId=103, position='TOP')
        queue_history = []
        identities = {row['riotId']: f'ScoutingFixturePlayer_{index:03d}' for index, row in enumerate(raw['allPlayers'])}
        raw['allPlayers'][1].pop('riotIdGameName')
        for number, queue in enumerate((440, 450, 400, 430, 490, 400), 1):
            game = dict(gameId=number, gameDuration=1500, queueId=queue,
                        gameCreation=(1_700_000_000 - 50_000 + number * 60) * 1000,
                        participantIdentities=[], participants=[])
            for index, (row, team) in enumerate(zip(raw['allPlayers'], (100, 100, 200, 100)), 1):
                won = team == 100
                game['participantIdentities'].append({'participantId':index, 'player':{'puuid':identities[row['riotId']]}})
                game['participants'].append(dict(participantId=index, teamId=team, championId=row['championId'],
                    teamPosition='MIDDLE', stats=dict(win=won, kills=8 if won else 2, deaths=2 if won else 10,
                    assists=9 if won else 1, visionScore=40 if won else 1, wardsPlaced=18 if won else 1,
                    goldEarned=12000, totalDamageDealtToChampions=30000 if won else 10000)))
            queue_history.append(game)
        lookup = self.client.lookup_summoner
        self.client.lookup_summoner = lambda riot_id: dict(lookup(riot_id), puuid=identities[riot_id], summonerLevel=175)
        self.client.rank = {'queueMap': {FLEX: dict(queueType=FLEX, tier='GOLD', division='III', leaguePoints=57, wins=9, losses=0)}}
        def cached_inputs(puuid, *, wait):
            self.client.call('scout', puuid)
            return self.client.rank, history(*queue_history), None
        self.client.scouting_inputs = cached_inputs
        for _ in raw['allPlayers']:
            self.profiles.observe(raw, {'map_number':11}, 'scout', preferred_queue=FLEX)
            self.assertTrue(self.profiles._work_once())
        result = self.profiles.status()
        own, duo, rival, enemy = result['players']
        self.assertEqual(own['overall'], {'rate':100, 'count':6, 'source':'recent'})
        self.assertEqual((duo['riot_id'], duo['level'], duo['ranked']['queue'], duo['ranked']['lp']), ('Dupla#BR1', 175, FLEX, 57))
        self.assertEqual(own['premade'], duo['premade'])
        self.assertEqual(own['premade'], {'group':1, 'size':2, 'games':6})
        self.assertNotIn('premade', rival)
        self.assertNotIn('premade', enemy)
        self.assertEqual(own['recent']['top_champions'], [{'champion_id':103,'games':6}])
        self.assertEqual((own['recent']['main_role'], own['current_role'], own['recent']['games_12h']), ('MID','TOP',0))
        self.assertEqual((own['recent']['champion_kda'], own['recent']['champion_games']), (8.5, 6))
        self.assertEqual({tag['code'] for tag in own['recent']['tags']}, {'hot','waking','otp','casual','kda','damage','vision_high','autofill'})
        self.assertTrue({'cold','deaths','vision_low','champion_low'} <= {tag['code'] for tag in rival['recent']['tags']})
        self.assertEqual(result['team_summary']['ally']['win_rate'], {'value':66.67,'count':3})
        self.assertEqual(result['team_summary']['enemy']['gold_per_min'], {'value':480,'count':1})
        self.assertEqual(result['team_summary']['enemy']['wards_per_min']['value'], .72)
        self.assertNotIn('ScoutingFixturePlayer_', json.dumps(result))

    def test_worker_publishes_only_aggregates_and_deep_copies(self):
        result = self.run_once()
        self.assertEqual(result['state'], 'ready')
        self.assertEqual(result['players'][0]['team'], 'ally')
        self.assertTrue(result['players'][0]['self'])
        public = json.dumps(result)
        self.assertEqual(result['players'][0]['riot_id'], 'ContaReal#BR1')
        for private in (PUUID, 'riotId', 'summoner', 'participantId', 'puuid'):
            self.assertNotIn(private, public)
        result['players'][0]['ranked']['wins'] = 999
        self.assertEqual(self.profiles.status()['players'][0]['ranked']['wins'], 6)

    def test_third_party_requires_explicit_public_privacy(self):
        for privacy in ('PRIVATE', None, 'UNKNOWN', ''):
            with self.subTest(privacy=privacy):
                self.profiles.clear()
                self.client.calls.clear()
                self.client.privacy = privacy
                self.observe(reading(player('OutraConta', team='CHAOS', champion='Zed')))
                self.assertTrue(self.profiles._work_once())
                self.observe(reading(player('OutraConta', team='CHAOS', champion='Zed')))
                self.assertTrue(self.profiles._work_once())
                self.assertEqual(sum(call[0] == 'ranked' for call in self.client.calls), 1)
                self.assertEqual(sum(call[0] == 'recent' for call in self.client.calls), 1)
                result = self.profiles.status()['players'][1]
                self.assertEqual((result['team'], result['self']), ('enemy', False))
                self.assertIn('não autorizado', result['ranked']['reason'])

    def test_own_private_profile_is_allowed_after_exact_identity(self):
        self.client.privacy = 'PRIVATE'
        self.assertTrue(self.run_once()['available'])

    def test_third_party_uses_recent_winrate_when_season_losses_are_zero(self):
        for losses in (0, 12):
            with self.subTest(losses=losses):
                self.profiles.clear()
                raw = reading(player('OutraConta', team='CHAOS', champion='Zed'))
                self.client.rank['queueMap'][QUEUE].update(wins=39, losses=losses)
                self.observe(raw)
                self.assertTrue(self.profiles._work_once())
                self.observe(raw)
                self.assertTrue(self.profiles._work_once())
                result = self.profiles.status()['players'][1]
                rank = result['ranked']
                self.assertTrue(rank['available'])
                self.assertEqual((rank['tier'], rank['division'], rank['lp']), ('GOLD', 'II', 41))
                self.assertEqual(rank['record_complete'], losses > 0)
                self.assertEqual(result['overall']['source'], 'solo' if losses else 'recent')
                self.assertEqual(result['overall']['rate'], 76.5 if losses else 100)
                if not losses:
                    self.assertEqual((rank['wins'], rank['losses'], rank['win_rate']), (None, None, None))
                self.assertTrue(result['recent']['available'])
                self.assertEqual((result['recent']['games'], result['recent']['wins'],
                                  result['recent']['win_rate']), (1, 1, 100))

    def test_own_season_record_stays_complete_with_validated_wins_and_losses(self):
        for wins, losses, expected in ((6, 4, 60), (39, 0, 100), (0, 0, None)):
            with self.subTest(wins=wins, losses=losses):
                self.profiles.clear()
                self.client.rank['queueMap'][QUEUE].update(wins=wins, losses=losses)
                result = self.run_once()['players'][0]['ranked']
                self.assertTrue(result['available'])
                self.assertTrue(result['record_complete'])
                self.assertEqual((result['wins'], result['losses'], result['win_rate']),
                                 (wins, losses, expected))

    def test_third_party_season_projection_survives_independent_recent_retry(self):
        self.client.rank['queueMap'][QUEUE]['losses'] = 0
        raw = reading(player('OutraConta', team='CHAOS', champion='Zed'))
        self.observe(raw)
        self.assertTrue(self.profiles._work_once())
        self.client.fail = 'recent'
        self.observe(raw)
        self.assertTrue(self.profiles._work_once())
        result = self.profiles.status()['players'][1]
        self.assertTrue(result['ranked']['available'])
        self.assertFalse(result['ranked']['record_complete'])
        self.assertFalse(result['recent']['available'])
        ranked_queries = sum(call[0] == 'ranked' for call in self.client.calls)
        self.clock.now = self.profiles._backoff_until
        self.client.fail = None
        self.observe(raw)
        self.assertTrue(self.profiles._work_once())
        result = self.profiles.status()['players'][1]
        self.assertEqual(sum(call[0] == 'ranked' for call in self.client.calls), ranked_queries)
        self.assertTrue(result['recent']['available'])
        self.assertEqual((result['ranked']['wins'], result['ranked']['losses'],
                          result['ranked']['win_rate'], result['ranked']['record_complete']),
                         (None, None, None, False))

    def test_lookup_must_confirm_exact_public_riot_id_and_safe_puuid(self):
        for field, value in [('gameName', 'Different'), ('tagLine', 'different'),
                             ('puuid', 'short'), ('puuid', 'x' * 129), ('puuid', '/' * 30)]:
            with self.subTest(field=field, value=value):
                self.profiles.clear()
                self.client.calls.clear()
                # Override the fake DTO without duplicate keyword construction.
                original = self.client.lookup_summoner
                def dto(riot_id):
                    result = original(riot_id)
                    result[field] = value
                    return result
                self.client.lookup_summoner = dto
                try:
                    self.assertFalse(self.run_once()['available'])
                    self.assertFalse(any(call[0] in ('ranked', 'recent') for call in self.client.calls))
                finally:
                    self.client.lookup_summoner = original

    def test_hidden_flags_and_generic_names_never_resolve(self):
        for fields in ({'isAnonymized': True}, {'hidden': 1}, {'streamerMode': True},
                       {'isObfuscated': True}, {'hidden': None}, {'hidden': {}}, {'streamerMode': 'false'},
                       {'riotIdGameName': 'Player1', 'riotId': 'Player1#BR1'},
                       {'riotIdGameName': 'Invocador1', 'riotId': 'Invocador1#BR1'},
                       {'riotIdGameName': 'Anônimo', 'riotId': 'Anônimo#BR1'},
                       {'riotIdTagLine': '', 'riotId': 'OutraConta#'}):
            with self.subTest(fields=fields):
                self.profiles.clear()
                self.client.calls.clear()
                other = player('OutraConta', team='CHAOS')
                other.update(fields)
                self.observe(reading(other))
                self.assertEqual(len(self.profiles._jobs), 1)
                self.assertFalse(self.profiles.status()['players'][1]['ranked']['available'])

    def test_false_privacy_flags_do_not_hide_public_id(self):
        self.observe(reading(player('OutraConta', isAnonymized=False, hidden=0)))
        self.assertEqual(len(self.profiles._jobs), 2)

    def test_name_limit_matches_lookup_bound(self):
        other = player('a' * 49)
        self.observe(reading(other))
        self.assertEqual(len(self.profiles._jobs), 1)

    def test_no_fallback_to_legacy_name_puuid_or_champion(self):
        other = player('OutraConta', team='CHAOS')
        for key in ('riotId', 'riotIdGameName', 'riotIdTagLine'):
            other.pop(key)
        other.update(summonerName='RealLegacy', puuid=PUUID)
        self.observe(reading(other))
        self.assertEqual(len(self.profiles._jobs), 1)

    def test_active_player_requires_unique_full_riot_id(self):
        for change in ('duplicate', 'missing', 'mismatch'):
            with self.subTest(change=change):
                raw = reading()
                if change == 'duplicate':
                    raw['allPlayers'].append(player())
                elif change == 'missing':
                    raw['activePlayer'].pop('riotIdGameName')
                    raw['activePlayer'].pop('riotId')
                else:
                    raw['activePlayer']['riotId'] = 'different#BR1'
                self.observe(raw)
                self.assertEqual(self.profiles.status()['players'], [])
                self.assertFalse(self.profiles._work_once())

    def test_duplicate_other_identity_is_not_looked_up(self):
        self.observe(reading(player('OutraConta'), player('OutraConta', team='CHAOS')))
        self.assertEqual(len(self.profiles._jobs), 1)

    def test_phase_is_rechecked_and_non_active_phase_clears(self):
        self.client.phase = 'Matchmaking'
        result = self.run_once()
        self.assertFalse(result['available'])
        self.assertEqual(result['players'], [])
        self.assertEqual([call[0] for call in self.client.calls], ['phase'])

    def test_phase_change_during_lookup_stops_ranked_and_history(self):
        self.client.hook = lambda name: setattr(self.client, 'phase', 'EndOfGame') if name == 'lookup' else None
        result = self.run_once()
        self.assertEqual(result['players'], [])
        self.assertFalse(any(call[0] in ('ranked', 'recent') for call in self.client.calls))

    def test_phase_change_during_history_discards_response(self):
        self.client.hook = lambda name: setattr(self.client, 'phase', 'EndOfGame') if name == 'recent' else None
        result = self.run_once()
        self.assertEqual(result['players'], [])
        self.assertIsNone(result['updated_at'])

    def test_stale_after_ten_seconds_and_no_observer_data_retention(self):
        self.run_once()
        self.clock.now += 10
        result = self.profiles.status()
        self.assertEqual((result['available'], result['state'], result['players']), (False, 'stale', []))
        self.assertEqual(self.profiles._jobs, [])
        self.assertIsNone(self.profiles._roster)

    def test_stale_worker_clears_without_status_call(self):
        self.observe()
        self.clock.now += 10
        self.assertFalse(self.profiles._work_once())
        self.assertEqual(self.profiles._jobs, [])

    def test_allowed_false_cancels_and_clears(self):
        self.observe()
        self.assertEqual(self.profiles.status(allowed=False)['players'], [])
        self.assertFalse(self.profiles._work_once())
        self.assertIsNone(self.profiles._session)

    def test_roster_and_session_changes_replace_all_cached_rows(self):
        self.run_once()
        old_generation = self.profiles._generation
        self.observe(reading(player('OutraConta', team='CHAOS')), session='session-2')
        result = self.profiles.status()
        self.assertGreater(self.profiles._generation, old_generation)
        self.assertFalse(result['available'])
        self.assertEqual(len(result['players']), 2)

    def test_inflight_result_is_discarded_after_new_generation_with_same_ids(self):
        self.observe()
        changed = []
        def restart(name):
            if name == 'recent' and not changed:
                changed.append(True)
                self.profiles.clear()
                self.observe()
        self.client.hook = restart
        self.assertTrue(self.profiles._work_once())
        result = self.profiles.status()
        self.assertFalse(result['available'])
        self.assertIsNone(result['updated_at'])
        self.assertEqual(self.profiles._jobs[0]['attempts'], 0)

    def test_stale_during_request_invalidates_before_reobservation(self):
        self.observe()
        changed = []
        def expire(name):
            if name == 'lookup' and not changed:
                changed.append(True)
                self.clock.now += 10
        self.client.hook = expire
        self.assertTrue(self.profiles._work_once())
        generation = self.profiles._generation
        self.assertEqual(self.profiles._jobs, [])
        self.client.hook = None
        self.observe()
        self.assertGreater(self.profiles._generation, generation)
        self.assertTrue(self.profiles._work_once())
        self.assertEqual(self.profiles.status()['state'], 'ready')

    def test_ranked_and_history_fail_independently(self):
        self.client.fail = 'recent'
        result = self.run_once()['players'][0]
        self.assertTrue(result['ranked']['available'])
        self.assertFalse(result['recent']['available'])
        self.assertNotIn('DO_NOT_EXPORT', json.dumps(self.profiles.status()))

    def test_retry_backoff_is_global_and_attempts_are_limited(self):
        self.client.fail = 'lookup'
        raw = reading(player('OutraConta', team='CHAOS'))
        self.observe(raw)
        self.profiles._work_once()
        count = len(self.client.calls)
        self.assertFalse(self.profiles._work_once())
        self.assertEqual(len(self.client.calls), count)
        self.assertAlmostEqual(self.profiles._backoff_until - self.clock(), BACKOFF[0])
        for attempt in range(2, MAX_ATTEMPTS + 1):
            self.clock.now = self.profiles._backoff_until
            self.observe(raw)
            self.assertTrue(self.profiles._work_once())
            self.assertEqual(self.profiles._jobs[0]['attempts'], attempt)
        self.assertTrue(self.profiles._jobs[0]['done'])
        self.assertEqual(sum(call[0] == 'lookup' and call[1] == 'ContaReal#BR1' for call in self.client.calls), 3)

    def test_retry_keeps_successful_component_and_does_not_request_it_again(self):
        self.client.fail = 'recent'
        self.run_once()
        self.clock.now = self.profiles._backoff_until
        self.client.fail = None
        self.observe()
        self.profiles._work_once()
        self.assertEqual(sum(call[0] == 'ranked' for call in self.client.calls), 1)
        self.assertTrue(self.profiles.status()['players'][0]['recent']['available'])

    def test_every_client_request_respects_minimum_spacing(self):
        self.profiles._interval = max(MIN_SPACING, .001)
        self.run_once()
        starts = [call[2] for call in self.client.calls]
        self.assertTrue(all(right - left >= MIN_SPACING - 1e-9 for left, right in zip(starts, starts[1:])))
        self.assertEqual(self.client.calls[0][0], 'phase')
        self.assertEqual(self.client.calls[-1][0], 'phase')

    def test_spacing_wait_is_enforced_even_for_immediate_responses(self):
        profiles = PlayerProfiles(client=self.client, clock=time.monotonic, interval=.001)
        self.addCleanup(profiles.close)
        profiles.observe(self.raw, self.snapshot, 'spacing')
        starts = []
        generation = profiles._generation
        profiles._call(generation, lambda: starts.append(time.monotonic()))
        profiles._call(generation, lambda: starts.append(time.monotonic()))
        self.assertEqual(profiles._interval, MIN_SPACING)
        self.assertGreaterEqual(starts[1] - starts[0], MIN_SPACING - .01)

    def test_temporary_phase_failure_retries_without_stuck_running_job(self):
        self.client.fail = 'phase'
        self.run_once()
        self.assertFalse(self.profiles._jobs[0]['running'])
        self.assertFalse(self.profiles._jobs[0]['done'])
        self.clock.now = self.profiles._backoff_until
        self.observe()
        self.client.fail = None
        self.assertTrue(self.profiles._work_once())
        self.assertTrue(self.profiles.status()['available'])

    def test_maximum_roster_and_jobs(self):
        others = [player('Conta' + str(index), team='CHAOS') for index in range(9)]
        self.observe(reading(*others))
        self.assertEqual(len(self.profiles._jobs), 10)
        self.observe(reading(*(others + [player('Excesso')])) )
        self.assertEqual(self.profiles._jobs, [])

    def test_close_cancels_inflight_lookup_without_publishing(self):
        entered, release = threading.Event(), threading.Event()
        self.observe()
        def block(name):
            if name == 'lookup':
                entered.set()
                release.wait(3)
        self.client.hook = block
        worker = threading.Thread(target=self.profiles._work_once)
        worker.start()
        self.assertTrue(entered.wait(1))
        self.profiles.close()
        release.set()
        worker.join(1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(self.profiles.status()['players'], [])
        self.assertFalse(any(call[0] in ('ranked', 'recent') for call in self.client.calls))

    def test_start_is_idempotent_and_close_stops_worker(self):
        self.observe()
        self.profiles.start()
        first = self.profiles._thread
        self.profiles.start()
        self.assertIs(self.profiles._thread, first)
        deadline = time.monotonic() + 2
        while not self.profiles.status()['available'] and time.monotonic() < deadline:
            time.sleep(.01)
        self.assertTrue(self.profiles.status()['available'])
        self.profiles.close()
        self.assertFalse(first.is_alive())


if __name__ == '__main__':
    unittest.main()
