"""Alternativas ARAM derivadas das escolhas editoriais por campeão."""
import copy
import re
from build_sanitizer import clean_loadout


def catalog(rift_builds, rules=None):
    result, seen = [], set()
    for base in rift_builds:
        champion = base['champion_id']
        if champion in seen or base.get('mode') != 'RIFT':
            continue
        seen.add(champion)
        row = copy.deepcopy(base)
        core = [6696 if item == 6697 else item for item in row['build']['core_ids']]
        starter = [1056, 2003] if row['runes']['primaryStyleId'] in (8100, 8200, 8300) and any(item in core for item in (3115, 6653, 4645, 2503, 3100)) else [1055, 2003]
        style = row['name'].replace(row['champion_name'], '').strip()
        style = re.sub(r'\b(?:Top|Mid|Selva|Suporte|Jungle|ADC)\b', '', style, flags=re.IGNORECASE).strip() or 'Alternativo'
        magic = any(item in core for item in (3115, 6653, 4645, 2503, 3100, 3089))
        summary = ('Explora dano mágico e habilidades em lutas de equipe.' if magic else
                   'Combina ataques e itens para experimentar lutas em equipe.')
        row.update(id='aram-fun-' + str(champion), name=row['champion_name'] + ' · ARAM ' + style,
                   summary=summary,
                   mode='ARAM', role='ARAM', source='catalog')
        row['build']['starter_ids'] = starter
        row['build']['core_ids'] = core
        cleaned = clean_loadout(row, rules)
        if cleaned is not None:
            result.append(cleaned)
    return result
