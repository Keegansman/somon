"""Behavioral tests for noisy/cumulative Live Client Data API snapshots."""

import copy
import json
import unittest

from demo import DemoSource
from engine import DEFAULT_SETTINGS, Engine, comparison_brief


def raw(at=0, health=100, gold=500, events=None, role="MIDDLE", name="Rafael#BR1", champion="Ahri", dead=False):
    return {
        "activePlayer": {
            "riotId": name, "summonerName": "LegacyName", "level": 8,
            "championStats": {"currentHealth": health * 10, "maxHealth": 1000},
            "currentGold": gold,
        },
        "allPlayers": [
            {"riotId": name, "summonerName": "LegacyName", "championName": champion,
             "position": role, "team": "ORDER", "isDead": dead, "level": 8,
             "scores": {"kills": 3, "deaths": 2, "assists": 4, "creepScore": 80, "wardScore": 7}},
            {"riotId": "OpponentSecret#BR1", "summonerName": "OpponentLegacy", "team": "CHAOS",
             "championName": "Lux", "scores": {"kills": 2, "deaths": 3, "assists": 1}},
        ],
        "gameData": {"gameTime": at, "gameMode": "CLASSIC", "mapNumber": 11},
        "events": {"Events": events or []},
    }


def objective(event_id, at, killer="OpponentLegacy", event_name="DragonKill"):
    return {"EventID": event_id, "EventName": event_name, "EventTime": at,
            "KillerName": killer, "DragonType": "Earth"}


class ViegoIdentityTests(unittest.TestCase):
    """Isolated possession frames; not a claim of a captured live possession."""

    @staticmethod
    def reading(at, champion="Viego", ultimate="ViegoR"):
        value = raw(at, role="JUNGLE", champion=champion)
        value["activePlayer"]["abilities"] = {"R": {"id": ultimate}}
        value["allPlayers"][0]["items"] = [
            {"itemID": 6672, "displayName": "Item próprio", "slot": 0, "count": 1},
            {"itemID": 3340, "displayName": "Sentinela", "slot": 6, "count": 1}]
        value["allPlayers"][1].update(position="JUNGLE", level=8)
        return value

    def test_known_viego_possession_keeps_session_counters_and_own_views_without_borrowed_items(self):
        engine = Engine()
        first = engine.update(self.reading(100), now=0)
        borrowed = self.reading(110, champion="Teemo")
        borrowed["allPlayers"][0]["scores"].update(kills=4, creepScore=90)
        borrowed["allPlayers"][0]["items"] = [
            {"itemID": 3084, "displayName": "Item emprestado", "slot": 0, "count": 1}]
        untouched = copy.deepcopy(borrowed)
        transformed = engine.update(borrowed, now=20)
        self.assertEqual(borrowed, untouched)
        self.assertEqual(transformed["session_id"], first["session_id"])
        self.assertFalse(transformed["reset"])
        self.assertIsNone(transformed["previous_summary"])
        snapshot = transformed["snapshot"]
        self.assertEqual(snapshot["player"]["champion"], "Viego")
        self.assertEqual(snapshot["player"]["kills"], 4)
        self.assertEqual(snapshot["player"]["cs"], 90)
        self.assertTrue(snapshot["player"]["borrowed_form"])
        self.assertFalse(snapshot["player"]["items_available"])
        self.assertEqual(snapshot["player"]["items"], [])
        self.assertEqual(len(snapshot["allies"]), 1)
        self.assertEqual(snapshot["allies"][0]["champion"], "Viego")
        self.assertEqual(snapshot["allies"][0]["items"], [])
        self.assertTrue(snapshot["allies"][0]["self"])
        self.assertEqual(snapshot["lane_opponent"]["own"]["champion"], "Viego")
        self.assertEqual(snapshot["lane_opponent"]["own"]["items"], [])
        self.assertEqual(snapshot["enemies"][0]["champion"], "Lux")

        returned = self.reading(120)
        returned["allPlayers"][0]["scores"].update(kills=5, creepScore=100)
        resumed = engine.update(returned, now=40)
        self.assertFalse(resumed["reset"])
        self.assertEqual(resumed["session_id"], first["session_id"])
        self.assertFalse(resumed["snapshot"]["player"]["borrowed_form"])
        self.assertTrue(resumed["snapshot"]["player"]["items_available"])
        self.assertEqual([item["id"] for item in resumed["snapshot"]["player"]["items"]], [6672, 3340])
        self.assertEqual(engine.make_summary()["champion"], "Viego")
        self.assertEqual(engine.make_summary()["cs"], 100)
        self.assertEqual(len(resumed["snapshot"]["samples"]), 3)

    def test_possession_does_not_rebase_or_replay_cumulative_events(self):
        engine = Engine()
        first = self.reading(100)
        old_event = objective(1, 90)
        first["events"]["Events"] = [old_event]
        engine.update(first, now=0)
        borrowed = self.reading(110, champion="Teemo")
        borrowed["events"]["Events"] = [old_event, objective(2, 105)]
        update = engine.update(borrowed, now=20)
        self.assertFalse(update["reset"])
        self.assertEqual(len(update["snapshot"]["objectives"]), 2)
        self.assertEqual([alert["kind"] for alert in update["alerts"]], ["objectives"])
        again = engine.update(borrowed, now=40)
        self.assertEqual(again["alerts"], [])
        self.assertEqual(len(again["snapshot"]["objectives"]), 2)

    def test_changed_champion_without_explicit_viego_ultimate_still_starts_a_new_session(self):
        for ultimate in (None, "TeemoR", "viegor", True, {"id": "ViegoR"}):
            with self.subTest(ultimate=ultimate):
                engine = Engine()
                first = engine.update(self.reading(100), now=0)
                value = self.reading(110, champion="Teemo", ultimate=ultimate)
                if ultimate is None:
                    value["activePlayer"].pop("abilities")
                changed = engine.update(value, now=20)
                self.assertTrue(changed["reset"])
                self.assertNotEqual(changed["session_id"], first["session_id"])
                self.assertEqual(changed["previous_summary"]["champion"], "Viego")
                self.assertEqual(changed["snapshot"]["player"]["champion"], "Teemo")
                self.assertFalse(changed["snapshot"]["player"]["borrowed_form"])

    def test_viego_evidence_does_not_override_account_team_clock_or_map_boundaries(self):
        for boundary in ("account", "team", "clock", "map", "mode"):
            with self.subTest(boundary=boundary):
                engine = Engine()
                first = engine.update(self.reading(100), now=0)
                value = self.reading(110, champion="Teemo")
                if boundary == "account":
                    value["activePlayer"]["riotId"] = "Other#BR1"
                    value["allPlayers"][0]["riotId"] = "Other#BR1"
                elif boundary == "team":
                    value["allPlayers"][0]["team"] = "CHAOS"
                elif boundary == "clock":
                    value["gameData"]["gameTime"] = 0
                elif boundary == "map":
                    value["gameData"]["mapNumber"] = 12
                else:
                    value["gameData"]["gameMode"] = "ARAM"
                changed = engine.update(value, now=20)
                self.assertTrue(changed["reset"])
                self.assertNotEqual(changed["session_id"], first["session_id"])
                self.assertEqual(changed["snapshot"]["player"]["champion"], "Teemo")

    def test_confirmed_game_end_does_not_pin_viego_into_another_champion(self):
        engine = Engine()
        engine.update(self.reading(100), now=0)
        finished = self.reading(110)
        finished["events"]["Events"] = [
            {"EventID": 1, "EventName": "GameEnd", "EventTime": 110, "Result": "Win"}]
        end = engine.update(finished, now=20)
        self.assertTrue(end["summary"]["completed"])
        changed = engine.update(self.reading(120, champion="Teemo"), now=40)
        self.assertTrue(changed["reset"])
        self.assertTrue(changed["previous_summary"]["completed"])
        self.assertEqual(changed["snapshot"]["player"]["champion"], "Teemo")

    def test_ultimate_signature_does_not_infer_a_viego_without_a_known_viego_baseline(self):
        for initial in (None, "Ahri", "Sylas"):
            with self.subTest(initial=initial):
                engine = Engine()
                if initial is not None:
                    engine.update(self.reading(100, champion=initial), now=0)
                result = engine.update(self.reading(110, champion="Teemo"), now=20)
                self.assertEqual(result["snapshot"]["player"]["champion"], "Teemo")
                self.assertFalse(result["snapshot"]["player"]["borrowed_form"])
                self.assertEqual(result["reset"], initial is not None)

    def test_ambiguous_active_player_still_rejects_the_possession_frame(self):
        engine = Engine()
        baseline = engine.update(self.reading(100), now=0)
        value = self.reading(110, champion="Teemo")
        value["allPlayers"].append(copy.deepcopy(value["allPlayers"][0]))
        result = engine.update(value, now=20)
        self.assertFalse(result["accepted"])
        self.assertFalse(result["reset"])
        self.assertEqual(result["snapshot"], baseline["snapshot"])


class EngineBehaviorTests(unittest.TestCase):
    def test_cumulative_events_deduplicate_and_attach_is_silent(self):
        engine = Engine()
        first = objective(1, 100)
        attached = engine.update(raw(600, events=[first]), now=0)
        self.assertEqual(attached["alerts"], [])
        self.assertEqual(len(attached["snapshot"]["objectives"]), 1)
        second = objective(2, 610)
        new = engine.update(raw(610, events=[first, second]), now=10)
        self.assertEqual([a["kind"] for a in new["alerts"]], ["objectives"])
        repeated = engine.update(raw(611, events=[first, second]), now=40)
        self.assertEqual(repeated["alerts"], [])
        self.assertEqual(len(repeated["snapshot"]["objectives"]), 2)

    def test_event_without_id_deduplicates_by_content(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        event = objective(1, 10)
        del event["EventID"]
        engine.update(raw(10, events=[event]), now=10)
        result = engine.update(raw(11, events=[event, copy.deepcopy(event)]), now=40)
        self.assertEqual(result["alerts"], [])
        self.assertEqual(len(result["snapshot"]["events"]), 1)

    def test_health_uses_hysteresis_and_does_not_repeat(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        self.assertEqual(engine.update(raw(10, health=24), now=10)["alerts"][0]["kind"], "health")
        self.assertFalse(engine.update(raw(11, health=20), now=30)["alerts"])
        engine.update(raw(12, health=30), now=31)
        self.assertFalse(engine.update(raw(13, health=24), now=50)["alerts"])
        engine.update(raw(14, health=40), now=51)
        self.assertEqual(engine.update(raw(15, health=24), now=70)["alerts"][0]["kind"], "health")

    def test_dead_player_never_receives_low_health_alert(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        self.assertFalse(engine.update(raw(10, health=0, dead=True), now=10)["alerts"])
        self.assertFalse(engine.update(raw(11, health=20, dead=True), now=30)["alerts"])
        engine.update(raw(12, health=100, dead=False), now=40)
        self.assertEqual(engine.update(raw(20, health=20), now=60)["alerts"][0]["kind"], "health")

    def test_attach_to_existing_low_health_or_high_gold_is_silent(self):
        engine = Engine()
        engine.update(raw(100, health=20, gold=1800), now=0)
        self.assertFalse(engine.update(raw(101, health=15, gold=1900), now=100)["alerts"])
        engine.update(raw(102, health=70, gold=500), now=101)
        self.assertEqual(engine.update(raw(105, health=20, gold=1700), now=120)["alerts"][0]["kind"], "health")

    def test_gold_rearms_after_spending_and_has_cooldown(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        self.assertEqual(engine.update(raw(10, gold=1600), now=10)["alerts"][0]["kind"], "gold")
        self.assertFalse(engine.update(raw(20, gold=1800), now=40)["alerts"])
        engine.update(raw(30, gold=600), now=50)
        self.assertFalse(engine.update(raw(40, gold=1700), now=70)["alerts"])
        self.assertFalse(engine.update(raw(110, gold=1700), now=100)["alerts"])
        engine.update(raw(120, gold=600), now=120)
        self.assertEqual(engine.update(raw(130, gold=1700), now=150)["alerts"][0]["kind"], "gold")

    def test_paused_observation_consumes_alerts_without_backlog(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        engine.configure({"paused": True})
        event = objective(1, 10)
        paused = engine.update(raw(10, health=20, gold=1800, events=[event]), now=10)
        self.assertFalse(paused["alerts"])
        self.assertEqual(len(paused["snapshot"]["events"]), 1)
        engine.configure({"paused": False})
        resumed = engine.update(raw(11, health=20, gold=1800, events=[event]), now=50)
        self.assertFalse(resumed["alerts"])

    def test_disabled_module_does_not_replay_when_enabled(self):
        engine = Engine({"modules": {"gold": False}})
        engine.update(raw(0), now=0)
        self.assertFalse(engine.update(raw(10, gold=1700), now=10)["alerts"])
        engine.configure({"modules": {"gold": True}})
        self.assertFalse(engine.update(raw(11, gold=1700), now=40)["alerts"])

    def test_highest_priority_wins_and_global_gap_discards_losers(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        first = objective(1, 10)
        chosen = engine.update(raw(10, health=20, gold=1800, events=[first]), now=10)
        self.assertEqual(len(chosen["alerts"]), 1)
        self.assertEqual(chosen["alerts"][0]["kind"], "health")
        second = objective(2, 20)
        self.assertFalse(engine.update(raw(20, health=20, gold=1800, events=[first, second]), now=20)["alerts"])
        self.assertFalse(engine.update(raw(21, health=20, gold=1800, events=[first, second]), now=50)["alerts"])

    def test_time_rollback_resets_session_and_dedup_state(self):
        engine = Engine()
        old = objective(1, 90)
        engine.update(raw(100, events=[old]), now=0)
        old_id = engine.session_id
        reset = engine.update(raw(0), now=10)
        self.assertNotEqual(engine.session_id, old_id)
        self.assertTrue(reset["accepted"])
        self.assertTrue(reset["reset"])
        self.assertEqual(reset["session_id"], engine.session_id)
        self.assertEqual(reset["previous_summary"]["id"], old_id)
        self.assertFalse(reset["previous_summary"]["completed"])
        self.assertEqual(reset["previous_summary"]["duration"], 100)
        self.assertEqual(reset["snapshot"]["objectives"], [])
        result = engine.update(raw(10, events=[objective(1, 10)]), now=30)
        self.assertEqual(len(result["alerts"]), 1)

    def test_identity_change_resets_even_without_clock_rollback(self):
        engine = Engine()
        engine.update(raw(100), now=0)
        first_id = engine.session_id
        attached = engine.update(raw(110, name="OtherPlayer#BR1", champion="Ashe", gold=1800), now=20)
        self.assertNotEqual(first_id, engine.session_id)
        self.assertTrue(attached["reset"])
        self.assertEqual(attached["previous_summary"]["id"], first_id)
        self.assertFalse(attached["alerts"])

    def test_champion_change_returns_previous_summary_even_for_same_account(self):
        engine = Engine()
        first = engine.update(raw(100, champion="Ahri"), now=0)
        changed = engine.update(raw(110, champion="Ashe"), now=30)
        self.assertTrue(changed["accepted"])
        self.assertTrue(changed["reset"])
        self.assertNotEqual(changed["session_id"], first["session_id"])
        self.assertEqual(changed["previous_summary"]["champion"], "Ahri")
        self.assertEqual(changed["snapshot"]["player"]["champion"], "Ashe")

    def test_sparse_transient_metrics_are_unknown_not_zero_or_stale(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        sparse = raw(10)
        sparse["activePlayer"].pop("championStats")
        sparse["activePlayer"].pop("currentGold")
        sparse["allPlayers"][0].pop("scores")
        sparse["events"] = {"Events": [None, {}, {"EventName": "DragonKill"}]}
        result = engine.update(sparse, now=10)
        self.assertFalse(result["alerts"])
        self.assertIsNone(result["snapshot"]["player"]["gold"])
        self.assertIsNone(result["snapshot"]["player"]["health_pct"])
        self.assertEqual(result["snapshot"]["player"]["kills"], 3)

    def test_invalid_payload_preserves_previous_snapshot_and_session(self):
        engine = Engine()
        original = engine.update(raw(50), now=0)["snapshot"]
        original_id = engine.session_id
        for invalid in (None, [], {}, {"gameData": {"gameTime": "60"}}, raw(float("nan")), raw(-10),
                        {"gameData": {"gameTime": 60}, "activePlayer": {}}):
            result = engine.update(invalid, now=10)
            self.assertEqual(result["snapshot"], original)
            self.assertFalse(result["alerts"])
            self.assertFalse(result["accepted"])
            self.assertFalse(result["reset"])
            self.assertIsNone(result["previous_summary"])
            self.assertEqual(result["session_id"], original_id)
            self.assertEqual(engine.session_id, original_id)

    def test_invalid_future_or_negative_events_do_not_create_objectives(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        result = engine.update(raw(10, events=[objective(1, -1), objective(2, 1000)]), now=10)
        self.assertEqual(result["snapshot"]["objectives"], [])
        self.assertFalse(result["alerts"])

    def test_riot_id_wins_over_a_colliding_legacy_alias(self):
        engine = Engine()
        value = raw(0)
        impostor = copy.deepcopy(value["allPlayers"][1])
        impostor["summonerName"] = "LegacyName"
        value["allPlayers"].insert(0, impostor)
        result = engine.update(value, now=0)
        self.assertEqual(result["snapshot"]["player"]["champion"], "Ahri")

    def test_unidentified_or_ambiguous_player_does_not_consume_end_event(self):
        engine = Engine()
        baseline = engine.update(raw(0), now=0)["snapshot"]
        for ambiguous in (False, True):
            value = raw(10, events=[{"EventID": 1, "EventName": "GameEnd", "EventTime": 10, "Result": "Win"}])
            if ambiguous:
                value["allPlayers"].append(copy.deepcopy(value["allPlayers"][0]))
            else:
                value["allPlayers"] = value["allPlayers"][1:]
            result = engine.update(value, now=10)
            self.assertEqual(result["snapshot"], baseline)
            self.assertFalse(result["ended"])
            self.assertIsNone(result["summary"])
            self.assertFalse(result["accepted"])

    def test_unique_legacy_name_fallback_is_supported(self):
        engine = Engine()
        value = raw(0)
        value["activePlayer"].pop("riotId")
        value["allPlayers"][0].pop("riotId")
        result = engine.update(value, now=0)
        self.assertEqual(result["snapshot"]["player"]["champion"], "Ahri")

    def test_support_has_no_farm_milestone_or_farm_summary_highlight(self):
        engine = Engine({"modules": {"vision": False}})
        engine.update(raw(0, role="UTILITY"), now=0)
        result = engine.update(raw(300, role="UTILITY"), now=30)
        self.assertEqual(result["snapshot"]["player"]["role"], "SUPPORT")
        self.assertEqual(result["alerts"][0]["kind"], "milestones")
        self.assertNotIn("tropas", result["alerts"][0]["text"])
        self.assertIn("visão", result["alerts"][0]["text"])
        self.assertTrue(all("Tropas" not in line for line in engine.make_summary()["highlights"]))

    def test_manual_role_overrides_api_role(self):
        engine = Engine({"role": "SUPPORT"})
        result = engine.update(raw(0, role="MIDDLE"), now=0)
        self.assertEqual(result["snapshot"]["player"]["role"], "SUPPORT")

    def test_vision_reminder_is_limited_to_summoners_rift(self):
        for game_mode, map_number in (("ARAM", 12), ("ARAM", 11), ("CLASSIC", 12), ("UNKNOWN", 0)):
            engine = Engine()
            start = raw(0)
            start["gameData"].update({"gameMode": game_mode, "mapNumber": map_number})
            engine.update(start, now=0)
            later = raw(180)
            later["gameData"].update({"gameMode": game_mode, "mapNumber": map_number})
            self.assertFalse(engine.update(later, now=30)["alerts"])
        engine = Engine()
        engine.update(raw(0), now=0)
        self.assertEqual(engine.update(raw(180), now=30)["alerts"][0]["kind"], "vision")

    def test_no_backlog_for_old_events_after_observation_gap(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        result = engine.update(raw(100, events=[objective(1, 20)]), now=100)
        self.assertFalse(result["alerts"])
        self.assertEqual(len(result["snapshot"]["objectives"]), 1)

    def test_end_emits_once_and_preserves_final_snapshot(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        end = {"EventID": 7, "EventName": "GameEnd", "EventTime": 600, "Result": "Win"}
        result = engine.update(raw(600, events=[end]), now=100)
        self.assertTrue(result["ended"])
        self.assertTrue(result["summary"]["completed"])
        self.assertEqual(result["summary"]["result"], "win")
        repeated = engine.update(raw(601, events=[end]), now=120)
        self.assertTrue(repeated["accepted"])
        self.assertFalse(repeated["reset"])
        self.assertFalse(repeated["ended"])
        self.assertIsNone(repeated["summary"])
        self.assertEqual(repeated["snapshot"], result["snapshot"])

    def test_startup_with_game_end_is_accepted_then_frozen(self):
        engine = Engine()
        end = {"EventID": 7, "EventName": "GameEnd", "EventTime": 600, "Result": "Win"}
        first = engine.update(raw(600, events=[end]), now=0)
        self.assertTrue(first["accepted"])
        self.assertTrue(first["ended"])
        self.assertFalse(first["reset"])
        self.assertTrue(engine.update(raw(601, events=[end]), now=30)["accepted"])
        rejected = engine.update({}, now=40)
        self.assertFalse(rejected["accepted"])
        self.assertEqual(rejected["snapshot"], first["snapshot"])

    def test_new_session_returns_completed_previous_record_without_losing_result(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        end = {"EventID": 7, "EventName": "GameEnd", "EventTime": 600, "Result": "Lose"}
        final = engine.update(raw(600, events=[end]), now=100)["summary"]
        following = engine.update(raw(0, champion="Jinx"), now=120)
        self.assertTrue(following["reset"])
        self.assertEqual(following["previous_summary"], final)
        self.assertTrue(following["previous_summary"]["completed"])
        self.assertEqual(following["previous_summary"]["result"], "loss")
        self.assertNotEqual(following["session_id"], final["id"])

    def test_missing_game_end_result_stays_unknown(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        result = engine.update(raw(100, events=[{"EventID": 1, "EventName": "GameEnd", "EventTime": 100}]), now=30)
        self.assertTrue(result["summary"]["completed"])
        self.assertEqual(result["summary"]["result"], "unknown")

    def test_summary_cannot_claim_completion_without_game_end(self):
        engine = Engine()
        self.assertIsNone(engine.make_summary())
        engine.update(raw(100), now=0)
        first = engine.make_summary(completed=True)
        second = engine.make_summary(completed=False)
        self.assertFalse(first["completed"])
        self.assertEqual(first["result"], "unknown")
        self.assertEqual(first["id"], second["id"])
        self.assertEqual(first["created_at"], second["created_at"])
        self.assertIn("incompleta", first["highlights"][0])

    def test_enemy_account_names_never_appear_and_champions_remain_out_of_summary(self):
        engine = Engine()
        engine.update(raw(0), now=0)
        result = engine.update(raw(10, events=[objective(1, 10)]), now=10)
        summary = engine.make_summary()
        encoded = json.dumps({"update": result, "summary": summary})
        self.assertNotIn("OpponentSecret", encoded)
        self.assertNotIn("OpponentLegacy", encoded)
        self.assertIn("Lux", json.dumps(result["snapshot"]))
        self.assertNotIn("Lux", json.dumps(summary))

    def test_mutating_return_value_cannot_change_engine_state(self):
        engine = Engine()
        output = engine.update(raw(0), now=0)
        output["snapshot"]["player"]["kills"] = 999
        self.assertEqual(engine.make_summary()["kills"], 3)
        self.assertEqual(DEFAULT_SETTINGS["modules"]["gold"], True)

    def test_samples_and_events_are_bounded(self):
        engine = Engine({"paused": True})
        engine.update(raw(0), now=0)
        for i in range(1, 280):
            engine.update(raw(i * 10, events=[objective(i, i * 10)]), now=i * 10)
        self.assertLessEqual(len(engine.snapshot["samples"]), 240)
        self.assertLessEqual(len(engine.snapshot["events"]), 100)
        self.assertLessEqual(len(engine.snapshot["objectives"]), 40)


class FocusedProfileTests(unittest.TestCase):
    def farm_reading(self, at, cs, role="JUNGLE"):
        value = raw(at, role=role)
        if cs is None:
            value["allPlayers"][0]["scores"].pop("creepScore")
        else:
            value["allPlayers"][0]["scores"]["creepScore"] = cs
        return value

    def focused_engine(self, **settings):
        return Engine({"coach_profile": "focused", "modules": {"vision": False}, **settings})

    def test_profile_is_opt_in_and_does_not_change_channel_or_module_defaults(self):
        self.assertEqual(DEFAULT_SETTINGS["coach_profile"], "custom")
        self.assertEqual(DEFAULT_SETTINGS["overlay_duration"], 6)
        self.assertEqual(DEFAULT_SETTINGS["role"], "AUTO")
        focused = self.focused_engine()
        self.assertTrue(focused.settings["notification_enabled"])
        self.assertFalse(focused.settings["voice_enabled"])
        self.assertFalse(focused.settings["overlay_enabled"])
        self.assertTrue(focused.settings["modules"]["health"])
        self.assertTrue(focused.settings["modules"]["gold"])
        for invalid in ("jungle", "unknown", None, []):
            with self.subTest(profile=invalid):
                self.assertEqual(Engine({"coach_profile": invalid}).settings["coach_profile"], "custom")
        self.assertEqual(Engine({"overlay_duration": 1}).settings["overlay_duration"], 2)
        self.assertEqual(Engine({"overlay_duration": 30}).settings["overlay_duration"], 8)

    def test_structure_events_remain_recorded_without_focused_alerts(self):
        engine = self.focused_engine()
        engine.update(raw(100), now=100)
        events = []
        for identifier, name in enumerate(("TurretKilled", "InhibKilled"), 1):
            at = 100 + identifier * 20
            events.append(objective(identifier, at, event_name=name))
            output = engine.update(raw(at, events=events), now=at)
            self.assertFalse(output["alerts"])
        self.assertEqual(len(output["snapshot"]["objectives"]), 2)
        self.assertEqual([event["title"] for event in output["snapshot"]["events"]],
                         ["Torre destruída", "Inibidor destruído"])

    def test_custom_profile_keeps_structure_alerts_and_original_content(self):
        engine = Engine()
        engine.update(raw(100), now=100)
        output = engine.update(raw(120, events=[objective(1, 120, event_name="TurretKilled")]), now=120)
        self.assertEqual(output["alerts"][0]["title"], "Torre destruída")
        self.assertEqual(output["alerts"][0]["text"], "A equipe adversária registrou o objetivo.")

    def test_neutral_alerts_use_event_clock_and_only_known_team_information(self):
        names = ("DragonKill", "BaronKill", "HeraldKill", "HordeKill", "VoidGrubKill", "AtakhanKill")
        teams = (("LegacyName", "Sua equipe"), ("OpponentLegacy", "Equipe adversária"),
                 ("Unidentified", "Equipe não identificada"))
        for name in names:
            for killer, expected in teams:
                with self.subTest(objective=name, killer=killer):
                    engine = self.focused_engine()
                    engine.update(raw(100), now=100)
                    event = objective(1, 125, killer=killer, event_name=name)
                    output = engine.update(raw(129, events=[event]), now=129)
                    self.assertEqual(output["alerts"][0]["kind"], "objectives")
                    self.assertEqual(output["alerts"][0]["text"], expected + " · 2:05.")

    def test_focused_objectives_keep_baseline_dedup_and_module_controls(self):
        engine = self.focused_engine(modules={"objectives": False, "vision": False})
        events = [objective(1, 90)]
        self.assertFalse(engine.update(raw(100, events=events), now=100)["alerts"])
        events.append(objective(2, 110))
        self.assertFalse(engine.update(raw(110, events=events), now=110)["alerts"])
        engine.configure({"modules": {"objectives": True}})
        self.assertFalse(engine.update(raw(120, events=events), now=120)["alerts"])
        events.append(objective(3, 140))
        self.assertEqual(len(engine.update(raw(140, events=events), now=140)["alerts"]), 1)
        repeated = engine.update(raw(160, events=events), now=160)
        self.assertFalse(repeated["alerts"])
        self.assertEqual(len(repeated["snapshot"]["objectives"]), 3)

    def test_rhythm_uses_recent_farm_instead_of_lifetime_average(self):
        engine = self.focused_engine()
        for at in range(0, 601, 10):
            cs = at // 2 if at <= 300 else 150 + (at - 300) // 10
            output = engine.update(self.farm_reading(at, cs), now=at)
        self.assertEqual(output["snapshot"]["player"]["cs_per_min"], 18.0)
        self.assertEqual(output["snapshot"]["samples"][-1]["cs"], 180)
        self.assertEqual(output["alerts"][0]["title"], "Ritmo da selva · 10 min")
        self.assertEqual(output["alerts"][0]["text"], "Últimos 5:00 observados: +30 CS · 6,0 CS/min.")

    def test_adc_uses_api_role_and_farm_title_without_jungle_label(self):
        engine = self.focused_engine()
        for at in range(0, 301, 10):
            output = engine.update(self.farm_reading(at, at // 10, role="BOTTOM"), now=at)
        self.assertEqual(engine.settings["role"], "AUTO")
        self.assertEqual(output["snapshot"]["player"]["role"], "ADC")
        self.assertEqual(output["alerts"][0]["title"], "Ritmo de farm · 5 min")
        self.assertNotIn("selva", output["alerts"][0]["text"])

    def test_recent_window_requires_coverage_and_reports_actual_observed_span(self):
        for start, sufficient in ((60, True), (70, False), (250, False)):
            with self.subTest(attached_at=start):
                engine = self.focused_engine()
                for at in range(start, 301, 10):
                    output = engine.update(self.farm_reading(at, (at - start) // 10), now=at)
                text = output["alerts"][0]["text"]
                if sufficient:
                    self.assertEqual(text, "Últimos 4:00 observados: +24 CS · 6,0 CS/min.")
                else:
                    self.assertIn("Amostra insuficiente", text)
                    self.assertNotIn("CS/min", text)

    def test_missing_current_cs_does_not_turn_a_stale_counter_into_recent_rhythm(self):
        engine = self.focused_engine()
        for at in range(0, 300, 10):
            engine.update(self.farm_reading(at, at // 10), now=at)
        output = engine.update(self.farm_reading(300, None), now=300)
        self.assertEqual(output["snapshot"]["player"]["cs"], 29)
        self.assertIsNone(output["snapshot"]["samples"][-1]["cs"])
        self.assertIn("Amostra insuficiente", output["alerts"][0]["text"])

    def test_counter_decrease_invalidates_rhythm_across_that_window(self):
        engine = self.focused_engine()
        for at in range(0, 301, 10):
            cs = at // 10 if at < 150 else at // 10 - 14
            output = engine.update(self.farm_reading(at, cs), now=at)
        self.assertIn("Amostra insuficiente", output["alerts"][0]["text"])
        self.assertNotIn("CS/min", output["alerts"][0]["text"])

    def test_unsampled_counter_decrease_invalidates_rhythm_until_window_recovers(self):
        engine = self.focused_engine()
        milestone = None
        for at in range(0, 601, 5):
            cs = 0 if at == 155 else 80 + at // 10
            output = engine.update(self.farm_reading(at, cs), now=at)
            if at == 300:
                milestone = output
        self.assertNotIn(155, [sample["time"] for sample in milestone["snapshot"]["samples"]])
        self.assertIn("Amostra insuficiente", milestone["alerts"][0]["text"])
        self.assertEqual(output["alerts"][0]["text"], "Últimos 5:00 observados: +30 CS · 6,0 CS/min.")

    def test_only_focused_objective_can_bypass_gap_after_a_milestone(self):
        for profile in ("focused", "custom"):
            with self.subTest(profile=profile):
                engine = Engine({"coach_profile": profile,
                                 "modules": {"health": False, "gold": False, "vision": False}})
                for at in range(0, 301, 10):
                    output = engine.update(self.farm_reading(at, at // 10, role="BOTTOM"), now=at)
                self.assertEqual(output["alerts"][0]["kind"], "milestones")
                event = objective(1, 305)
                later = engine.update(raw(305, events=[event], role="BOTTOM"), now=305)
                self.assertEqual([alert["kind"] for alert in later["alerts"]],
                                 ["objectives"] if profile == "focused" else [])
                repeated = engine.update(raw(325, events=[event], role="BOTTOM"), now=325)
                self.assertFalse(repeated["alerts"])
                self.assertEqual(len(repeated["snapshot"]["objectives"]), 1)

    def test_objective_cooldown_still_consumes_objectives_without_backlog(self):
        engine = self.focused_engine()
        engine.update(raw(0), now=0)
        events = [objective(1, 100)]
        self.assertEqual(engine.update(raw(100, events=events), now=100)["alerts"][0]["kind"], "objectives")
        events.append(objective(2, 105))
        self.assertFalse(engine.update(raw(105, events=events), now=105)["alerts"])
        self.assertFalse(engine.update(raw(125, events=events), now=125)["alerts"])
        events.append(objective(3, 126))
        self.assertEqual(engine.update(raw(126, events=events), now=126)["alerts"][0]["kind"], "objectives")

    def test_objective_gap_exception_does_not_release_higher_priority_health_alert(self):
        engine = self.focused_engine()
        engine.update(raw(0), now=0)
        milestone = engine.update(raw(300), now=300)
        self.assertEqual(milestone["alerts"][0]["kind"], "milestones")
        event = objective(1, 305)
        output = engine.update(raw(305, health=20, events=[event]), now=305)
        self.assertEqual([alert["kind"] for alert in output["alerts"]], ["objectives"])
        self.assertFalse(engine.update(raw(325, health=20, events=[event]), now=325)["alerts"])

    def test_pause_and_settings_rebase_preserve_objective_cooldown_and_consumption(self):
        engine = self.focused_engine()
        engine.update(raw(0), now=0)
        events = [objective(1, 100)]
        self.assertTrue(engine.update(raw(100, events=events), now=100)["alerts"])
        engine.configure({"gold_threshold": 2000})
        events.append(objective(2, 105))
        self.assertFalse(engine.update(raw(105, events=events), now=105)["alerts"])
        engine.configure({"paused": True})
        events.append(objective(3, 110))
        self.assertFalse(engine.update(raw(110, events=events), now=110)["alerts"])
        engine.configure({"paused": False})
        self.assertFalse(engine.update(raw(125, events=events), now=125)["alerts"])
        events.append(objective(4, 130))
        self.assertEqual(engine.update(raw(130, events=events), now=130)["alerts"][0]["kind"], "objectives")

    def test_session_reset_does_not_keep_previous_cs_regression(self):
        engine = self.focused_engine()
        engine.update(self.farm_reading(100, 100), now=100)
        engine.update(self.farm_reading(110, 0), now=110)
        for at in range(0, 301, 10):
            value = self.farm_reading(at, at // 10)
            value["allPlayers"][0]["championName"] = "Ashe"
            output = engine.update(value, now=120 + at)
        self.assertEqual(output["alerts"][0]["text"], "Últimos 5:00 observados: +30 CS · 6,0 CS/min.")

    def test_support_still_uses_vision_without_farm_in_focused_profile(self):
        engine = self.focused_engine()
        engine.update(self.farm_reading(0, 0, role="UTILITY"), now=0)
        output = engine.update(self.farm_reading(300, 100, role="UTILITY"), now=300)
        self.assertEqual(output["snapshot"]["player"]["role"], "SUPPORT")
        self.assertIn("visão", output["alerts"][0]["text"])
        self.assertNotIn("CS", output["alerts"][0]["text"])
        self.assertNotIn("farm", output["alerts"][0]["title"])

    def test_disabled_rhythm_is_consumed_without_replay_when_reenabled(self):
        engine = self.focused_engine(modules={"vision": False, "milestones": False})
        for at in range(0, 301, 10):
            output = engine.update(self.farm_reading(at, at // 10), now=at)
        self.assertFalse(output["alerts"])
        engine.configure({"modules": {"milestones": True}})
        self.assertFalse(engine.update(self.farm_reading(301, 30), now=301)["alerts"])


class OpponentComparisonTests(unittest.TestCase):
    def reading(self, at=0, own_role="BOTTOM", enemy_role="BOTTOM"):
        value = raw(at, role=own_role)
        enemy = value["allPlayers"][1]
        enemy.update(championName="Lucian", position=enemy_role, level=9)
        enemy["scores"] = {"kills": 4, "deaths": 1, "assists": 3, "creepScore": 70, "wardScore": 2}
        return value

    def test_unique_opposite_team_role_works_independently_of_roster_order(self):
        value = self.reading(600)
        own, enemy = value["allPlayers"]
        ally = copy.deepcopy(own)
        ally.update(riotId="Ally#BR1", summonerName="AllyLegacy")
        value["allPlayers"] = [ally, enemy, own]
        output = Engine().update(value, now=0)
        matchup = output["snapshot"]["lane_opponent"]
        self.assertFalse(output["alerts"])
        self.assertEqual(len(output["snapshot"]["enemies"]), 1)
        self.assertEqual(matchup["status"], "available")
        self.assertEqual(matchup["own"]["role"], "ADC")
        self.assertEqual(matchup["own"]["cs_per_min"], 8)
        self.assertEqual(matchup["opponent"]["champion"], "Lucian")
        self.assertEqual(matchup["opponent"]["kills"], 4)
        self.assertEqual(matchup["comparison"], {"cs_delta": 10, "level_delta": -1, "ward_score_delta": 5})
        self.assertEqual(comparison_brief(matchup), "Vs Lucian: CS +10 · Nv −1.")

    def test_absence_and_ambiguous_positions_never_choose_a_player_by_order(self):
        for status in ("unknown_role", "unknown_team", "unsupported_map", "no_opponent", "ambiguous"):
            with self.subTest(status=status):
                value = self.reading(100)
                if status == "unknown_role":
                    value["allPlayers"][0].pop("position")
                elif status == "unknown_team":
                    value["allPlayers"][0].pop("team")
                elif status == "unsupported_map":
                    value["gameData"].update(gameMode="ARAM", mapNumber=12)
                elif status == "no_opponent":
                    value["allPlayers"][1]["position"] = "MIDDLE"
                else:
                    duplicate = copy.deepcopy(value["allPlayers"][1])
                    duplicate.update(riotId="Another#BR1", summonerName="Another", championName="Jinx")
                    value["allPlayers"].append(duplicate)
                matchup = Engine().update(value, now=0)["snapshot"]["lane_opponent"]
                self.assertEqual(matchup["status"], status)
                self.assertTrue(matchup["reason"])
                self.assertIn("own", matchup)
                self.assertIsNone(matchup["opponent"])
                self.assertTrue(all(delta is None for delta in matchup["comparison"].values()))
                self.assertEqual(comparison_brief(matchup), "")

    def test_enemy_limit_does_not_hide_an_ambiguous_role_outside_the_first_five(self):
        value = self.reading(100)
        own, first = value["allPlayers"]
        enemies = [first]
        for index in range(1, 7):
            enemy = copy.deepcopy(first)
            enemy.update(riotId=f"Enemy{index}#BR1", summonerName=f"Enemy{index}",
                         position="BOTTOM" if index == 6 else "MIDDLE")
            enemies.append(enemy)
        value["allPlayers"] = [own] + enemies
        snapshot = Engine().update(value, now=0)["snapshot"]
        self.assertEqual(len(snapshot["enemies"]), 5)
        self.assertEqual(snapshot["lane_opponent"]["status"], "ambiguous")

    def test_manual_role_overrides_api_position_for_matching(self):
        value = self.reading(100, enemy_role="JUNGLE")
        matchup = Engine({"role": "JUNGLE"}).update(value, now=0)["snapshot"]["lane_opponent"]
        self.assertEqual(matchup["status"], "available")
        self.assertEqual(matchup["own"]["role"], "JUNGLE")
        self.assertEqual(matchup["opponent"]["role"], "JUNGLE")

    def test_missing_own_metrics_do_not_reuse_general_snapshot_fallbacks(self):
        engine = Engine()
        engine.update(self.reading(100), now=0)
        value = self.reading(110)
        value["activePlayer"].pop("level")
        value["allPlayers"][0].pop("level")
        value["allPlayers"][0].pop("scores")
        snapshot = engine.update(value, now=10)["snapshot"]
        self.assertEqual(snapshot["player"]["cs"], 80)
        self.assertEqual(snapshot["player"]["level"], 8)
        self.assertIsNone(snapshot["lane_opponent"]["own"]["kills"])
        self.assertIsNone(snapshot["lane_opponent"]["own"]["cs"])
        self.assertTrue(all(delta is None for delta in snapshot["lane_opponent"]["comparison"].values()))

    def test_missing_current_role_or_team_does_not_reuse_previous_matching(self):
        for field, status in (("position", "unknown_role"), ("team", "unknown_team")):
            with self.subTest(field=field):
                engine = Engine()
                engine.update(self.reading(100), now=0)
                value = self.reading(110)
                value["allPlayers"][0].pop(field)
                matchup = engine.update(value, now=10)["snapshot"]["lane_opponent"]
                self.assertEqual(matchup["status"], status)
                self.assertIsNone(matchup["opponent"])

    def test_invalid_enemy_metrics_are_unknown_and_valid_zero_is_preserved(self):
        engine = Engine()
        engine.update(self.reading(100), now=0)
        for invalid in (None, True, "90", float("nan"), float("inf"), -1):
            with self.subTest(value=invalid):
                value = self.reading(110)
                enemy = value["allPlayers"][1]
                enemy["level"] = invalid
                enemy["scores"].update(creepScore=invalid, wardScore=invalid)
                matchup = engine.update(value, now=10)["snapshot"]["lane_opponent"]
                self.assertIsNone(matchup["opponent"]["cs_per_min"])
                self.assertTrue(all(delta is None for delta in matchup["comparison"].values()))
        value = self.reading(120)
        value["allPlayers"][1]["scores"].update(creepScore=0, kills=0, wardScore=0)
        opponent = engine.update(value, now=20)["snapshot"]["lane_opponent"]["opponent"]
        self.assertEqual(opponent["cs"], 0)
        self.assertEqual(opponent["kills"], 0)
        self.assertEqual(opponent["ward_score"], 0)

    def test_views_bound_items_and_sanitize_labels_without_copying_private_fields(self):
        value = self.reading(100)
        enemy = value["allPlayers"][1]
        enemy["championName"] = "Lucian\u202e\n"
        enemy["items"] = [{"itemID": 1000 + index, "displayName": "<Item>\u202e\n" + "á" * 100,
                           "count": 1, "slot": index, "price": 999, "owner": "OpponentSecret#BR1"}
                          for index in range(10)]
        enemy["bounty"] = 900
        output = Engine().update(value, now=0)
        opponent = output["snapshot"]["lane_opponent"]["opponent"]
        self.assertEqual(opponent["champion"], "Lucian")
        self.assertEqual(len(opponent["items"]), 7)
        for item in opponent["items"]:
            self.assertEqual(set(item), {"id", "name", "count", "slot"})
            self.assertLessEqual(len(item["name"]), 80)
            self.assertNotIn("\u202e", item["name"])
            self.assertNotIn("\n", item["name"])
        encoded = json.dumps(output)
        for private in ("OpponentSecret", "OpponentLegacy", '"price"', '"bounty"'):
            self.assertNotIn(private, encoded)
        self.assertEqual(comparison_brief(output["snapshot"]["lane_opponent"]), "Vs Lucian: CS +10 · Nv −1.")

    def test_comparison_flag_only_appends_to_existing_markers_in_both_profiles(self):
        self.assertFalse(DEFAULT_SETTINGS["opponent_comparison_enabled"])
        for profile in ("custom", "focused"):
            texts = {}
            for enabled in (False, True):
                with self.subTest(profile=profile, enabled=enabled):
                    engine = Engine({"coach_profile": profile, "opponent_comparison_enabled": enabled,
                                     "modules": {"vision": False}})
                    self.assertFalse(engine.update(self.reading(0), now=0)["alerts"])
                    output = engine.update(self.reading(300), now=300)
                    self.assertEqual(len(output["alerts"]), 1)
                    self.assertEqual(output["alerts"][0]["kind"], "milestones")
                    texts[enabled] = output["alerts"][0]["text"]
            self.assertEqual(texts[True], texts[False] + " Vs Lucian: CS +10 · Nv −1.")

    def test_toggle_and_midgame_attach_do_not_emit_extra_or_fabricated_recent_rhythm(self):
        engine = Engine({"coach_profile": "focused", "modules": {"vision": False}})
        self.assertFalse(engine.update(self.reading(550), now=0)["alerts"])
        engine.configure({"opponent_comparison_enabled": True})
        self.assertFalse(engine.update(self.reading(551), now=1)["alerts"])
        output = engine.update(self.reading(600), now=50)
        self.assertEqual(len(output["alerts"]), 1)
        self.assertIn("Amostra insuficiente", output["alerts"][0]["text"])
        self.assertTrue(output["alerts"][0]["text"].endswith("Vs Lucian: CS +10 · Nv −1."))
        engine.configure({"modules": {"milestones": False}})
        self.assertFalse(engine.update(self.reading(900), now=350)["alerts"])

    def test_support_compares_vision_instead_of_farm_and_ties_are_explicit(self):
        engine = Engine({"coach_profile": "focused", "opponent_comparison_enabled": True,
                         "modules": {"vision": False}})
        engine.update(self.reading(0, "UTILITY", "UTILITY"), now=0)
        value = self.reading(300, "UTILITY", "UTILITY")
        value["allPlayers"][1]["level"] = 8
        output = engine.update(value, now=300)
        text = output["alerts"][0]["text"]
        self.assertIn("pontuação de visão", text)
        self.assertNotIn("CS", text)
        self.assertTrue(text.endswith("Vs Lucian: Visão +5 · Nv igual."))
        normal = self.reading(100)
        normal["allPlayers"][1]["scores"]["creepScore"] = 80
        normal["allPlayers"][1]["level"] = 8
        matchup = Engine().update(normal, now=0)["snapshot"]["lane_opponent"]
        self.assertEqual(comparison_brief(matchup), "Vs Lucian: CS igual · Nv igual.")

    def test_support_vision_rounding_is_only_applied_to_display_text(self):
        value = self.reading(100, "UTILITY", "UTILITY")
        value["allPlayers"][0]["scores"]["wardScore"] = 5.1237
        value["allPlayers"][1]["scores"]["wardScore"] = 14.6416
        matchup = Engine().update(value, now=0)["snapshot"]["lane_opponent"]
        self.assertAlmostEqual(matchup["comparison"]["ward_score_delta"], -9.5179)
        self.assertEqual(comparison_brief(matchup), "Vs Lucian: Visão −9,5 · Nv −1.")
        self.assertAlmostEqual(matchup["comparison"]["ward_score_delta"], -9.5179)

    def test_unavailable_comparison_preserves_original_marker_and_brief_omits_missing_metrics(self):
        texts = []
        for enabled in (False, True):
            engine = Engine({"opponent_comparison_enabled": enabled, "modules": {"vision": False}})
            engine.update(self.reading(0, enemy_role=""), now=0)
            output = engine.update(self.reading(300, enemy_role=""), now=300)
            texts.append(output["alerts"][0]["text"])
        self.assertEqual(texts[0], texts[1])
        matchup = Engine().update(self.reading(100), now=0)["snapshot"]["lane_opponent"]
        matchup["comparison"]["cs_delta"] = None
        self.assertEqual(comparison_brief(matchup), "Vs Lucian: Nv −1.")
        matchup["comparison"]["level_delta"] = None
        self.assertEqual(comparison_brief(matchup), "")
        self.assertEqual(comparison_brief(None), "")

    def test_enemy_data_never_enters_summary_samples_or_events_and_reset_clears_views(self):
        engine = Engine({"opponent_comparison_enabled": True, "modules": {"vision": False}})
        engine.update(self.reading(0), now=0)
        output = engine.update(self.reading(300), now=300)
        self.assertIn("Lucian", output["alerts"][0]["text"])
        summary = engine.make_summary()
        for data in (summary, output["snapshot"]["samples"], output["snapshot"]["events"]):
            encoded = json.dumps(data)
            for forbidden in ("Lucian", "OpponentSecret", "OpponentLegacy", '"enemies"', '"lane_opponent"'):
                self.assertNotIn(forbidden, encoded)
        following = raw(0, champion="Ashe")
        following["allPlayers"] = following["allPlayers"][:1]
        reset = engine.update(following, now=301)
        self.assertTrue(reset["reset"])
        self.assertEqual(reset["snapshot"]["enemies"], [])
        self.assertEqual(reset["snapshot"]["lane_opponent"]["status"], "no_opponent")
        self.assertNotIn("Lucian", json.dumps(reset["previous_summary"]))


class TeamPlayerAnalysisTests(unittest.TestCase):
    def reading(self, at=600):
        value = raw(at)
        own = value["allPlayers"][0]
        players = [own]
        champions = ("Garen", "Vi", "Jinx", "Leona", "Lux", "Darius", "Lee Sin", "Caitlyn", "Nami")
        roles = ("TOP", "JUNGLE", "BOTTOM", "UTILITY", "MIDDLE", "TOP", "JUNGLE", "BOTTOM", "UTILITY")
        for index, (champion, role, kills) in enumerate(zip(champions, roles, (2, 1, 4, 0, 2, 1, 4, 3, 0)), 1):
            players.append({
                "riotId": f"PrivatePlayer{index}#BR1", "summonerName": f"PrivateLegacy{index}",
                "puuid": f"private-puuid-{index}", "team": "ORDER" if index < 5 else "CHAOS",
                "championName": champion, "position": role, "level": 8,
                "scores": {"kills": kills, "deaths": 2, "assists": 1, "creepScore": 70, "wardScore": 5},
                "items": [{"itemID": 1055, "displayName": "Lâmina de Doran", "count": 1, "slot": 0}],
            })
        own["puuid"] = "private-own-puuid"
        value["allPlayers"] = players
        return value

    def test_allies_and_enemies_follow_own_team_in_either_roster_order(self):
        for reverse, own_team in ((False, "ORDER"), (True, "ORDER"), (False, "CHAOS"), (True, "CHAOS")):
            with self.subTest(reverse=reverse, team=own_team):
                value = self.reading()
                if own_team == "CHAOS":
                    for player in value["allPlayers"]:
                        player["team"] = "CHAOS" if player["team"] == "ORDER" else "ORDER"
                if reverse:
                    value["allPlayers"].reverse()
                snapshot = Engine().update(value, now=0)["snapshot"]
                self.assertEqual(len(snapshot["allies"]), 5)
                self.assertEqual(len(snapshot["enemies"]), 5)
                self.assertEqual(snapshot["allies"][0]["champion"], "Ahri")
                self.assertEqual([player["self"] for player in snapshot["allies"]], [True, False, False, False, False])
                self.assertEqual({p["champion"] for p in snapshot["allies"]}, {"Ahri", "Garen", "Vi", "Jinx", "Leona"})
                self.assertEqual({p["champion"] for p in snapshot["enemies"]}, {"Lux", "Darius", "Lee Sin", "Caitlyn", "Nami"})
                self.assertEqual(snapshot["team_kills"], 10)
                self.assertEqual(snapshot["enemy_kills"], 10)
                self.assertEqual(snapshot["lane_opponent"]["opponent"]["champion"], "Lux")

    def test_self_uses_unique_identity_even_with_same_champion_or_colliding_legacy_alias(self):
        value = self.reading()
        own, ally = value["allPlayers"][:2]
        ally.update(championName=own["championName"], summonerName=own["summonerName"])
        value["allPlayers"] = value["allPlayers"][1:] + [own]
        snapshot = Engine({"role": "JUNGLE"}).update(value, now=0)["snapshot"]
        self.assertEqual(snapshot["allies"][0]["kills"], 3)
        self.assertEqual(snapshot["allies"][0]["role"], "JUNGLE")
        self.assertEqual(snapshot["allies"][1]["champion"], "Ahri")
        self.assertEqual(snapshot["allies"][1]["role"], "TOP")
        self.assertFalse(snapshot["allies"][1]["self"])

    def test_ambiguous_self_does_not_replace_roster_or_accept_payload(self):
        engine = Engine()
        baseline = engine.update(self.reading(), now=0)["snapshot"]
        value = self.reading(610)
        value["allPlayers"].append(copy.deepcopy(value["allPlayers"][0]))
        result = engine.update(value, now=10)
        self.assertFalse(result["accepted"])
        self.assertEqual(result["snapshot"], baseline)
        self.assertEqual(sum(player["self"] for player in result["snapshot"]["allies"]), 1)

    def test_unknown_team_keeps_only_self_and_does_not_guess_relations_or_denominators(self):
        for unknown in (None, "", "NEUTRAL"):
            with self.subTest(team=unknown):
                value = self.reading()
                value["allPlayers"][0]["team"] = unknown
                value["allPlayers"][1]["team"] = unknown
                snapshot = Engine().update(value, now=0)["snapshot"]
                self.assertEqual(len(snapshot["allies"]), 1)
                self.assertTrue(snapshot["allies"][0]["self"])
                self.assertEqual(snapshot["enemies"], [])
                self.assertIsNone(snapshot["team_kills"])
                self.assertIsNone(snapshot["enemy_kills"])
                self.assertIsNone(snapshot["allies"][0]["kill_participation"])

    def test_roster_limits_keep_self_even_when_own_player_is_last(self):
        value = self.reading()
        own = value["allPlayers"].pop(0)
        extra = copy.deepcopy(value["allPlayers"][0])
        extra.update(riotId="ExtraAlly#BR1", summonerName="ExtraAlly")
        value["allPlayers"] += [extra, own]
        snapshot = Engine().update(value, now=0)["snapshot"]
        self.assertEqual(len(snapshot["allies"]), 5)
        self.assertTrue(snapshot["allies"][0]["self"])
        self.assertEqual(snapshot["allies"][0]["champion"], "Ahri")
        self.assertIsNone(snapshot["team_kills"])
        self.assertTrue(all(player["kill_participation"] is None for player in snapshot["allies"]))

    def test_participation_and_kda_are_factual_and_shared_with_lane_views(self):
        snapshot = Engine().update(self.reading(), now=0)["snapshot"]
        own = snapshot["allies"][0]
        self.assertEqual(own["kill_participation"], 70)
        self.assertEqual(own["kda_ratio"], 3.5)
        self.assertIsNone(own["kda_label"])
        self.assertEqual(snapshot["enemies"][0]["kill_participation"], 30)
        for key in ("kill_participation", "kda_ratio", "kda_label"):
            self.assertEqual(own[key], snapshot["lane_opponent"]["own"][key])
            self.assertEqual(snapshot["enemies"][0][key], snapshot["lane_opponent"]["opponent"][key])

    def test_kill_participation_uses_full_valid_team_and_never_reuses_missing_counters(self):
        engine = Engine()
        engine.update(self.reading(), now=0)
        value = self.reading(610)
        value["allPlayers"][1]["scores"].pop("kills")
        snapshot = engine.update(value, now=10)["snapshot"]
        self.assertIsNone(snapshot["team_kills"])
        self.assertTrue(all(player["kill_participation"] is None for player in snapshot["allies"]))
        self.assertEqual(snapshot["enemy_kills"], 10)
        self.assertEqual(snapshot["enemies"][0]["kill_participation"], 30)
        value["allPlayers"][0].pop("scores")
        snapshot = engine.update(value, now=11)["snapshot"]
        self.assertEqual(snapshot["player"]["kills"], 3)
        for key in ("kills", "deaths", "assists", "kill_participation", "kda_ratio", "kda_label"):
            self.assertIsNone(snapshot["allies"][0][key])

    def test_invalid_kda_counters_do_not_create_ratios_labels_or_partial_team_totals(self):
        for invalid in (None, True, "2", float("nan"), float("inf"), -1, 2.5, 2_147_483_648):
            for key in ("kills", "deaths", "assists"):
                with self.subTest(value=invalid, field=key):
                    value = self.reading()
                    value["allPlayers"][0]["scores"][key] = invalid
                    snapshot = Engine().update(value, now=0)["snapshot"]
                    player = snapshot["allies"][0]
                    self.assertIsNone(player[key])
                    self.assertIsNone(player["kda_ratio"])
                    self.assertIsNone(player["kda_label"])
                    if key in ("kills", "assists"):
                        self.assertIsNone(player["kill_participation"])
                    if key == "kills":
                        self.assertIsNone(snapshot["team_kills"])

    def test_unassigned_player_and_oversized_remote_counter_cannot_fabricate_team_statistics(self):
        for field, invalid in (("team", "UNKNOWN"), ("kills", 10 ** 400), ("entry", None)):
            with self.subTest(field=field):
                value = self.reading()
                ally = value["allPlayers"][1]
                if field == "team":
                    ally[field] = invalid
                elif field == "kills":
                    ally["scores"][field] = invalid
                else:
                    value["allPlayers"].append(invalid)
                snapshot = Engine().update(value, now=0)["snapshot"]
                self.assertIsNone(snapshot["team_kills"])
                self.assertTrue(all(player["kill_participation"] is None for player in snapshot["allies"]))
                if field == "team":
                    self.assertEqual(len(snapshot["allies"]), 4)
                    self.assertEqual(len(snapshot["enemies"]), 5)
                if field in ("team", "entry"):
                    self.assertIsNone(snapshot["enemy_kills"])

    def test_zero_deaths_has_explicit_label_and_zero_team_kills_has_no_percentage(self):
        value = self.reading()
        value["allPlayers"][0]["scores"]["deaths"] = 0
        own = Engine().update(value, now=0)["snapshot"]["allies"][0]
        self.assertIsNone(own["kda_ratio"])
        self.assertEqual(own["kda_label"], "Sem mortes")
        self.assertEqual(own["kill_participation"], 70)
        for player in value["allPlayers"]:
            player["scores"].update(kills=0, assists=0)
        snapshot = Engine().update(value, now=0)["snapshot"]
        self.assertEqual(snapshot["team_kills"], 0)
        self.assertEqual(snapshot["enemy_kills"], 0)
        self.assertTrue(all(player["kill_participation"] is None for player in snapshot["allies"] + snapshot["enemies"]))
        self.assertEqual(snapshot["enemies"][0]["kda_ratio"], 0)

    def test_inconsistent_participation_is_unknown_instead_of_over_one_hundred_percent(self):
        value = self.reading()
        value["allPlayers"][0]["scores"]["assists"] = 20
        own = Engine().update(value, now=0)["snapshot"]["allies"][0]
        self.assertIsNone(own["kill_participation"])
        self.assertEqual(own["kda_ratio"], 11.5)

    def test_rosters_are_ephemeral_anonymous_and_do_not_enter_completed_or_previous_summaries(self):
        engine = Engine()
        value = self.reading()
        value["events"]["Events"] = [{"EventID": 1, "EventName": "GameEnd", "EventTime": 600, "Result": "Win"}]
        output = engine.update(value, now=0)
        views = json.dumps(output["snapshot"]["allies"] + output["snapshot"]["enemies"])
        for forbidden in ("PrivatePlayer", "PrivateLegacy", "puuid", "riotId", "summonerName", "Rafael#BR1", "LegacyName"):
            self.assertNotIn(forbidden, views)
        output["snapshot"]["allies"][0]["items"].append({"id": 9999})
        self.assertNotIn(9999, [item["id"] for item in engine.snapshot["allies"][0]["items"]])
        previous = engine.update(raw(0, champion="Ashe"), now=10)["previous_summary"]
        for data in (output["summary"], previous, output["snapshot"]["samples"], output["snapshot"]["events"]):
            encoded = json.dumps(data)
            for forbidden in ("Garen", "Lucian", "Lux", "PrivatePlayer", "private-puuid", '"allies"', '"enemies"',
                              '"kill_participation"', '"kda_ratio"', '"kda_label"'):
                self.assertNotIn(forbidden, encoded)


class LaneDeficitTests(unittest.TestCase):
    def make_engine(self, **settings):
        modules = {key: False for key in DEFAULT_SETTINGS["modules"]}
        modules.update(settings.pop("modules", {}))
        return Engine({"lane_deficit_enabled": True, "modules": modules, **settings})

    def reading(self, at, cs=15, level=0, role="BOTTOM", champion="Lucian", events=None):
        value = raw(at, role=role, events=events)
        value["activePlayer"]["level"] = 10
        value["allPlayers"][0]["level"] = 10
        value["allPlayers"][0]["scores"]["creepScore"] = 100
        enemy = value["allPlayers"][1]
        enemy.update(position=role, championName=champion)
        enemy["scores"]["creepScore"] = 100 + cs if cs is not None else None
        enemy["level"] = 10 + level if level is not None else None
        return value

    def observe(self, engine, at, now=None, **reading):
        return engine.update(self.reading(at, **reading), now=at if now is None else now)

    def run_range(self, engine, start, end, **reading):
        return {at: self.observe(engine, at, **reading) for at in range(start, end + 1)}

    def test_defaults_are_opt_in_and_thresholds_have_independent_safety_bounds(self):
        self.assertFalse(DEFAULT_SETTINGS["lane_deficit_enabled"])
        self.assertEqual(DEFAULT_SETTINGS["lane_cs_threshold"], 10)
        self.assertEqual(DEFAULT_SETTINGS["lane_level_threshold"], 1)
        self.assertEqual(DEFAULT_SETTINGS["lane_alert_cooldown"], 90)
        engine = self.make_engine(lane_deficit_enabled=False)
        self.assertTrue(all(not result["alerts"] for result in self.run_range(engine, 0, 30).values()))
        bounds = Engine({"lane_cs_threshold": 1, "lane_level_threshold": 8, "lane_alert_cooldown": 999})
        self.assertEqual(bounds.settings["lane_cs_threshold"], 5)
        self.assertEqual(bounds.settings["lane_level_threshold"], 3)
        self.assertEqual(bounds.settings["lane_alert_cooldown"], 600)

    def test_both_deficits_share_one_card_after_fifteen_seconds_without_waiting_for_marker(self):
        for profile in ("custom", "focused"):
            with self.subTest(profile=profile):
                engine = self.make_engine(coach_profile=profile, opponent_comparison_enabled=False)
                output = self.run_range(engine, 0, 16, level=1)
                self.assertTrue(all(not output[at]["alerts"] for at in range(16)))
                self.assertEqual(len(output[16]["alerts"]), 1)
                alert = output[16]["alerts"][0]
                self.assertEqual((alert["kind"], alert["priority"]), ("matchup", 55))
                self.assertEqual(alert["title"], "Farm e nível abaixo")
                self.assertEqual(alert["text"], "Vs Lucian: 15 CS a menos · 1 nível a menos.")
                self.assertFalse(any(engine.settings["modules"].values()))

    def test_each_metric_has_its_own_confirmation_and_new_metric_is_not_included_early(self):
        engine = self.make_engine()
        self.observe(engine, 0)
        for at in range(1, 33):
            farm_phase = (at - 1) // 8 % 2 == 0
            result = self.observe(engine, at, cs=15 if farm_phase else 0, level=0 if farm_phase else 1)
            self.assertFalse(result["alerts"])
        engine = self.make_engine()
        self.run_range(engine, 0, 14)
        self.assertFalse(self.observe(engine, 15, level=1)["alerts"])
        result = self.observe(engine, 16, level=1)
        self.assertEqual(result["alerts"][0]["title"], "Farm abaixo do adversário")
        self.assertEqual(result["alerts"][0]["text"], "Vs Lucian: 15 CS a menos.")

    def test_farm_and_level_thresholds_are_inclusive_and_need_continuous_severity(self):
        for settings, before, after, expected in (
            ({}, {"cs": 9}, {"cs": 10}, "10 CS a menos"),
            ({"lane_level_threshold": 2}, {"cs": 0, "level": 1}, {"cs": 0, "level": 2}, "2 níveis a menos"),
        ):
            with self.subTest(settings=settings):
                engine = self.make_engine(**settings)
                self.assertTrue(all(not result["alerts"] for result in self.run_range(engine, 0, 16, **before).values()))
                results = self.run_range(engine, 17, 32, **after)
                self.assertTrue(all(not results[at]["alerts"] for at in range(17, 32)))
                self.assertIn(expected, results[32]["alerts"][0]["text"])

    def test_midgame_baseline_is_silent_and_does_not_count_toward_confirmation(self):
        engine = self.make_engine()
        results = self.run_range(engine, 1000, 1016)
        self.assertTrue(all(not results[at]["alerts"] for at in range(1000, 1016)))
        self.assertEqual(results[1016]["alerts"][0]["kind"], "matchup")

    def test_support_never_uses_farm_and_can_confirm_level_without_farm_data(self):
        engine = self.make_engine()
        results = self.run_range(engine, 0, 30, cs=100, role="UTILITY")
        self.assertTrue(all(not result["alerts"] for result in results.values()))
        results = self.run_range(engine, 31, 46, cs=None, level=1, role="UTILITY")
        self.assertEqual(results[46]["alerts"][0]["title"], "Nível abaixo do adversário")
        self.assertEqual(results[46]["alerts"][0]["text"], "Vs Lucian: 1 nível a menos.")

    def test_gap_of_five_seconds_is_continuous_but_larger_source_gaps_restart(self):
        engine = self.make_engine()
        self.observe(engine, 0)
        for at in (1, 6, 11):
            self.assertFalse(self.observe(engine, at)["alerts"])
        self.assertTrue(self.observe(engine, 16)["alerts"])
        for clock_gap in (False, True):
            with self.subTest(monotonic_gap=clock_gap):
                engine = self.make_engine()
                self.run_range(engine, 0, 10)
                if clock_gap:
                    self.assertFalse(self.observe(engine, 11, now=16)["alerts"])
                    for at in range(12, 26):
                        self.assertFalse(self.observe(engine, at, now=at + 5)["alerts"])
                    self.assertTrue(self.observe(engine, 26, now=31)["alerts"])
                else:
                    self.assertFalse(self.observe(engine, 16, now=11)["alerts"])
                    for at in range(17, 31):
                        self.assertFalse(self.observe(engine, at, now=at - 5)["alerts"])
                    self.assertTrue(self.observe(engine, 31, now=26)["alerts"])

    def test_frozen_game_clock_or_monotonic_clock_cannot_confirm(self):
        for frozen_game in (False, True):
            with self.subTest(game_clock_frozen=frozen_game):
                engine = self.make_engine()
                self.observe(engine, 0)
                for tick in range(1, 31):
                    result = self.observe(engine, 1 if frozen_game else tick, now=tick if frozen_game else 1)
                    self.assertFalse(result["alerts"])

    def test_interruptions_discard_pending_confirmation_and_require_fresh_fifteen_seconds(self):
        for interruption in ("paused", "disabled", "invalid", "missing", "unknown", "unknown_champion", "ambiguous"):
            with self.subTest(interruption=interruption):
                engine = self.make_engine()
                self.run_range(engine, 0, 10)
                if interruption in {"paused", "disabled"}:
                    key = "paused" if interruption == "paused" else "lane_deficit_enabled"
                    engine.configure({key: interruption == "paused"})
                    self.assertFalse(self.observe(engine, 11)["alerts"])
                    engine.configure({key: interruption != "paused"})
                elif interruption == "invalid":
                    self.assertFalse(engine.update({}, now=11)["accepted"])
                else:
                    value = self.reading(11, cs=None if interruption == "missing" else 15)
                    if interruption == "unknown":
                        value["allPlayers"][0]["position"] = "NONE"
                    elif interruption == "unknown_champion":
                        value["allPlayers"][1]["championName"] = ""
                    elif interruption == "ambiguous":
                        value["allPlayers"].append(copy.deepcopy(value["allPlayers"][1]))
                    self.assertFalse(engine.update(value, now=11)["alerts"])
                results = self.run_range(engine, 12, 27)
                self.assertTrue(all(not results[at]["alerts"] for at in range(12, 27)))
                self.assertTrue(results[27]["alerts"])

    def test_threshold_or_target_change_restarts_confirmation_without_reusing_elapsed_time(self):
        for change in ("threshold", "champion", "role"):
            with self.subTest(change=change):
                engine = self.make_engine()
                self.run_range(engine, 0, 10)
                if change == "threshold":
                    engine.configure({"lane_cs_threshold": 15})
                reading = {"champion": "Jinx"} if change == "champion" else {"role": "MIDDLE"} if change == "role" else {}
                results = self.run_range(engine, 11, 26, **reading)
                self.assertTrue(all(not results[at]["alerts"] for at in range(11, 26)))
                self.assertTrue(results[26]["alerts"])

    def test_same_deficit_does_not_repeat_and_new_target_still_obeys_global_matchup_cooldown(self):
        engine = self.make_engine(lane_alert_cooldown=30)
        results = self.run_range(engine, 0, 40)
        self.assertEqual([at for at, result in results.items() if result["alerts"]], [16])
        results = self.run_range(engine, 41, 56, champion="Jinx")
        self.assertTrue(all(not results[at]["alerts"] for at in range(41, 56)))
        self.assertIn("Vs Jinx:", results[56]["alerts"][0]["text"])
        engine = self.make_engine(lane_alert_cooldown=30)
        self.run_range(engine, 0, 16)
        results = self.run_range(engine, 17, 46, champion="Jinx")
        self.assertEqual([at for at, result in results.items() if result["alerts"]], [46])

    def test_recovery_hysteresis_rearms_farm_only_at_half_threshold(self):
        engine = self.make_engine()
        self.run_range(engine, 0, 16, cs=10)
        self.assertTrue(all(not result["alerts"] for result in self.run_range(engine, 17, 110, cs=6).values()))
        self.assertTrue(all(not result["alerts"] for result in self.run_range(engine, 111, 130, cs=10).values()))
        self.assertFalse(self.observe(engine, 131, cs=5)["alerts"])
        results = self.run_range(engine, 132, 147, cs=10)
        self.assertTrue(all(not results[at]["alerts"] for at in range(132, 147)))
        self.assertTrue(results[147]["alerts"])

    def test_recovered_level_and_worsened_level_wait_for_actual_delivery_cooldown(self):
        for recovered in (False, True):
            with self.subTest(recovered=recovered):
                engine = self.make_engine()
                self.run_range(engine, 0, 16, cs=0, level=1)
                self.observe(engine, 17, cs=0, level=0 if recovered else 2)
                results = self.run_range(engine, 18, 106, cs=0, level=1 if recovered else 2)
                self.assertEqual([at for at, result in results.items() if result["alerts"]], [106])

    def test_farm_worsening_needs_another_full_threshold_and_fresh_confirmation(self):
        engine = self.make_engine()
        self.run_range(engine, 0, 110, cs=15)
        self.assertTrue(all(not result["alerts"] for result in self.run_range(engine, 111, 130, cs=24).values()))
        results = self.run_range(engine, 131, 146, cs=25)
        self.assertTrue(all(not results[at]["alerts"] for at in range(131, 146)))
        self.assertIn("25 CS a menos", results[146]["alerts"][0]["text"])

    def test_suppression_by_objective_does_not_commit_matchup_delivery_or_replay_recovered_data(self):
        engine = self.make_engine(modules={"objectives": True})
        self.run_range(engine, 0, 15)
        event = objective(1, 16)
        winner = self.observe(engine, 16, events=[event])
        self.assertEqual(winner["alerts"][0]["kind"], "objectives")
        results = self.run_range(engine, 17, 34)
        self.assertEqual([at for at, result in results.items() if result["alerts"]], [34])
        results = self.run_range(engine, 35, 124, cs=25)
        self.assertEqual([at for at, result in results.items() if result["alerts"]], [124])
        engine = self.make_engine(speech_gap=120, modules={"objectives": True})
        self.run_range(engine, 0, 9)
        self.observe(engine, 10, events=[objective(1, 10)])
        self.assertTrue(all(not result["alerts"] for result in self.run_range(engine, 11, 129).values()))
        self.assertFalse(self.observe(engine, 130, cs=0)["alerts"])
        results = self.run_range(engine, 131, 146)
        self.assertEqual([at for at, result in results.items() if result["alerts"]], [146])

    def test_matchup_wins_over_marker_without_adding_another_marker_later(self):
        engine = self.make_engine(modules={"milestones": True})
        self.observe(engine, 0, cs=0)
        self.observe(engine, 284, cs=0)
        results = self.run_range(engine, 285, 300)
        self.assertEqual(results[300]["alerts"][0]["kind"], "matchup")
        self.assertFalse(self.observe(engine, 301)["alerts"])

    def test_public_reset_off_on_and_pause_preserve_delivered_latches(self):
        for interruption in ("helper", "disabled", "paused", "unknown_champion"):
            with self.subTest(interruption=interruption):
                engine = self.make_engine()
                self.run_range(engine, 0, 16)
                if interruption == "helper":
                    engine.reset_lane_deficit_state()
                    self.run_range(engine, 17, 100)
                elif interruption == "unknown_champion":
                    results = self.run_range(engine, 17, 100, cs=0, champion="")
                    self.assertTrue(all(not result["alerts"] for result in results.values()))
                else:
                    key = "paused" if interruption == "paused" else "lane_deficit_enabled"
                    engine.configure({key: interruption == "paused"})
                    self.run_range(engine, 17, 100, cs=0)
                    engine.configure({key: interruption != "paused"})
                self.assertTrue(all(not result["alerts"] for result in self.run_range(engine, 101, 200).values()))
                self.observe(engine, 201, cs=5)
                results = self.run_range(engine, 202, 217)
                self.assertTrue(results[217]["alerts"])

    def test_end_and_new_session_clear_pending_and_only_new_session_clears_delivered_cooldown(self):
        engine = self.make_engine()
        self.run_range(engine, 0, 10)
        end = {"EventID": 1, "EventName": "GameEnd", "EventTime": 11}
        self.assertFalse(self.observe(engine, 11, events=[end])["alerts"])
        self.assertFalse(self.observe(engine, 30)["alerts"])
        engine.reset()
        results = self.run_range(engine, 0, 16)
        self.assertTrue(results[16]["alerts"])
        engine.reset()
        self.observe(engine, 0, now=17)
        for at in range(1, 16):
            self.assertFalse(self.observe(engine, at, now=17 + at)["alerts"])
        self.assertTrue(self.observe(engine, 16, now=33)["alerts"])

    def test_alert_and_state_never_add_opponent_data_to_persistent_summary_or_samples(self):
        engine = self.make_engine()
        output = self.run_range(engine, 0, 16)[16]
        self.assertIn("Lucian", output["alerts"][0]["text"])
        self.assertEqual(engine._lane_deficit_target, ("ADC", "Lucian", "ADC"))
        for data in (engine.make_summary(), output["snapshot"]["samples"], output["snapshot"]["events"]):
            encoded = json.dumps(data)
            for forbidden in ("Lucian", "OpponentSecret", "OpponentLegacy", "matchup", "lane_deficit_target"):
                self.assertNotIn(forbidden, encoded)


class DemoBehaviorTests(unittest.TestCase):
    def test_demo_covers_all_modules_ends_and_stays_frozen(self):
        clock = [0.0]
        source = DemoSource(clock=lambda: clock[0])
        engine = Engine()
        kinds = set()
        summary = None
        for step in range(170):
            clock[0] = float(step)
            output = engine.update(source.next(), now=clock[0])
            kinds.update(a["kind"] for a in output["alerts"])
            summary = output["summary"] or summary
        self.assertEqual(kinds, set(DEFAULT_SETTINGS["modules"]))
        self.assertIsNotNone(summary)
        self.assertEqual(summary["result"], "win")
        self.assertTrue(summary["completed"])
        before = source.next()
        clock[0] = 1000
        self.assertEqual(source.next(), before)
        source.reset()
        self.assertEqual(source.next()["gameData"]["gameTime"], 0)
        self.assertIn("Demo", source.next()["activePlayer"]["riotId"])


if __name__ == "__main__":
    unittest.main()
