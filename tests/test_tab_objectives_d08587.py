import copy
import unittest
from demo import DemoSource
from engine import Engine, DEFAULT_SETTINGS
from tests.test_engine import raw, objective


class TeamObjectivesTests(unittest.TestCase):
    def test_observed_teams_unknown_dedup_and_reset(self):
        engine = Engine(copy.deepcopy(DEFAULT_SETTINGS))
        events = [objective(1, 10, 'LegacyName', 'HordeKill'),
                  objective(2, 11, 'OpponentLegacy', 'HordeKill'),
                  objective(3, 12, 'Unknown', 'HordeKill'),
                  objective(4, 13, 'LegacyName', 'VoidGrubKill')]
        first = engine.update(raw(at=30, events=events), now=1)['snapshot']
        self.assertEqual(first['objective_totals']['Vastilarva abatida'], {'ORDER': 2, 'CHAOS': 1, 'unknown': 1})
        second = engine.update(raw(at=32, events=events), now=2)['snapshot']
        self.assertEqual(first['objective_totals'], second['objective_totals'])
        third = engine.update(raw(at=1), now=3)['snapshot']
        self.assertEqual(third['objective_totals']['Vastilarva abatida'], {'ORDER': 0, 'CHAOS': 0, 'unknown': 0})
        self.assertEqual(first['objective_totals']['Vastilarva abatida']['ORDER'], 2)

    def test_explicit_team_and_conflict(self):
        events = [dict(objective(1, 10, 'Unknown', 'HordeKill'), KillerTeam='CHAOS'),
                  dict(objective(2, 11, 'LegacyName', 'HordeKill'), KillerTeam='CHAOS')]
        snapshot = Engine(DEFAULT_SETTINGS).update(raw(at=30, events=events), now=1)['snapshot']
        self.assertEqual(snapshot['objective_totals']['Vastilarva abatida'], {'ORDER': 0, 'CHAOS': 1, 'unknown': 1})

    def test_demo_observed_schedule(self):
        clock = [0]
        source = DemoSource(clock=lambda: clock[0])
        source.next()
        clock[0] = 1100
        reading = source.next()
        # Source advances elapsed time according to its existing demo speed.
        reading['gameData']['gameTime'] = max(1100, reading['gameData']['gameTime'])
        snapshot = Engine(DEFAULT_SETTINGS).update(reading, now=1)['snapshot']
        totals = snapshot['objective_totals']
        self.assertGreaterEqual(totals['Vastilarva abatida']['ORDER'], 2)
        self.assertGreaterEqual(totals['Vastilarva abatida']['CHAOS'], 1)
        self.assertGreaterEqual(totals['Arauto abatido']['CHAOS'], 1)
        self.assertGreaterEqual(totals['Dragão abatido']['ORDER'], 1)
        self.assertGreaterEqual(totals['Torre destruída']['ORDER'], 1)


if __name__ == '__main__':
    unittest.main()
