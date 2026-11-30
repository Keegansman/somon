"""Synthetic, reproducible match for the conspicuously labelled demo mode.

One game minute takes eight real seconds. The source reaches GameEnd in 168
seconds and remains there until reset. It never contacts Riot or any server.
"""

from __future__ import annotations

import copy
import time


# Explicit synthetic choices for the source roster; never used for real games.
_LOADOUTS = (
    ((4, 14), 8112), ((4, 12), 8010), ((4, 11), 9923), ((4, 21), 8008),
    ((4, 14), 8439), ((4, 21), 8229), ((4, 6), 8010), ((4, 11), 8010),
    ((4, 21), 8021), ((4, 3), 8214),
)


class DemoSource:
    def __init__(self, clock=None):
        self._clock = clock or time.monotonic
        self.reset()

    def reset(self):
        self._started = None
        self._final = None

    def next(self):
        if self._final is not None:
            return copy.deepcopy(self._final)
        now = self._clock()
        if self._started is None:
            self._started = now
        elapsed = max(0, now - self._started)
        game_time = round(min(1260, elapsed * 7.5), 1)
        own_kills = sum(game_time >= t for t in (240, 460, 840, 1100))
        own_deaths = sum(game_time >= t for t in (600, 980))
        dead = any(t <= game_time < t + 18 for t in (600, 980))
        health = 0 if dead else 18 if 180 <= game_time < 215 else 88 if game_time > 215 else 100
        gold = 1750 + int((game_time - 360) * 4) if 360 <= game_time < 410 else 350 + int(game_time % 160) * 4
        level = min(18, 1 + int(game_time / 75))
        ward_score = int(game_time / 80)
        all_players = []
        for index in range(10):
            is_self = index == 0
            team = "ORDER" if index < 5 else "CHAOS"
            all_players.append({
                "summonerName": "Rafael Demo" if is_self else f"Jogador Sintético {index}",
                "riotId": "Rafael Demo#DEMO" if is_self else f"Sintético {index}#DEMO",
                "riotIdGameName": "Rafael Demo" if is_self else f"Sintético {index}",
                "riotIdTagLine": "DEMO",
                "championName": ["Ahri", "Garen", "Vi", "Jinx", "Leona", "Lux", "Darius", "Lee Sin", "Caitlyn", "Nami"][index],
                "position": ["MIDDLE", "TOP", "JUNGLE", "BOTTOM", "UTILITY"][index % 5],
                "team": team, "level": level, "isDead": dead if is_self else False,
                "isBot": True, "respawnTimer": 10 if dead and is_self else 0,
                "items": [],
                "summonerSpells": {
                    "summonerSpellOne": {"id": _LOADOUTS[index][0][0]},
                    "summonerSpellTwo": {"id": _LOADOUTS[index][0][1]},
                },
                "runes": {"keystone": {"id": _LOADOUTS[index][1]}},
                "scores": {
                    "kills": own_kills if is_self else int(game_time / (350 + index * 50)),
                    "deaths": own_deaths if is_self else int(game_time / (450 + index * 40)),
                    "assists": int(game_time / 180),
                    "creepScore": int(game_time / 60 * 6.4) if is_self else int(game_time / 60 * (5 + index % 3)),
                    "wardScore": ward_score,
                },
            })
        events = [{"EventID": 0, "EventName": "GameStart", "EventTime": 0}]
        schedule = [
            (240, "ChampionKill", {"KillerName": "Rafael Demo", "VictimName": "Jogador Sintético 5"}),
            (360, "HordeKill", {"KillerName": "Jogador Sintético 2"}),
            (361, "HordeKill", {"KillerName": "Jogador Sintético 2"}),
            (362, "HordeKill", {"KillerName": "Jogador Sintético 6"}),
            (460, "ChampionKill", {"KillerName": "Rafael Demo", "VictimName": "Jogador Sintético 5"}),
            (600, "ChampionKill", {"KillerName": "Jogador Sintético 7", "VictimName": "Rafael Demo"}),
            (720, "DragonKill", {"KillerName": "Jogador Sintético 2", "DragonType": "Earth"}),
            (800, "HeraldKill", {"KillerName": "Jogador Sintético 6"}),
            (840, "ChampionKill", {"KillerName": "Rafael Demo", "VictimName": "Jogador Sintético 5"}),
            (980, "ChampionKill", {"KillerName": "Jogador Sintético 8", "VictimName": "Rafael Demo"}),
            (1020, "TurretKilled", {"KillerName": "Rafael Demo", "TurretKilled": "Turret_T2_C_05_A"}),
            (1100, "ChampionKill", {"KillerName": "Rafael Demo", "VictimName": "Jogador Sintético 5"}),
            (1260, "GameEnd", {"Result": "Win"}),
        ]
        for event_id, (at, name, details) in enumerate(schedule, 1):
            if game_time >= at:
                events.append({"EventID": event_id, "EventName": name, "EventTime": at, **details})
        raw = {
            "activePlayer": {
                "summonerName": "Rafael Demo", "riotId": "Rafael Demo#DEMO",
                "riotIdGameName": "Rafael Demo", "riotIdTagLine": "DEMO",
                "level": level, "currentGold": gold,
                "championStats": {"currentHealth": health * 12, "maxHealth": 1200},
            },
            "allPlayers": all_players,
            "events": {"Events": events},
            "gameData": {"gameTime": game_time, "gameMode": "CLASSIC", "mapNumber": 11,
                         "mapName": "Map11", "mapTerrain": "Default"},
        }
        if game_time >= 1260:
            self._final = copy.deepcopy(raw)
        return raw
