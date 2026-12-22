"""Local per-profile Coach preferences and compact, screened memory slices."""

import copy
from datetime import datetime, timezone
import json
import re
import threading
import uuid

from ai_knowledge import compact_text


MEMORY_FILE = 'ai_memory.json'
MAX_ENTRIES = 20
SLICE_LIMIT = 4 * 1024
PERSONAL = re.compile(r'#[\w]{2,6}\b|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|https?://|www\.|'
                      r'\b\d{3}\.\d{3}\.\d{3}-\d{2}\b|(?<!\w)(?:\+?\d[ ().-]*){10,}(?!\w)|'
                      r'\b(?:\d{1,3}\.){3}\d{1,3}\b|\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b|'
                      r'\b[A-Za-z0-9_-]{40,}\b|\bRGAPI[-]', re.I)
SOURCES = frozenset({'match-review', 'evolution-plan', 'situational-build', 'coach-chat', 'ingame-tip'})


def _usable_text(value, limit):
    text = compact_text(value, limit)
    return text if text and not PERSONAL.search(value) else ''


def coach_chat_text(value, limit):
    if not isinstance(value, str) or len(value.encode('utf-16-le', errors='surrogatepass')) > limit * 2:
        raise ValueError(f'Use até {limit} caracteres em cada mensagem do Coach.')
    if PERSONAL.search(value):
        raise ValueError('Remova identificadores pessoais da mensagem antes de enviá-la ao Coach.')
    if not (text := compact_text(value, limit)):
        raise ValueError('Escreva uma pergunta sobre a partida.')
    return text


class CoachMemory:
    def __init__(self, store):
        self.store = store
        saved = store.read(MEMORY_FILE, {})
        self._document = saved if isinstance(saved, dict) else {}
        self._lock = threading.RLock()

    def _profiles(self):
        profiles = self._document.get('profiles')
        return profiles if isinstance(profiles, dict) else {}

    def list(self, profile_id):
        with self._lock:
            rows = self._profiles().get(profile_id) if profile_id else None
            rows = rows if isinstance(rows, dict) else {}
            result = {'preferences': [], 'learned': []}
            for key in result:
                entries = rows.get(key)
                if not isinstance(entries, list):
                    continue
                fields = ('id', 'text') if key == 'preferences' else ('id', 'topic', 'summary', 'source', 'updated_at')
                result[key] = [{field: entry[field] for field in fields} for entry in entries[:MAX_ENTRIES]
                               if isinstance(entry, dict) and all(isinstance(entry.get(field), str) for field in fields)]
            return result

    def counts(self, profile_id):
        return {key: len(rows) for key, rows in self.list(profile_id).items()}

    def _commit(self, profile_id, rows):
        # Any pre-profile legacy data stays on disk and is never assigned to a different account.
        document = {**self._document, 'schema': 1, 'profiles': {**self._profiles(), profile_id: rows}}
        if not self.store.write(MEMORY_FILE, document):
            raise OSError('Não foi possível salvar a memória do Coach IA.')
        self._document = document
        return copy.deepcopy(rows)

    @staticmethod
    def _require_profile(profile_id):
        if not isinstance(profile_id, str) or not profile_id:
            raise ValueError('Selecione uma conta Riot para editar a memória do Coach IA.')

    def add_preference(self, profile_id, text):
        self._require_profile(profile_id)
        if not isinstance(text, str) or len(text) > 240 or not (text := compact_text(text, 240)):
            raise ValueError('Escreva uma preferência de jogo de até 240 caracteres.')
        with self._lock:
            rows = self.list(profile_id)
            preferences = rows['preferences']
            if any(row['text'].casefold() == text.casefold() for row in preferences):
                return rows
            if len(preferences) >= MAX_ENTRIES:
                raise ValueError('Você atingiu 20 preferências. Remova uma antes de salvar outra.')
            preferences.insert(0, {'id': str(uuid.uuid4()), 'text': text})
            return self._commit(profile_id, rows)

    def learn(self, profile_id, topic, summary, source):
        self._require_profile(profile_id)
        topic, summary = _usable_text(topic, 64), _usable_text(summary, 240)
        if not topic or not summary or not isinstance(source, str) or source not in SOURCES:
            return False
        with self._lock:
            rows = self.list(profile_id)
            if any(row['topic'].casefold() == topic.casefold() and row['summary'].casefold() == summary.casefold()
                   for row in rows['learned']):
                return False
            rows['learned'] = [{'id': str(uuid.uuid4()), 'topic': topic, 'summary': summary, 'source': source,
                                'updated_at': datetime.now(timezone.utc).isoformat()}, *rows['learned'][:MAX_ENTRIES-1]]
            self._commit(profile_id, rows)
            return True

    def delete(self, profile_id, *, entry_id=None, scope=None):
        self._require_profile(profile_id)
        if entry_id is not None:
            if scope is not None or not isinstance(entry_id, str) or len(entry_id) > 100:
                raise ValueError('Escolha uma entrada válida da memória.')
        elif scope not in ('learned', 'all'):
            raise ValueError('Escolha os aprendizados ou toda a memória para limpar.')
        with self._lock:
            rows = self.list(profile_id)
            changed = {key: [] if scope == 'all' or scope == key else [row for row in values if row['id'] != entry_id]
                       for key, values in rows.items()}
            return self._commit(profile_id, changed) if changed != rows else rows

    def memory_slice(self, profile_id, matchup_notes=None, own_champion_id=None, enemy_ids=()):
        if not profile_id:
            return {}
        memory = self.list(profile_id)
        preferences = [text for row in memory['preferences'] if (text := _usable_text(row['text'], 240))][:8]
        learned = [{'topic': topic, 'summary': summary} for row in memory['learned']
                   if (topic := _usable_text(row['topic'], 64)) and (summary := _usable_text(row['summary'], 240))][:8]
        matchup = []
        enemies = {identifier for identifier in enemy_ids if type(identifier) is int and 1 <= identifier <= 10000}
        if matchup_notes is not None and enemies:
            try:
                notes = matchup_notes.list()
            except OSError:
                notes = []
            for row in notes:
                own, opponent = row['own_champion_id'], row['opponent_champion_id']
                if opponent in enemies and (own is None or own == own_champion_id) and (text := _usable_text(row['note'], 240)):
                    matchup.append({'opponent': opponent, 'note': text, **({'own_champion': own} if own else {})})
                    if len(matchup) == 5:
                        break
        result = {'preferences': preferences, 'learned': learned, 'matchup_notes': matchup}
        while len(json.dumps(result, ensure_ascii=False, separators=(',', ':')).encode('utf-8')) > SLICE_LIMIT:
            next(values for values in (learned, preferences, matchup) if values).pop()
        return {key: items for key, items in result.items() if items}
