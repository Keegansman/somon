"""Conservative, local coaching from Riot's Live Client Data API.

Only public counters and already-recorded game events are used. Objective
timers are explicit estimates; enemy locations/abilities are never inferred. Roster views
are ephemeral; other account names never enter the snapshot, log, or summary.
"""

from __future__ import annotations

import copy
import hashlib
import json
import math
import time
import uuid
from datetime import datetime, timezone
from typing import Any
from overlay_layouts import DEFAULT_OVERLAY_LAYOUTS
from coach import ContextCoach, farm_pace, objective_timers


OVERLAY_LAYOUTS = {
    "RIFT": {
        "alerts": DEFAULT_OVERLAY_LAYOUTS["RIFT"]["alerts"],
        "purchase": {"x": .05, "y": .09, "w": .34, "h": .36, "visible": True},
    },
    "ARAM": {
        "alerts": DEFAULT_OVERLAY_LAYOUTS["ARAM"]["alerts"],
        "purchase": {"x": .05, "y": .09, "w": .34, "h": .16, "visible": True},
    },
}

DEFAULT_SETTINGS = {
    "mode": "demo", "paused": False, "voice_enabled": False,
    "onboarding_dismissed": False,
    "notification_enabled": True, "overlay_enabled": False, "overlay_monitor": "primary",
    "performance_mode": "complete", "performance_auto": False,
    "meta_auto_sync": "24h", "meta_sync_favorites": [],
    "overlay_layouts": OVERLAY_LAYOUTS,
    "overlay_custom_layouts": OVERLAY_LAYOUTS,
    "purchase_overlay_enabled": False,
    "objective_overlay_enabled": False, "farm_overlay_enabled": False,
    "overlay_duration": 7, "coach_profile": "custom",
    "overlay_transparency": 0, "purchase_overlay_transparency": 0,
    "opponent_comparison_enabled": False,
    "lane_deficit_enabled": False, "lane_cs_threshold": 10,
    "lane_level_threshold": 1, "lane_alert_cooldown": 90,
    "voice_name": "", "volume": 75, "rate": 0, "role": "AUTO",
    "gold_threshold": 1500, "health_threshold": 25,
    "reminder_minutes": 3, "speech_gap": 18,
    "modules": {
        "health": True, "gold": True, "vision": True,
        "objectives": True, "milestones": True,
    },
    "ollama_model": "",
}

_OBJECTIVES = {
    "DragonKill": "Dragão abatido",
    "BaronKill": "Barão abatido",
    "HeraldKill": "Arauto abatido",
    "HordeKill": "Vastilarva abatida",
    "VoidGrubKill": "Vastilarva abatida",
    "AtakhanKill": "Atakhan abatido",
    "TurretKilled": "Torre destruída",
    "InhibKilled": "Inibidor destruído",
}
_NEUTRAL_OBJECTIVES = {
    "DragonKill", "BaronKill", "HeraldKill", "HordeKill", "VoidGrubKill", "AtakhanKill",
}
_TAB_OBJECTIVES = ("Dragão abatido", "Vastilarva abatida", "Arauto abatido", "Torre destruída")
_ROLE_MAP = {
    "TOP": "TOP", "JUNGLE": "JUNGLE", "MIDDLE": "MID", "MID": "MID",
    "BOTTOM": "ADC", "BOT": "ADC", "ADC": "ADC",
    "UTILITY": "SUPPORT", "SUPPORT": "SUPPORT", "SUP": "SUPPORT",
    "AUTO": "AUTO",
}
_MISSING = object()
_TAB_SPELL_KEYS = {
    'SummonerBoost': 1, 'SummonerExhaust': 3, 'SummonerFlash': 4,
    'SummonerHaste': 6, 'SummonerHeal': 7, 'SummonerSmite': 11,
    'SummonerTeleport': 12, 'SummonerMana': 13, 'SummonerDot': 14,
    'SummonerBarrier': 21, 'SummonerSnowball': 32,
    'SummonerSmiteAvatarOffensive': 11, 'SummonerSmiteAvatarDefensive': 11,
    'SummonerSmiteAvatarUtility': 11,
}
_TAB_SPELL_NAMES = {
    'cleanse': 1, 'purificar': 1, 'exhaust': 3, 'exaustão': 3, 'flash': 4,
    'ghost': 6, 'fantasma': 6, 'heal': 7, 'curar': 7, 'smite': 11, 'golpear': 11,
    'teleport': 12, 'teleporte': 12, 'clarity': 13, 'clareza': 13,
    'ignite': 14, 'incendiar': 14, 'barrier': 21, 'barreira': 21,
    'mark': 32, 'marca': 32,
}
_TAB_KEYSTONES = frozenset({8005, 8008, 8010, 8021, 8112, 8128, 9923,
                          8214, 8229, 8230, 8351, 8360, 8369, 8437, 8439, 8465, 8992})


def _tab_spell_id(value):
    """Resolve only an explicit spell ID/key/name from this observed frame."""
    if not isinstance(value, dict):
        return None
    if 'id' in value or 'spellId' in value:
        identifier = value.get('id', value.get('spellId'))
        return identifier if type(identifier) is int and identifier in _TAB_SPELL_KEYS.values() else None
    raw = value.get('rawDisplayName')
    if raw is not None:
        if not isinstance(raw, str) or len(raw) > 160:
            return None
        raw = raw.strip()
        for key, identifier in _TAB_SPELL_KEYS.items():
            if raw in (key, f'GeneratedTip_SummonerSpell_{key}_DisplayName'):
                return identifier
        return None
    name = value.get('displayName')
    return _TAB_SPELL_NAMES.get(name.strip().casefold()) if isinstance(name, str) and len(name) <= 80 else None


def _tab_keystone_id(player):
    runes = player.get('runes')
    keystone = runes.get('keystone') if isinstance(runes, dict) else None
    identifier = keystone.get('id') if isinstance(keystone, dict) else None
    return identifier if type(identifier) is int and identifier in _TAB_KEYSTONES else None


def _mapping(value: Any) -> dict:
    return value if isinstance(value, dict) else {}


def _number(value: Any, fallback=None, minimum=0, maximum=None):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return fallback
    if not math.isfinite(value):
        return fallback
    value = max(minimum, value)
    if maximum is not None:
        value = min(maximum, value)
    return value


def _integer(value: Any, fallback=None):
    value = _number(value)
    return int(value) if value is not None else fallback


def _text(value: Any, fallback="", limit=120):
    if not isinstance(value, str):
        return fallback
    return "".join(c for c in value if c.isprintable()).strip()[:limit] or fallback


def _fresh_stat(value, integer=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return None
    try:
        number = _number(value)
    except OverflowError:
        return None
    return int(number) if integer and number is not None else number


def _fresh_count(value):
    number = _fresh_stat(value)
    if number is None or number > 2_147_483_647 or number != int(number):
        return None
    return int(number)


def _own_abilities(active):
    """Nomes e níveis da leitura atual; não retém habilidades de outros jogadores."""
    abilities = _mapping(active.get('abilities'))
    result = []
    for slot in ('Passive', 'Q', 'W', 'E', 'R'):
        ability = abilities.get(slot)
        if not isinstance(ability, dict): continue
        name = _text(ability.get('displayName'), '', 80)
        level = ability.get('abilityLevel')
        level = level if type(level) is int and 0 <= level <= 18 else None
        if name or level is not None:
            result.append({'slot': slot, 'name': name or None, 'level': level})
    return result


def _team_kill_totals(players):
    """Require a complete, known team before deriving participation percentages."""
    grouped = {"ORDER": [], "CHAOS": []}
    for player in players:
        player = _mapping(player)
        team = _text(player.get("team"))
        if team not in grouped:
            # This player cannot be safely assigned to either denominator.
            return {"ORDER": None, "CHAOS": None}
        grouped[team].append(_fresh_count(_mapping(player.get("scores")).get("kills")))
    return {team: sum(kills) if 0 < len(kills) <= 5 and all(kill is not None for kill in kills) else None
            for team, kills in grouped.items()}


def comparison_brief(lane_opponent):
    matchup = _mapping(lane_opponent)
    if matchup.get("status") != "available" or not isinstance(matchup.get("opponent"), dict):
        return ""
    comparison = _mapping(matchup.get("comparison"))
    support = _mapping(matchup.get("own")).get("role") == "SUPPORT"
    fields = (("Visão", "ward_score_delta") if support else ("CS", "cs_delta"), ("Nv", "level_delta"))
    parts = []
    for label, key in fields:
        value = comparison.get(key)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            continue
        try:
            if not math.isfinite(value):
                continue
        except OverflowError:
            continue
        number = f"{abs(value):.1f}".rstrip("0").rstrip(".") if key == "ward_score_delta" else f"{abs(value):g}"
        amount = "igual" if value == 0 else ("+" if value > 0 else "−") + number.replace(".", ",")
        parts.append(f"{label} {amount}")
    if not parts:
        return ""
    champion = _text(matchup["opponent"].get("champion"), "rival", 40)
    return f"Vs {champion}: {' · '.join(parts)}."


def _aliases(player: dict) -> set[str]:
    """Use aliases for matching only; never include opponents in output."""
    result = {_text(player.get(key)).casefold()
              for key in ("riotId", "summonerName")}
    game_name = _text(player.get("riotIdGameName"))
    tag_line = _text(player.get("riotIdTagLine"))
    if game_name and tag_line:
        result.add(f"{game_name}#{tag_line}".casefold())
    result.discard("")
    return result


def _name(player: dict) -> str:
    if _text(player.get("riotId")):
        return _text(player["riotId"])
    if _text(player.get("riotIdGameName")):
        game_name = _text(player["riotIdGameName"])
        tag = _text(player.get("riotIdTagLine"))
        return f"{game_name}#{tag}" if tag else game_name
    return _text(player.get("summonerName"))


def _riot_id(player: dict) -> str:
    direct = _text(player.get("riotId"))
    if direct:
        return direct.casefold()
    game_name = _text(player.get("riotIdGameName"))
    tag = _text(player.get("riotIdTagLine"))
    return f"{game_name}#{tag}".casefold() if game_name and tag else ""


def _observed_inventory(items):
    if not isinstance(items, list) or len(items) > 7:
        return False
    slots = set()
    for item in items:
        if not isinstance(item, dict):
            return False
        item_id, slot, count = item.get("itemID"), item.get("slot"), item.get("count")
        if (type(item_id) is not int or not 0 <= item_id <= 2_147_483_647
                or type(slot) is not int or not 0 <= slot <= 6 or slot in slots
                or (item_id and (type(count) is not int or not 1 <= count <= 10))):
            return False
        slots.add(slot)
    return True


class Engine:
    """Stateful event interpreter. An instance is used by one polling thread.

    ``now`` in update is a monotonic clock, in seconds, for alert spacing.
    ``ended`` and ``summary`` are emitted only on the first GameEnd transition.
    make_summary(False) allows the host to record a clearly incomplete session.
    """

    def __init__(self, settings=None, coach_context_provider=None):
        self.coach_context_provider = coach_context_provider
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.configure(settings or {})
        self.reset()

    def configure(self, settings):
        if not isinstance(settings, dict):
            return
        old = copy.deepcopy(self.settings)
        for key in DEFAULT_SETTINGS:
            if key == "modules":
                for module, value in _mapping(settings.get(key)).items():
                    if module in self.settings["modules"] and isinstance(value, bool):
                        self.settings["modules"][module] = value
            elif key in settings:
                self.settings[key] = copy.deepcopy(settings[key])
        # Host validates settings; these bounds keep the engine independently safe.
        for key, minimum, maximum in (
            ("gold_threshold", 100, 10000), ("health_threshold", 5, 90),
            ("reminder_minutes", 1, 30), ("speech_gap", 5, 120),
            ("overlay_duration", 2, 8),
            ("overlay_transparency", 0, 80), ("purchase_overlay_transparency", 0, 80),
            ("lane_cs_threshold", 5, 100), ("lane_level_threshold", 1, 3),
            ("lane_alert_cooldown", 30, 600),
        ):
            self.settings[key] = _number(self.settings[key], DEFAULT_SETTINGS[key],
                                         minimum=minimum, maximum=maximum)
        self.settings["role"] = _ROLE_MAP.get(
            str(self.settings["role"]).upper(), "AUTO")
        profile = self.settings["coach_profile"]
        self.settings["coach_profile"] = profile if isinstance(profile, str) and profile in {"custom", "focused"} else "custom"
        if self.settings["meta_auto_sync"] not in ("24h", "48h", "manual"):
            self.settings["meta_auto_sync"] = DEFAULT_SETTINGS["meta_auto_sync"]
        if not isinstance(self.settings["opponent_comparison_enabled"], bool):
            self.settings["opponent_comparison_enabled"] = False
        if not isinstance(self.settings["lane_deficit_enabled"], bool):
            self.settings["lane_deficit_enabled"] = False
        if hasattr(self, "_baseline"):
            if any(old[k] != self.settings[k] for k in ('paused', 'modules', 'opponent_comparison_enabled', 'role', 'mode')):
                self._coach_rebase = True
            if any(old[key] != self.settings[key] for key in
                   ("lane_deficit_enabled", "lane_cs_threshold", "lane_level_threshold",
                    "lane_alert_cooldown", "role", "paused")):
                self.reset_lane_deficit_state()
            if any(old[k] != self.settings[k] for k in
                   ("gold_threshold", "health_threshold", "reminder_minutes")):
                self._rebase_settings = True

    def reset(self):
        """Forget the current match, keeping preferences."""
        self.snapshot = None
        self.session_id = uuid.uuid4().hex
        self._identity = ("", "", "")
        self._last_game_time = None
        self._seen_events = set()
        self._events = []
        self._objectives = []
        self._timer_events = []
        self._objective_totals = {name: {"ORDER": 0, "CHAOS": 0, "unknown": 0} for name in _TAB_OBJECTIVES}
        self._samples = []
        self._last_sample_time = None
        self._last_cs_regression_time = None
        self._baseline = True
        self._coach_rebase = False
        self.context_coach = ContextCoach()
        self._rebase_settings = False
        self._health_armed = False
        self._gold_latched = False
        self._last_gold_notice = -math.inf
        self._next_vision_time = None
        self._next_milestone_time = None
        self._last_alert_time = -math.inf
        self._last_alert_kind = None
        self._alert_serial = 0
        self._ended = False
        self._result = "unknown"
        self._created_at = None
        self._lane_deficit_target = None
        self._lane_delivered_deficits = {"cs": None, "level": None}
        self._last_lane_alert_time = -math.inf
        self.reset_lane_deficit_state()

    def reset_lane_deficit_state(self):
        """Discard unconfirmed observations; keep this match's delivered latches."""
        self._lane_last_observation = None
        self._lane_pending = {"cs": None, "level": None}

    def _empty_update(self, accepted=False):
        return {"snapshot": copy.deepcopy(self.snapshot), "alerts": [],
                "ended": False, "summary": None, "accepted": accepted,
                "reset": False, "previous_summary": None, "session_id": self.session_id}

    def _extract(self, raw):
        if not isinstance(raw, dict):
            return None
        game = _mapping(raw.get("gameData"))
        game_time = _number(game.get("gameTime"))
        if game_time is None or game.get("gameTime", 0) < 0:
            return None
        active = _mapping(raw.get("activePlayer"))
        players = raw.get("allPlayers")
        players = [p for p in players if isinstance(p, dict)] if isinstance(players, list) else []
        active_aliases = _aliases(active)
        # A Riot ID outranks legacy aliases. Never select the first of ambiguous
        # names: it could be a different player and create false personal alerts.
        riot_id = _riot_id(active)
        if riot_id:
            matches = [p for p in players if _riot_id(p) == riot_id]
        else:
            legacy_name = _text(active.get("summonerName")).casefold()
            matches = [p for p in players if legacy_name and
                       _text(p.get("summonerName")).casefold() == legacy_name]
        # A response without one identifiable active player is not actionable.
        if not active_aliases:
            return None
        if len(matches) != 1:
            return None
        own = matches[0]
        return game_time, game, active, own, players

    def _own_champion(self, own, active, game, game_time):
        """Keep a known Viego only with explicit current possession evidence."""
        champion = _text(own.get("championName"), "", 48)
        previous = _mapping((self.snapshot or {}).get("player"))
        if (not champion or champion.casefold() == "viego" or self._ended
                or _text(previous.get("champion")).casefold() != "viego"
                or self._identity[1] != "viego"
                or self._last_game_time is None or game_time < self._last_game_time - 1):
            return champion, False
        account, team = _name(active).casefold(), _text(own.get("team"))
        if (not account or account != self._identity[0]
                or team not in {"ORDER", "CHAOS"} or team != self._identity[2]
                or game.get("mapNumber") != (self.snapshot or {}).get("map_number")
                or game.get("gameMode") != (self.snapshot or {}).get("game_mode")
                or _mapping(_mapping(active.get("abilities")).get("R")).get("id") != "ViegoR"):
            return champion, False
        # Do not interpret borrowed items as Viego's shop inventory. This does
        # not infer a Viego for a different player or an initially unknown form.
        return "Viego", True

    def _player_view(self, player, game_time, active=None, role=None, team_kills=None,
                     champion=None, borrowed_form=False):
        scores = _mapping(player.get("scores"))
        kills, deaths, assists = (_fresh_count(scores.get(key)) for key in ("kills", "deaths", "assists"))
        participation = None
        if team_kills and kills is not None and assists is not None and kills + assists <= team_kills:
            participation = round((kills + assists) / team_kills * 100, 1)
        complete_kda = all(value is not None for value in (kills, deaths, assists))
        level = _fresh_stat(_mapping(active).get("level"), integer=True)
        if level is None:
            level = _fresh_stat(player.get("level"), integer=True)
        cs = _fresh_stat(scores.get("creepScore"), integer=True)
        items = []
        source_items = [] if borrowed_form else player.get("items")
        if isinstance(source_items, list):
            for item in source_items:
                if not isinstance(item, dict):
                    continue
                item_id = _fresh_stat(item.get("itemID"), integer=True)
                if not item_id:
                    continue
                items.append({"id": item_id, "name": _text(item.get("displayName"), "Item", 80),
                              "count": _fresh_stat(item.get("count"), integer=True),
                              "slot": _fresh_stat(item.get("slot"), integer=True)})
                if len(items) == 7:
                    break
        result = {
            "champion": champion if champion is not None else _text(player.get("championName"), "", 48),
            "role": role or _ROLE_MAP.get(_text(player.get("position")).upper(), "AUTO"),
            "level": level,
            "kills": kills, "deaths": deaths, "assists": assists,
            "kill_participation": participation,
            "kda_ratio": round((kills + assists) / deaths, 2) if complete_kda and deaths else None,
            "kda_label": "Sem mortes" if complete_kda and deaths == 0 else None,
            "cs": cs, "cs_per_min": round(cs / (game_time / 60), 2) if cs is not None and game_time > 0 else None,
            "ward_score": _fresh_stat(scores.get("wardScore")), "items": items,
            "items_available": not borrowed_form and _observed_inventory(source_items),
            "spells": [None, None] if borrowed_form else [
                _tab_spell_id(_mapping(player.get('summonerSpells')).get(slot))
                for slot in ('summonerSpellOne', 'summonerSpellTwo')],
            "rune": None if borrowed_form else _tab_keystone_id(player),
        }
        if borrowed_form:
            result.update(borrowed_form=True, items_available=False)
        else:
            skin = _text(player.get("skinName"), "", 80)
            if skin:
                result["skin"] = skin
            skin_id = player.get("skinID")
            if type(skin_id) is int and 0 < skin_id <= 1_000_000:
                result["skin_id"] = skin_id
        return result

    def _opponent_views(self, own, active, players, game_time, map_number, kill_totals,
                        own_champion=None, borrowed_form=False):
        observed_role = _ROLE_MAP.get(_text(own.get("position")).upper(), "AUTO")
        role = observed_role if self.settings["role"] == "AUTO" else self.settings["role"]
        team = _text(own.get("team"))
        own_view = self._player_view(own, game_time, active, role, kill_totals.get(team),
                                     champion=own_champion, borrowed_form=borrowed_form)
        allies = [dict(copy.deepcopy(own_view), self=True, observed_role=observed_role)]
        allies.extend(dict(self._player_view(player, game_time, team_kills=kill_totals.get(team)), self=False)
                      for player in players if player is not own and team in {"ORDER", "CHAOS"}
                      and _text(player.get("team")) == team)
        enemies = [self._player_view(player, game_time, team_kills=kill_totals.get(_text(player.get("team"))))
                   for player in players
                   if team in {"ORDER", "CHAOS"} and _text(player.get("team")) in {"ORDER", "CHAOS"}
                   and _text(player.get("team")) != team]
        matchup = {"status": "available", "reason": "Adversário único da função informada.",
                   "own": own_view, "opponent": None,
                   "comparison": {"cs_delta": None, "level_delta": None, "ward_score_delta": None}}
        if map_number != 11:
            matchup.update(status="unsupported_map", reason="Comparação por função disponível no Summoner's Rift.")
        elif team not in {"ORDER", "CHAOS"}:
            matchup.update(status="unknown_team", reason="Sua equipe não foi informada nesta leitura.")
        elif role == "AUTO":
            matchup.update(status="unknown_role", reason="Sua função não foi informada nesta leitura.")
        else:
            candidates = [enemy for enemy in enemies if enemy["role"] == role]
            if not candidates:
                matchup.update(status="no_opponent", reason="Nenhum adversário com essa função foi identificado.")
            elif len(candidates) > 1:
                matchup.update(status="ambiguous", reason="Há mais de um adversário com essa função.")
            else:
                opponent = candidates[0]
                matchup["opponent"] = copy.deepcopy(opponent)
                for field, key in (("cs", "cs_delta"), ("level", "level_delta"), ("ward_score", "ward_score_delta")):
                    left, right = own_view[field], opponent[field]
                    if left is not None and right is not None:
                        matchup["comparison"][key] = left - right
        return allies[:5], enemies[:5], matchup

    def update(self, raw, now=None):
        extracted = self._extract(raw)
        if extracted is None:
            self.reset_lane_deficit_state()
            self._coach_rebase = True
            return self._empty_update()
        game_time, game, active, own, players = extracted
        clock = _number(now, time.monotonic()) if now is not None else time.monotonic()
        own_champion, borrowed_form = self._own_champion(own, active, game, game_time)
        candidate_identity = (
            _name(active).casefold(), own_champion.casefold(),
            _text(own.get("team")),
        )
        identity_changed = any(old and new and old != new
                               for old, new in zip(self._identity, candidate_identity))
        rollback = self._last_game_time is not None and game_time < self._last_game_time - 1
        if not identity_changed and not rollback and self._last_game_time is not None and game_time < self._last_game_time:
            # A small backward frame is not a new session or a current reading.
            return {**self._empty_update(), "out_of_order": True}
        did_reset = identity_changed or rollback
        previous_summary = None
        if did_reset:
            previous_summary = self.make_summary(completed=self._ended)
            self.reset()
        self._identity = tuple(new or old for old, new in
                               zip(self._identity, candidate_identity))
        if self._ended:
            # Preserve the final snapshot until an actual new match is observed.
            return self._empty_update(accepted=True)

        previous_time = self._last_game_time
        previous_player = _mapping((self.snapshot or {}).get("player"))
        scores = _mapping(own.get("scores"))
        stats = _mapping(active.get("championStats"))
        hp = _number(stats.get("currentHealth"))
        hp_max = _number(stats.get("maxHealth"))
        health = round(min(100, hp / hp_max * 100), 1) if hp is not None and hp_max else None
        gold = _number(active.get("currentGold"))
        reported_role = _ROLE_MAP.get(_text(own.get("position")).upper(),
                                      previous_player.get("role", "AUTO"))
        role = self.settings["role"] if self.settings["role"] != "AUTO" else reported_role
        observed_cs = _integer(scores.get("creepScore"))
        previous_cs = _integer(previous_player.get("cs"))
        if observed_cs is not None and previous_cs is not None and observed_cs < previous_cs:
            self._last_cs_regression_time = game_time
        cs = observed_cs if observed_cs is not None else previous_player.get("cs")
        team = _text(own.get("team"), previous_player.get("team", ""))
        game_mode = _text(game.get("gameMode"), (self.snapshot or {}).get("game_mode", ""))
        map_number = _integer(game.get("mapNumber"), (self.snapshot or {}).get("map_number", 0))
        player = {
            "name": _name(active) or previous_player.get("name", "Jogador"),
            "champion": own_champion or previous_player.get("champion", ""),
            "borrowed_form": borrowed_form,
            "level": _integer(active.get("level"), _integer(own.get("level"), previous_player.get("level"))),
            "role": role,
            "kills": _integer(scores.get("kills"), previous_player.get("kills")),
            "deaths": _integer(scores.get("deaths"), previous_player.get("deaths")),
            "assists": _integer(scores.get("assists"), previous_player.get("assists")),
            "cs": cs,
            "cs_per_min": round(cs / (game_time / 60), 2) if cs is not None and game_time > 0 else None,
            "ward_score": _number(scores.get("wardScore"), previous_player.get("ward_score")),
            # Health and current gold are transient: missing data should not look fresh.
            "gold": round(gold) if gold is not None else None,
            "health_pct": health,
            "is_dead": own.get("isDead") if isinstance(own.get("isDead"), bool) else previous_player.get("is_dead", False),
            "team": team,
        }
        kill_totals = _team_kill_totals(raw["allPlayers"])
        allies, enemies, lane_opponent = self._opponent_views(
            own, active, players, game_time, _integer(game.get("mapNumber")), kill_totals,
            own_champion=player["champion"], borrowed_form=borrowed_form)
        # Inventory and precise current gold are transient own-player data. They
        # are never carried over when a later response omits or corrupts them.
        player["gold_exact"] = _fresh_stat(active.get("currentGold"))
        player["items"] = copy.deepcopy(lane_opponent["own"]["items"])
        player["items_available"] = lane_opponent["own"]["items_available"]
        player["abilities"] = _own_abilities(active)

        current_team = _text(own.get("team"))
        team_kills = kill_totals.get(current_team)
        opposite_team = {"ORDER": "CHAOS", "CHAOS": "ORDER"}.get(current_team)
        enemy_kills = kill_totals.get(opposite_team)

        candidates = []
        fresh_events = self._read_events(raw, game_time)
        own_aliases = _aliases(active) | _aliases(own)
        alias_teams = {}
        for participant in players:
            for alias in _aliases(participant):
                alias_teams.setdefault(alias, set()).add(_text(participant.get("team")))
        end_transition = False
        for event_id, event, event_time in fresh_events:
            event_name = _text(event.get("EventName"))
            is_recent = not self._baseline and game_time - event_time <= 15
            if previous_time is not None:
                is_recent = is_recent and event_time >= previous_time - 2
            if event_name in _OBJECTIVES:
                name = _OBJECTIVES[event_name]
                teams = alias_teams.get(_text(event.get("KillerName")).casefold(), set())
                killer_team = next(iter(teams)) if len(teams) == 1 and teams <= {"ORDER", "CHAOS"} else ""
                raw_team = _text(event.get("KillerTeam"))
                if raw_team in ("ORDER", "CHAOS"):
                    # An explicit team can resolve an ambiguous alias, but a conflict stays unknown.
                    known_teams = teams & {"ORDER", "CHAOS"}
                    killer_team = raw_team if not known_teams or raw_team in known_teams else ""
                relation = ("Sua equipe registrou o objetivo." if killer_team == team and team
                            else "A equipe adversária registrou o objetivo." if killer_team and team
                            else "Evento registrado pelo jogo.")
                self._objectives.append({"id": event_id, "name": name,
                                         "time": event_time, "team": killer_team or "unknown"})
                if event_name in _NEUTRAL_OBJECTIVES:
                    self._timer_events.append({
                        "kind": event_name, "time": event_time, "team": killer_team,
                        "elder": _text(event.get("DragonType")).casefold() == "elder",
                    })
                totals = self._objective_totals.get(name)
                if totals is not None:
                    totals[killer_team or "unknown"] += 1
                self._record_event(event_id, name, relation, event_time, "objectives")
                focused_profile = self.settings["coach_profile"] == "focused"
                if is_recent and not ((map_number == 12 or game_mode.upper() in ("ARAM", "KIWI")) and event_name in _NEUTRAL_OBJECTIVES) and (not focused_profile or event_name in _NEUTRAL_OBJECTIVES):
                    text = relation
                    if focused_profile:
                        side = ("Sua equipe" if killer_team == team and team
                                else "Equipe adversária" if killer_team in {"ORDER", "CHAOS"} and team in {"ORDER", "CHAOS"}
                                else "Equipe não identificada")
                        seconds = int(event_time)
                        text = f"{side} · {seconds // 60}:{seconds % 60:02d}."
                    candidates.append(self._alert("objectives", name, text, game_time, 60))
            elif event_name == "ChampionKill":
                victim = _text(event.get("VictimName")).casefold()
                killer = _text(event.get("KillerName")).casefold()
                if victim in own_aliases:
                    self._record_event(event_id, "Morte registrada", "Sua morte foi registrada no jogo.",
                                       event_time, "milestones")
                elif killer in own_aliases:
                    self._record_event(event_id, "Abate registrado", "Um abate seu foi registrado no jogo.",
                                       event_time, "milestones")
            elif event_name == "GameEnd":
                result = _text(event.get("Result")).casefold()
                self._result = {"win": "win", "victory": "win", "lose": "loss",
                                "loss": "loss", "defeat": "loss"}.get(result, "unknown")
                self._ended = True
                end_transition = True
                self._record_event(event_id, "Partida encerrada", "Fim confirmado pelo evento GameEnd.",
                                   event_time, "milestones")

        self._objectives = self._objectives[-40:]
        if self._baseline or self._rebase_settings:
            self._health_armed = health is not None and health > self.settings["health_threshold"]
            self._gold_latched = gold is not None and gold >= self.settings["gold_threshold"]
            self._next_vision_time = game_time + self.settings["reminder_minutes"] * 60
            self._next_milestone_time = (math.floor(game_time / 300) + 1) * 300
        else:
            candidates.extend(self._state_alerts(player, game_time, map_number, game_mode, observed_cs, lane_opponent))
        lane_delivery = None
        if (self._baseline or self._rebase_settings or self.settings.get("paused")
                or self._ended or not self.settings["lane_deficit_enabled"]):
            self.reset_lane_deficit_state()
        else:
            lane_alert, lane_delivery = self._lane_deficit_candidate(lane_opponent, game_time, clock)
            if lane_alert is not None:
                candidates.append(lane_alert)

        if self._last_sample_time is None or game_time - self._last_sample_time >= 10 or end_transition:
            self._samples.append({"time": round(game_time, 1), "cs": observed_cs, "cs_per_min": player["cs_per_min"],
                                  "gold": player["gold"], "health_pct": health,
                                  "level": _fresh_count(active.get('level')),
                                  "kills": _fresh_count(scores.get('kills')),
                                  "deaths": _fresh_count(scores.get('deaths')),
                                  "assists": _fresh_count(scores.get('assists'))})
            self._samples = self._samples[-240:]
            self._last_sample_time = game_time
        events_available = isinstance(_mapping(raw.get("events")).get("Events"), list)
        rift = map_number == 11 and game_mode in ("CLASSIC", "PRACTICETOOL")
        standard_objectives = rift and _integer(game.get("queueId")) not in (480, 490)
        overlay_hud = {
            "objectives": objective_timers(game_time, self._timer_events) if standard_objectives and events_available else [],
            "farm": farm_pace({**player, "role": reported_role if reported_role != "AUTO" else role,
                               "cs_per_min": player["cs_per_min"] if observed_cs is not None else None},
                              game_time) if rift else None,
        }
        self.snapshot = {
            "game_time": round(game_time, 1),
            "game_mode": game_mode,
            "map_number": map_number,
            "player": player, "allies": allies, "enemies": enemies, "lane_opponent": lane_opponent,
            "team_kills": team_kills, "enemy_kills": enemy_kills,
            "objectives": copy.deepcopy(self._objectives), "events": copy.deepcopy(self._events),
            "objective_totals": (copy.deepcopy(self._objective_totals)
                                 if events_available else None),
            "overlay_hud": overlay_hud,
            "samples": copy.deepcopy(self._samples),
        }
        alerts = []
        context = self.coach_context_provider(self.snapshot) if callable(self.coach_context_provider) else {}
        for candidate in self.context_coach.observe(
                self.snapshot, context or {}, self.settings,
                baseline=(self._baseline or self._coach_rebase or self._rebase_settings or self._ended
                          or self.settings.get('mode') != 'live'),
                clock=clock):
            alert = self._alert(candidate['kind'], candidate['title'], candidate['text'], game_time, candidate['priority'])
            alert['_strict_gap'] = True
            candidates.append(alert)
        # All candidates are consumed immediately, even when paused or disabled.
        # Dropped candidates are never queued for a later burst.
        enabled = [a for a in candidates if (a["kind"] == "matchup" and self.settings["lane_deficit_enabled"])
                   or self.settings["modules"].get(a["kind"], False)]
        if clock - self._last_alert_time < self.settings["speech_gap"]:
            enabled = [a for a in enabled if self.settings["coach_profile"] == "focused"
                       and not a.get('_strict_gap') and self._last_alert_kind != "objectives" and a["kind"] == "objectives"]
        if (not self._baseline and not self.settings.get("paused") and not self._ended
                and enabled):
            winner = max(enumerate(enabled), key=lambda pair: (pair[1]["priority"], pair[0]))[1]
            alerts = [winner]
            winner.pop('_strict_gap', None)
            self._last_alert_time = clock
            self._last_alert_kind = winner["kind"]
            if winner["kind"] == "matchup":
                self._last_lane_alert_time = clock
                for metric, deficit in lane_delivery.items():
                    self._lane_delivered_deficits[metric] = deficit
                    self._lane_pending[metric] = None
        self._baseline = False
        self._coach_rebase = False
        self._rebase_settings = False
        self._last_game_time = game_time
        summary = self.make_summary(completed=True) if end_transition else None
        return {"snapshot": copy.deepcopy(self.snapshot), "alerts": alerts,
                "ended": end_transition, "summary": summary, "accepted": True,
                "reset": did_reset, "previous_summary": previous_summary,
                "session_id": self.session_id}

    def _read_events(self, raw, game_time):
        source = _mapping(raw.get("events")).get("Events", [])
        if not isinstance(source, list):
            return []
        result = []
        for event in source[-10000:]:
            if not isinstance(event, dict):
                continue
            name = _text(event.get("EventName"))
            event_time = _number(event.get("EventTime"))
            if not name or event_time is None or event.get("EventTime", 0) < 0 or event_time > game_time + 2:
                continue
            raw_id = event.get("EventID", _MISSING)
            if isinstance(raw_id, (str, int)) and not isinstance(raw_id, bool):
                event_id = f"{self.session_id}:event:{str(raw_id)[:80]}"
            else:
                fingerprint = {k: event.get(k) for k in
                               ("EventName", "EventTime", "KillerName", "VictimName", "TurretKilled", "InhibKilled")}
                digest = hashlib.sha256(json.dumps(fingerprint, sort_keys=True, default=str).encode()).hexdigest()[:20]
                event_id = f"{self.session_id}:event:{digest}"
            if event_id in self._seen_events:
                continue
            self._seen_events.add(event_id)
            result.append((event_id, event, event_time))
        return sorted(result, key=lambda value: value[2])

    def _record_event(self, event_id, title, text, game_time, kind):
        self._events.append({"id": event_id, "title": title, "text": text,
                             "time": game_time, "kind": kind})
        self._events = self._events[-100:]

    def _alert(self, kind, title, text, game_time, priority):
        self._alert_serial += 1
        return {"id": f"{self.session_id}:alert:{self._alert_serial}", "kind": kind,
                "title": title, "text": text, "game_time": round(game_time, 1),
                "priority": priority}

    def _lane_deficit_candidate(self, matchup, game_time, clock):
        if matchup.get("status") != "available":
            self.reset_lane_deficit_state()
            return None, None
        own, opponent = matchup["own"], matchup["opponent"]
        if not opponent["champion"]:
            self.reset_lane_deficit_state()
            return None, None
        target = (own["role"], opponent["champion"], opponent["role"])
        if target != self._lane_deficit_target:
            self.reset_lane_deficit_state()
            self._lane_delivered_deficits = {"cs": None, "level": None}
            self._lane_deficit_target = target
        previous = self._lane_last_observation
        if previous is not None:
            clock_gap, game_gap = clock - previous[0], game_time - previous[1]
            if not 0 <= clock_gap <= 5 or not 0 <= game_gap <= 5:
                self.reset_lane_deficit_state()
        self._lane_last_observation = (clock, game_time)
        ready = {}
        for metric, key, threshold, rearm, worsening in (
            ("cs", "cs_delta", self.settings["lane_cs_threshold"], self.settings["lane_cs_threshold"] / 2,
             self.settings["lane_cs_threshold"]),
            ("level", "level_delta", self.settings["lane_level_threshold"], 0, 1),
        ):
            delta = matchup["comparison"][key]
            if delta is None or (metric == "cs" and own["role"] == "SUPPORT"):
                self._lane_pending[metric] = None
                continue
            deficit = -delta
            if deficit <= rearm:
                self._lane_delivered_deficits[metric] = None
            delivered = self._lane_delivered_deficits[metric]
            eligible = deficit >= threshold and (delivered is None or deficit >= delivered + worsening)
            if not eligible:
                self._lane_pending[metric] = None
                continue
            since = self._lane_pending[metric]
            if since is None:
                self._lane_pending[metric] = (clock, game_time)
            elif clock - since[0] >= 15 and game_time - since[1] >= 15:
                ready[metric] = deficit
        if not ready or clock - self._last_lane_alert_time < self.settings["lane_alert_cooldown"]:
            return None, None
        parts = []
        if "cs" in ready:
            parts.append(f"{ready['cs']:g} CS a menos")
        if "level" in ready:
            deficit = ready["level"]
            parts.append(f"{deficit:g} {'nível' if deficit == 1 else 'níveis'} a menos")
        champion = _text(opponent["champion"], "rival", 40)
        text = f"Vs {champion}: {' · '.join(parts)}."
        title = ("Farm e nível abaixo" if len(ready) == 2 else "Farm abaixo do adversário"
                 if "cs" in ready else "Nível abaixo do adversário")
        return self._alert("matchup", title, text, game_time, 55), ready

    def _recent_farm_detail(self, game_time, observed_cs):
        insufficient = "Amostra insuficiente para medir o farm dos últimos 5 min."
        if observed_cs is None:
            return insufficient
        samples = [sample for sample in self._samples
                   if game_time - 300 <= sample["time"] <= game_time and sample.get("cs") is not None]
        if not samples:
            return insufficient
        baseline = samples[0]
        span = game_time - baseline["time"]
        if span < 240:
            return insufficient
        if (self._last_cs_regression_time is not None
                and baseline["time"] <= self._last_cs_regression_time <= game_time):
            return insufficient
        counts = [sample["cs"] for sample in samples] + [observed_cs]
        if any(later < earlier for earlier, later in zip(counts, counts[1:])):
            return insufficient
        gained = observed_cs - baseline["cs"]
        rate = f"{gained / (span / 60):.1f}".replace(".", ",")
        seconds = round(span)
        return f"Últimos {seconds // 60}:{seconds % 60:02d} observados: +{gained} CS · {rate} CS/min."

    def _state_alerts(self, player, game_time, map_number, game_mode, observed_cs=None, matchup=None):
        alerts = []
        is_aram = map_number == 12 or isinstance(game_mode, str) and game_mode.upper() in ("ARAM", "KIWI")
        health = player["health_pct"]
        threshold = self.settings["health_threshold"]
        if player["is_dead"]:
            self._health_armed = False
        elif health is not None:
            if health >= min(100, threshold + 10):
                self._health_armed = True
            elif 0 < health <= threshold and self._health_armed:
                self._health_armed = False
                alerts.append(self._alert("health", "Vida baixa",
                                         f"Sua vida atual está em {round(health)} por cento.",
                                         game_time, 100))
        gold = player["gold"]
        threshold = self.settings["gold_threshold"]
        if not is_aram and gold is not None:
            if gold <= threshold * 0.8:
                self._gold_latched = False
            elif gold >= threshold and not self._gold_latched:
                self._gold_latched = True
                if game_time - self._last_gold_notice >= 90:
                    self._last_gold_notice = game_time
                    alerts.append(self._alert("gold", "Ouro disponível",
                                             f"Você tem {round(gold)} de ouro disponível.", game_time, 70))
        if self._next_vision_time is not None and game_time >= self._next_vision_time:
            due = self._next_vision_time
            self._next_vision_time = game_time + self.settings["reminder_minutes"] * 60
            # The personal ward reminder is intended for Summoner's Rift only.
            # Consume the interval in other maps as well, avoiding later backlog.
            if game_time - due <= 15 and map_number == 11 and not is_aram:
                alerts.append(self._alert("vision", "Lembrete de visão",
                                         "Lembrete pessoal: como está a informação do mapa para sua próxima decisão?",
                                         game_time, 30))
        if self._next_milestone_time is not None and game_time >= self._next_milestone_time:
            due = self._next_milestone_time
            self._next_milestone_time = (math.floor(game_time / 300) + 1) * 300
            if game_time - due <= 15:
                minutes = int(due / 60)
                if is_aram:
                    k, a = player.get("kills"), player.get("assists")
                    detail = f"Você participou de {k + a} abates." if k is not None and a is not None else "Confira sua participação nas lutas."
                elif player["role"] == "SUPPORT":
                    score = player["ward_score"]
                    detail = (f"Sua pontuação de visão registrada é {score:g}." if score is not None
                              else "Como você avalia sua participação até aqui?")
                elif self.settings["coach_profile"] == "focused":
                    detail = self._recent_farm_detail(game_time, observed_cs)
                elif player["cs"] is not None and player["cs_per_min"] is not None:
                    rate = f"{player['cs_per_min']:.1f}".replace(".", ",")
                    detail = f"Você registrou {player['cs']} tropas, média de {rate} por minuto."
                else:
                    detail = "Como você avalia sua participação até aqui?"
                focused_rhythm = not is_aram and self.settings["coach_profile"] == "focused" and player["role"] != "SUPPORT"
                rhythm = "Ritmo da selva" if player["role"] == "JUNGLE" else "Ritmo de farm"
                title = f"{rhythm} · {minutes} min" if focused_rhythm else f"{minutes} minutos de partida"
                text = detail if focused_rhythm else f"A partida chegou a {minutes} minutos. {detail}"
                if not is_aram and self.settings["opponent_comparison_enabled"]:
                    comparison = comparison_brief(matchup)
                    if comparison:
                        text += " " + comparison
                alerts.append(self._alert("milestones", title, text, game_time, 40))
        return alerts

    def make_summary(self, completed=False):
        """Build an aggregate-only record; completion requires observed GameEnd."""
        if self.snapshot is None:
            return None
        if self._created_at is None:
            self._created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        p = self.snapshot["player"]
        completed = bool(completed and self._ended)
        duration = self.snapshot["game_time"]
        highlights = []
        is_aram = self.snapshot.get("map_number") == 12 or str(self.snapshot.get("game_mode", "")).upper() in ("ARAM", "KIWI")
        if all(p[k] is not None for k in ("kills", "deaths", "assists")):
            highlights.append(f"Placar registrado: {p['kills']} abates, {p['deaths']} mortes e {p['assists']} assistências.")
        if not is_aram and p["role"] != "SUPPORT" and p["cs"] is not None and p["cs_per_min"] is not None:
            rate = f"{p['cs_per_min']:.2f}".replace(".", ",")
            highlights.append(f"Tropas registradas: {p['cs']}; média de {rate} por minuto de partida.")
        if not is_aram and p["ward_score"] is not None:
            highlights.append(f"Pontuação de visão registrada: {p['ward_score']:g}.")
        if self._objectives:
            highlights.append(f"{len(self._objectives)} eventos de objetivos disponíveis no registro observado.")
        if not completed:
            highlights.insert(0, "Sessão incompleta: o encerramento não foi confirmado neste registro.")
        reflections = ["Quais decisões você gostaria de rever no replay? As estatísticas, sozinhas, não explicam a causa do resultado."]
        if is_aram:
            reflections.append("Como você participou das lutas e aproveitou o ouro disponível nas compras?")
        elif p["role"] == "SUPPORT":
            reflections.append("Como sua visão e sua presença contribuíram para as decisões da equipe? Este resumo não aplica metas de farm ao suporte.")
        elif p["cs"] is not None:
            reflections.append("Em quais momentos seu acesso às tropas mudou? Compare com o contexto do replay, sem tratar a média como uma nota de desempenho.")
        if p["deaths"]:
            reflections.append("O que estava visível para você antes de cada morte? Revise as informações disponíveis naquele momento.")
        return {
            "id": self.session_id, "created_at": self._created_at,
            "champion": p["champion"], "role": p["role"],
            "game_mode": self.snapshot["game_mode"], "duration": duration,
            "kills": p["kills"], "deaths": p["deaths"], "assists": p["assists"],
            "cs": p["cs"], "cs_per_min": p["cs_per_min"], "ward_score": p["ward_score"],
            "result": self._result if completed else "unknown", "completed": completed,
            "highlights": highlights, "reflections": reflections,
            "samples": copy.deepcopy(self._samples),
        }
