"""Consulta educativa de campeões e caderno pessoal, separados do histórico."""
from __future__ import annotations

import copy
from datetime import datetime, timezone
from html import unescape
import json
import re
import threading

from champion_assets import ChampionAssets, ChampionAssetsError, SOURCE
from matchup_stats import _day, _url


ROLES = {'TOP', 'JUNGLE', 'MID', 'ADC', 'SUPPORT'}
MODES = {'RIFT', 'ARAM'}
NOTE_FILE = 'matchup-notes.json'
GUIDE_FILE = 'matchup-champions.json'


def _text(value, limit=500):
    if not isinstance(value, str):
        return ''
    value = unescape(re.sub(r'<[^>]*>', ' ', value))
    return ' '.join(''.join(char for char in value if char.isprintable()).split())[:limit]


def _context(champion, opponent, mode, role):
    return (type(champion) is int and type(opponent) is int and 0 < champion <= 9999999
            and 0 < opponent <= 9999999 and champion != opponent and isinstance(mode, str) and mode in MODES
            and isinstance(role, str)
            and (role in ROLES if mode == 'RIFT' else role == 'ARAM'))


class Matchups:
    def __init__(self, store, assets, fetcher=None, statistics=None):
        self.store, self.assets = store, assets
        self.fetcher = fetcher or ChampionAssets._download
        self.lock = threading.RLock()
        self.notes = self._load(NOTE_FILE, 'notes')
        self.guides = self._load(GUIDE_FILE, 'guides')
        self.statistics = statistics

    def _load(self, filename, field):
        raw = self.store.read(filename, {'version': 1, field: {}})
        if (not isinstance(raw, dict) or raw.get('version') != 1 or not isinstance(raw.get(field), dict)
                or len(raw[field]) > (1000 if field == 'notes' else 200)
                or any(not isinstance(key, str) or not isinstance(value, dict)
                       for key, value in raw[field].items())):
            self.store.warning = 'Um arquivo de matchups tem formato inesperado e foi preservado; escrita bloqueada.'
            return None
        return raw[field]

    def catalog(self):
        status = self.assets.status()
        return {'ok': True, 'champions': status['champions'], 'version': status['version'],
                'source': SOURCE, 'available': status['available']}

    def _guide(self, row, version):
        key = str(row['id'])
        cached = self.guides.get(key) if self.guides is not None else None
        if isinstance(cached, dict) and cached.get('version') == version:
            return cached, False
        if version:
            try:
                raw = self.fetcher(f"/cdn/{version}/data/pt_BR/champion/{row['key']}.json", 500_000)
                data = json.loads(raw)
                value = data['data'][row['key']]
                if (not isinstance(value, dict) or value.get('key') != str(row['id'])
                        or not isinstance(value.get('spells'), list) or len(value['spells']) != 4):
                    raise ValueError('invalid champion details')
                ability = [{'slot': slot, 'name': _text(spell.get('name'), 100),
                            'description': _text(spell.get('description'), 500)}
                           for slot, spell in zip(('Q', 'W', 'E', 'R'), value['spells']) if isinstance(spell, dict)]
                if len(ability) != 4 or any(not item['name'] for item in ability):
                    raise ValueError('invalid champion abilities')
                passive = value.get('passive') if isinstance(value.get('passive'), dict) else {}
                guide = {'version': version, 'name': row['name'], 'key': row['key'],
                         'abilities': [{'slot': 'Passiva', 'name': _text(passive.get('name'), 100),
                                        'description': _text(passive.get('description'), 500)}] + ability,
                         'fetched_at': datetime.now(timezone.utc).isoformat(timespec='seconds')}
                if self.guides is not None:
                    candidate = {**self.guides, key: guide}
                    if len(candidate) <= 200 and self.store.write(GUIDE_FILE, {'version': 1, 'guides': candidate}):
                        self.guides = candidate
                return guide, False
            except (ChampionAssetsError, OSError, ValueError, KeyError, TypeError, json.JSONDecodeError):
                pass
        return cached if isinstance(cached, dict) else None, True

    def view(self, champion, opponent, mode, role):
        if not _context(champion, opponent, mode, role):
            raise ValueError('Escolha dois campeões diferentes, modo e rota válidos.')
        catalog = self.catalog()
        rows = {row['id']: row for row in catalog['champions']}
        if champion not in rows or opponent not in rows:
            raise ValueError('Campeão não encontrado no catálogo local. Aguarde a atualização.')
        with self.lock:
            own, own_old = self._guide(rows[champion], catalog['version'])
            other, other_old = self._guide(rows[opponent], catalog['version'])
            note_key = f'{mode}:{role}:{champion}:{opponent}'
            note = self.notes.get(note_key) if self.notes is not None else None
        return {'ok': True, 'mode': mode, 'role': role, 'patch': catalog['version'], 'source': SOURCE,
                'champion': {'id': champion, 'name': rows[champion]['name'], 'guide': own, 'stale': own_old},
                'opponent': {'id': opponent, 'name': rows[opponent]['name'], 'guide': other, 'stale': other_old},
                'note': copy.deepcopy(note) if isinstance(note, dict) else None,
                'message': ('Habilidades gerais do campeão base; modificadores de ARAM não foram confirmados. ' if mode == 'ARAM' else
                            'Habilidades gerais dos campeões. ') + 'Esta fonte não contém um guia específico do confronto.'}

    def statistics_view(self, context, **options):
        result = self.statistics.query(context, **options)
        names = {row['id']: row['name'] for row in self.assets.status()['champions']}
        with self.lock:
            for row in result['rows']:
                candidate = row['champion_id']
                opponent = row.get('opponentId', context['opponent_id'])
                row['name'] = names.get(candidate, f'Campeão {candidate}')
                row['opponentName'] = names.get(opponent, f'Campeão {opponent}')
                key = f"{context['mode']}:{context['role']}:{candidate}:{opponent}"
                row['note'] = copy.deepcopy((self.notes or {}).get(key))
        return {'ok': True, **result}

    def change_note(self, data):
        required = {'champion_id', 'opponent_id', 'mode', 'role', 'text'}
        if not isinstance(data, dict) or not required <= data.keys() <= required | {'sources', 'date'}:
            raise ValueError('Informe o confronto e a anotação.')
        champion, opponent, mode, role = (data[key] for key in ('champion_id', 'opponent_id', 'mode', 'role'))
        if not _context(champion, opponent, mode, role):
            raise ValueError('Confronto inválido.')
        text = data['text']
        if not isinstance(text, str) or len(text) > 4000 or any(ord(char) < 32 and char not in '\n\t' for char in text):
            raise ValueError('A anotação deve ter até 4.000 caracteres.')
        sources = data.get('sources', [])
        recorded = data.get('date', '')
        if not isinstance(sources, list) or len(sources) > 10 or not all(_url(value) for value in sources):
            raise ValueError('Informe até 10 fontes em URLs HTTPS.')
        if not isinstance(recorded, str) or (recorded and _day(recorded).isoformat() != recorded):
            raise ValueError('Informe uma data válida.')
        key = f'{mode}:{role}:{champion}:{opponent}'
        with self.lock:
            if self.notes is None:
                raise ValueError('O caderno anterior está inválido; foi preservado e a escrita está bloqueada.')
            candidate = dict(self.notes)
            clean = text.strip()
            if clean:
                if len(candidate) >= 1000 and key not in candidate:
                    raise ValueError('O limite do caderno foi atingido.')
                note = candidate.get(key, {})
                candidate[key] = {'text': clean, 'updated_at': datetime.now(timezone.utc).isoformat(timespec='seconds'),
                                  'sources': list(dict.fromkeys(sources)) if 'sources' in data else note.get('sources', []),
                                  'date': recorded if 'date' in data else note.get('date', '')}
            else:
                candidate.pop(key, None)
            if not self.store.write(NOTE_FILE, {'version': 1, 'notes': candidate}):
                raise ValueError('Não foi possível salvar a anotação; o conteúdo anterior foi preservado.')
            self.notes = candidate
            return {'ok': True, 'note': copy.deepcopy(candidate.get(key))}
