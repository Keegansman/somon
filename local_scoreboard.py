"""Strict post-game LCU to scoreboard adapter; no player identifiers persisted."""
import re
from build_sanitizer import EXCLUSIVE
from riot_api import PLATFORM_ROUTE
from match_details import DetailsExtractionError, extract_details, extract_scoreboard


def include_damage_taken(board, players):
    eligible = (p for p in players if isinstance(p, dict) and p.get('teamId') in (100, 200))
    for player, source in zip(board['participants'], eligible):
        value = source.get('totalDamageTaken')
        if type(value) is int and 0 <= value <= 100_000_000:
            player['damage_taken'] = value
    return board


def scoreboard_roles(board, selected_role):
    """Resolve the ambiguous LCU BOTTOM label with roster evidence where available."""
    players = board.get('participants', [])
    local = board.get('source') == 'lcu'
    aliases = {'TOP': 'TOP', 'JUNGLE': 'JUNGLE', 'MIDDLE': 'MID', 'MID': 'MID',
               'BOTTOM': 'ADC', 'ADC': 'ADC', 'UTILITY': 'SUPPORT', 'SUPPORT': 'SUPPORT'}

    def confirmed(role):
        return None if local and role == 'BOTTOM' else aliases.get(role)

    roles = [confirmed(player.get('role')) or (confirmed(selected_role) if player.get('selected') is True else None)
             for player in players]
    if not local:
        return roles
    for team in (100, 200):
        indices = [index for index, player in enumerate(players) if player.get('team') == team]
        unknown = [index for index in indices if not roles[index]]
        known = {roles[index] for index in indices}
        quest = [index for index in unknown if EXCLUSIVE['support'].intersection(players[index].get('item_slots') or ())]
        if len(quest) == 1 and 'SUPPORT' not in known:
            roles[quest[0]] = 'SUPPORT'
            known.add('SUPPORT')
        bottom = [index for index in unknown if not roles[index] and players[index].get('role') == 'BOTTOM']
        if len(bottom) == 1 and ('ADC' in known) != ('SUPPORT' in known):
            roles[bottom[0]] = 'ADC' if 'SUPPORT' in known else 'SUPPORT'
    return roles


def lcu_game_details(game, local_puuid, match_id, region, catalog):
    if not isinstance(local_puuid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{20,128}',local_puuid):
        raise DetailsExtractionError('player_unavailable','Identidade local inválida.')
    if (not isinstance(region,str) or region not in PLATFORM_ROUTE or not isinstance(game, dict) or not isinstance(match_id, str)
            or not re.fullmatch(re.escape(region) + r'_[1-9][0-9]{0,18}', match_id)
            or type(game.get('gameId')) is not int or not 0 < game['gameId'] < 2**63
            or str(game['gameId']) != match_id.split('_', 1)[1]
            or game.get('platformId', region) != region):
        raise DetailsExtractionError('invalid_match', 'Partida local divergente.')
    identities, participants = game.get('participantIdentities'), game.get('participants')
    if not isinstance(identities, list) or not isinstance(participants, list) or len(identities) != 10 or len(participants) != 10:
        raise DetailsExtractionError('participants_unavailable', 'Placar local incompleto.')
    by_id = {}
    for identity in identities:
        pid = identity.get('participantId') if isinstance(identity, dict) else None
        if type(pid) is not int or pid <= 0 or pid in by_id or not isinstance(identity.get('player'), dict):
            raise DetailsExtractionError('player_ambiguous', 'Identidades locais incompletas.')
        by_id[pid] = identity['player']
    if sum(p.get('puuid') == local_puuid for p in by_id.values()) != 1:
        raise DetailsExtractionError('player_unavailable', 'Conta local não identificada na partida.')
    names = {row['id']: row.get('key') or row.get('name') for row in catalog if isinstance(row, dict) and type(row.get('id')) is int}
    players, seen = [], set()
    for participant in participants:
        pid = participant.get('participantId') if isinstance(participant, dict) else None
        if type(pid) is not int or pid not in by_id or pid in seen or participant.get('teamId') not in (100, 200) or not isinstance(participant.get('stats'), dict):
            raise DetailsExtractionError('team_unavailable', 'Participantes locais inválidos.')
        seen.add(pid)
        identity, stats = by_id[pid], participant['stats']
        # The identity maps a participant number, never a name guessed from another account.
        player = dict(stats)
        if 'totalMinionsKilled' not in player:
            player['totalMinionsKilled'] = stats.get('minionsKilled')
        player.update(puuid=identity.get('puuid'), teamId=participant['teamId'], championId=participant.get('championId'),
                      championName=participant.get('championName') or names.get(participant.get('championId')),
                      riotIdGameName=identity.get('gameName') or identity.get('riotIdGameName'),
                      riotIdTagline=identity.get('tagLine') or identity.get('riotIdTagLine'),
                      summonerName=identity.get('summonerName'), summoner1Id=participant.get('spell1Id'), summoner2Id=participant.get('spell2Id'))
        rune = stats.get('perk0')
        if type(rune) is int and rune > 0:
            player['perks'] = {'styles': [{'description': 'primaryStyle', 'selections': [{'perk': rune}]}]}
        timeline = participant.get('timeline')
        if isinstance(timeline, dict):
            lane = timeline.get('position') or timeline.get('lane')
            if lane == 'BOTTOM':
                # Old LCU histories use BOTTOM for both players; the duo role disambiguates them.
                lane = {'DUO_SUPPORT': 'SUPPORT', 'DUO_CARRY': 'ADC'}.get(timeline.get('role'), 'BOTTOM')
            player['teamPosition'] = lane if lane in ('TOP', 'JUNGLE', 'MIDDLE', 'MID', 'BOTTOM', 'ADC', 'UTILITY', 'SUPPORT') else None
        players.append(player)
    if any(sum(p['teamId'] == team for p in players) != 5 for team in (100, 200)):
        raise DetailsExtractionError('team_unavailable', 'Equipes locais incompletas.')
    normalized = {'metadata': {'matchId': match_id}, 'info': {'participants': players, 'teams': game.get('teams')}}
    details = extract_details(normalized, local_puuid, match_id)
    board = include_damage_taken(extract_scoreboard(normalized, local_puuid, match_id), players)
    details['scoreboard'] = {**board, 'source': 'lcu'}
    return details
