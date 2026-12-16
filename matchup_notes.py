"""Personal champion matchup reminders stored locally."""

from datetime import datetime, timezone
import re
import threading


FILE_NAME = 'matchup_notes.json'
MAX_NOTES = 500
MAX_NOTE_LENGTH = 600
DIFFICULTIES = {'', 'easy', 'even', 'hard', 'ban'}
NOTE_ID = re.compile(r'(?:any|[1-9][0-9]{0,6}):[1-9][0-9]{0,6}')


def _champion_id(value):
    return type(value) is int and 0 < value <= 9_999_999


def _validated_note(data):
    own = data.get('own_champion_id')
    opponent = data.get('opponent_champion_id')
    if (own is not None and not _champion_id(own)) or not _champion_id(opponent) or own == opponent:
        raise ValueError('Escolha um adversário diferente do seu campeão para a nota específica.')
    difficulty = data.get('difficulty', '')
    if not isinstance(difficulty, str) or difficulty not in DIFFICULTIES:
        raise ValueError('Escolha uma dificuldade válida.')
    note = data.get('note')
    if not isinstance(note, str):
        raise ValueError('Escreva uma nota antes de salvar.')
    note = note.replace('\r\n', '\n').replace('\r', '\n').replace('\t', ' ')
    note = ''.join(char for char in note if char == '\n' or char.isprintable()).strip()
    if not 1 <= len(note) <= MAX_NOTE_LENGTH:
        raise ValueError('Escreva uma nota de até 600 caracteres.')
    note_id = f'{own if own is not None else "any"}:{opponent}'
    if 'id' in data and data['id'] != note_id:
        raise ValueError('A nota não corresponde aos campeões informados.')
    return {'id': note_id, 'own_champion_id': own, 'opponent_champion_id': opponent,
            'difficulty': difficulty, 'note': note}


class MatchupNotes:
    def __init__(self, store):
        self.store = store
        self.lock = threading.Lock()
        self._notes = self._load()

    def _load(self):
        rows = self.store.read(FILE_NAME, [])
        notes = {}
        try:
            if not isinstance(rows, list) or len(rows) > MAX_NOTES:
                raise ValueError
            for row in rows:
                if not isinstance(row, dict):
                    raise ValueError
                note = _validated_note(row)
                timestamp = datetime.fromisoformat(row['updated_at'])
                if timestamp.tzinfo is None or note['id'] in notes:
                    raise ValueError
                note['updated_at'] = timestamp.astimezone(timezone.utc).isoformat(timespec='microseconds')
                notes[note['id']] = note
        except (KeyError, OverflowError, TypeError, ValueError):
            self.store.warning = 'O arquivo de notas de matchup tem formato inválido e foi preservado.'
            return None
        return notes

    def _require_notes(self):
        if self._notes is None:
            raise OSError('Não foi possível ler o arquivo de notas de matchup.')

    @staticmethod
    def _ordered(notes):
        return sorted(notes.values(), key=lambda note: note['updated_at'], reverse=True)

    def list(self):
        with self.lock:
            self._require_notes()
            return self._ordered(self._notes)

    def _commit(self, notes):
        ordered = self._ordered(notes)
        if not self.store.write(FILE_NAME, ordered):
            raise OSError('Não foi possível salvar as notas de matchup neste computador.')
        self._notes = notes
        return ordered

    def save(self, data):
        note = _validated_note(data)
        with self.lock:
            self._require_notes()
            if len(self._notes) >= MAX_NOTES and note['id'] not in self._notes:
                raise ValueError('Você atingiu o limite de 500 notas. Exclua uma antes de criar outra.')
            note['updated_at'] = datetime.now(timezone.utc).isoformat(timespec='microseconds')
            return note, self._commit({**self._notes, note['id']: note})

    def delete(self, note_id):
        if not isinstance(note_id, str) or not NOTE_ID.fullmatch(note_id):
            raise ValueError('Escolha uma nota para excluir.')
        with self.lock:
            self._require_notes()
            if note_id not in self._notes:
                return self._ordered(self._notes)
            notes = self._notes.copy()
            del notes[note_id]
            return self._commit(notes)
