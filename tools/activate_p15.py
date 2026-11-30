"""Project the reviewed local P15 batches into the Companion's read-only catalog."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
P15 = ROOT / '.work/p15-ficha-campeoes'
DELTA = ROOT / '.work/p15-1-cobertura/delta-p15-1.json'
PURCHASE = ROOT / '.work/p15-2-ordem-compra/ordens-p15-2.json'
DATA = ROOT / 'offline-data/build-patches'
STATS = ('mesma_rota', 'adversarios_outras_funcoes', 'duplas_mesma_rota')


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def asset(url, expected):
    parsed = urlsplit(url)
    assert parsed.scheme == 'https' and parsed.netloc == 'ddragon.leagueoflegends.com'
    assert not parsed.query and not parsed.fragment and re.fullmatch(expected, parsed.path)
    return parsed.path


def project():
    inventory, refs, stats = (read(P15 / name) for name in (
        'inventario.json', 'referencias.json', 'estatisticas-contrato.json'))
    pointer = read(DATA / 'current.json')
    package_path = DATA / pointer['file']
    package = read(package_path)
    patch, version = inventory['patch'], inventory['data_dragon']
    sha = digest(package_path)
    assert sha == pointer['sha256'] == inventory['package_sha256']
    assert refs['patch'] == patch == package['package']['patch'] and refs['data_dragon'] == version
    assert stats['schema'] == 1 and stats['registros'] == [] and set(stats['compatibilidade']) == {
        'mesma_rota', 'adversario_outra_funcao', 'dupla_mesma_rota'}
    # Check inputs used by the projection, separately from the editable source paths in the inventory.
    for key, path in {
        'dd_itens': ROOT / '.work/item-16.22.1-source.json',
        'dd_campeoes': P15 / 'fontes/championFull-16.22.1-pt_BR.json',
        'item_details': DATA / f'item-details-{patch}.json',
        'p14_1_ativada': DATA / 'flexible-builds.json',
        'comparacoes_d08_5_7': DATA / 'purchase-comparisons.json',
    }.items():
        assert digest(path) == inventory['fontes'][key]['sha256'], key
    source = read(ROOT / '.work/item-16.22.1-source.json')
    assert source['version'] == version
    mid_boots = {i: int(source['data'][str(i)]['from'][0])
                 for i in (3168, 3170, 3171, 3172, 3173, 3174, 3175)}
    assert mid_boots[3172] == 3006 and all(source['data'][str(i)]['maps']['11'] and
        'Boots' in source['data'][str(origin)]['tags'] for i, origin in mid_boots.items())
    final_support = {int(id_) for id_ in source['data']['3867']['into']}
    details = {row['id']: row for row in read(DATA / f'item-details-{patch}.json')['items']}
    item_ids = {row['id'] for row in package['items']}
    active = {row['id']: row for row in package['package']['builds']}
    champions = {row['id']: row['key'] for row in package['champions']}
    cards, seen = {}, set()
    counts = Counter()
    pending = {'boots': {}, 'boots_3172': [], 'support': []}
    for index in inventory['campeoes']:
        cid, key = index['champion_id'], index['key']
        assert champions[cid] == key and cid not in cards
        assert index['lote'] == f'lotes/{cid:03d}-{key}.json'
        lot = read(P15 / index['lote'])
        assert (lot['schema'], lot['patch'], lot['data_dragon'], lot['package_sha256']) == (1, patch, version, sha)
        champ = lot['campeao']
        assert (champ['id'], champ['key']) == (cid, key)
        kit = champ['habilidades']
        skills = {}
        for entry in kit['entradas']:
            slot = entry['slot']
            kind = 'passive' if slot == 'P' else 'spell'
            assert slot in 'PQWER' and slot not in skills
            skills[slot] = {
                'name': entry['nome'], 'description': entry['descricao_curta'],
                'asset': asset(entry['icone_url'], rf'/cdn/{re.escape(version)}/img/{kind}/[A-Za-z0-9_]+\.png'),
            }
        assert set(skills) == set('PQWER')
        skins = {}
        for skin in champ['skins']:
            number = skin['numero']
            assert type(number) is int and number >= 0 and str(number) not in skins
            skins[str(number)] = {
                'name': skin['nome_pt_br'],
                **{kind: asset(skin[f'{kind}_url'], rf'/cdn/img/champion/{kind}/{re.escape(key)}_{number}\.jpg')
                   for kind in ('loading', 'splash')},
            }
        card = {'skills': skills, 'special': kit['regra_especial_pontos_ou_kit'], 'skins': skins, 'variants': {}}
        roles = set()
        for role_block in lot['funcoes']:
            role = role_block['role']
            assert role not in roles and role_block['mode'] == 'RIFT'
            roles.add(role)
            counts['roles'] += 1
            stats_block = role_block['estatisticas']
            assert stats_block['id'] == f'{cid}/{role}/RIFT/{patch}' and not any(stats_block[name] for name in STATS)
            for row in role_block['variantes']:
                bid = row['id']
                assert bid not in seen and (row['champion_id'], row['role'], row['mode'], row['patch']) == (cid, role, 'RIFT', patch)
                build = active[bid]
                assert all(row[k] == build[k] for k in ('id', 'champion_id', 'role', 'mode', 'patch', 'primary', 'secondary', 'runes', 'items'))
                assert all(str(i) in refs['runas'] for i in row['runes']) and all(str(row[k]) in refs['estilos'] for k in ('primary', 'secondary'))
                seen.add(bid)
                block = {'role': role}
                boot, = build['items']['boots']
                dd_boot = source['data'][str(boot)]
                if boot in mid_boots and role == 'MID':
                    block['boot_evolution_from'] = mid_boots[boot]
                    if boot == 3172:
                        pending['boots_3172'].append(bid)
                elif (not dd_boot['maps'].get('11') or dd_boot.get('consumed') or
                      boot in mid_boots or 'Boots' not in dd_boot['tags'] or not details.get(boot, {}).get('boots')):
                    block['invalid_boot'] = boot
                    pending['boots'][bid] = boot
                mission = row['missao_suporte']
                assert mission['vagas_reservadas'] == (role == 'SUPPORT')
                mission_id = mission.get('item_id')
                if mission_id:
                    assert role == 'SUPPORT' and mission_id in final_support & item_ids
                    assert mission['status'] == 'revisao_editorial_documental'
                    block['mission'] = {'id': mission_id, 'note': mission['motivo']}
                    counts['missions'] += 1
                elif role == 'SUPPORT':
                    pending['support'].append(bid)
                info = row['previa_build_final']
                base = [boot, *build['items']['core'], *build['items']['complement']]
                assert info['base_item_ids'] == base and len(base) == 4
                reviewed = row['adicoes_revisadas']
                available = {opt['item_id'] for opt in reviewed.get('items', [])}
                counts['additions'] += len(available)
                counts['addition_variants'] += bool(available)
                counts['pairs'] += len(reviewed.get('approved_pairs', []))
                swaps = {(swap['replaces'], swap['item_id'])
                         for swap in row['comparacoes_com_item_da_base'].get('replacements', [])}
                counts['swaps'] += len(swaps)

                def preview(choice):
                    changes = {s['replaces']: s['item_id'] for s in choice['trocas']}
                    adds = choice['adicoes']
                    assert set(changes.items()) <= swaps and set(adds) <= available
                    if len(adds) == 2:
                        assert any(set(adds) == set(pair['item_ids']) for pair in reviewed['approved_pairs'])
                    expected = [changes.get(i, i) if i != block.get('invalid_boot') else None for i in base]
                    expected += adds + [None] * (2 - mission['vagas_reservadas'] - len(adds))
                    if role == 'SUPPORT':
                        expected.append(mission_id)
                    assert expected == choice['slots'] and len(expected) == 6
                    assert all(i is None or i in item_ids for i in expected)
                    assert sum(i is not None for i in expected) == len(set(filter(None, expected)))
                    return expected

                block['base'] = preview(info['preview_base'])
                block['initial'] = preview(info['preview_default'])
                combinations = [{'slots': preview(choice), 'swaps': [s['item_id'] for s in choice['trocas']],
                                 'adds': choice['adicoes']} for choice in info['combinacoes_revisadas']]
                if combinations:
                    block['combinations'] = combinations
                    if not all(block['initial']) and all(block['base'][:4]):
                        complete = next((c['slots'] for c in combinations if all(c['slots'])), None)
                        if complete:
                            block['initial'] = complete
                counts['six_items'] += all(block['initial'])
                profile_id = row['ordem_habilidades']['perfil_id']
                if profile_id:
                    profile = refs['perfis_habilidades'][profile_id]
                    scope = profile['escopo']
                    assert (scope == 'variante' and profile_id == bid or
                            scope == 'funcao' and profile_id == f'{key.lower()}_{role.lower()}')
                    assert profile['status'] == row['ordem_habilidades']['status'] == 'proposta_editorial_documentada'
                    steps = profile['ordem']
                    assert [step['nivel'] for step in steps] == list(range(1, 19)) and all(step['ponto'] in 'QWER' for step in steps)
                    assert Counter(step['ponto'] for step in steps) == {'Q': 5, 'W': 5, 'E': 5, 'R': 3}
                    assert [step['nivel'] for step in steps if step['ponto'] == 'R'] == [6, 11, 16]
                    block['order'] = {'scope': scope, 'levels': [step['ponto'] for step in steps],
                                      'reason': profile['justificativa']}
                    counts['orders'] += 1
                card['variants'][bid] = block
        assert roles == set(index['funcoes']) and len(card['variants']) == index['variantes']
        cards[cid] = card
        counts['skills'] += len(skills)
        counts['skins'] += len(skins)
    assert seen == set(active) and set(cards) == set(champions)
    runes = refs['runas'] | refs['estilos']
    assert all(re.fullmatch(r'/lol-game-data/assets/v1/perk-images/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+\.png',
                            row['icone_cliente_ref']) for row in runes.values())
    return {'schema': 1, 'patch': patch, 'package_sha256': sha, 'stats_groups': STATS, 'asset_version': version,
            'rune_assets': {key: row['icone_cliente_ref'] for key, row in runes.items()},
            'rune_names': {key: row['nome_pt_br'] for key, row in (refs['runas'] | refs['estilos']).items()},
            'champions': cards, 'counts': dict(counts), 'pending': pending}


def encoded(data):
    return (json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\r\n').encode('utf-8')


def integrate_coverage(projection, delta):
    """Apply one reviewed delta to a freshly reconstructed P15 baseline."""
    patch, version = projection['patch'], projection['asset_version']
    assert (delta['schema'], delta['patch'], delta['data_dragon'], delta['modo'], delta['package_sha256']) == (
        1, patch, version, 'RIFT', projection['package_sha256'])
    sources = delta['fontes']
    for name, source in sources.items():
        if name == 'projecao_d08_5_11':
            assert hashlib.sha256(encoded(projection)).hexdigest() == source['sha256'], name
        elif 'arquivo' in source:
            path = (ROOT / source['arquivo']).resolve()
            assert path.is_relative_to(ROOT) and digest(path) == source['sha256'], name
    pointer = read(DATA / 'current.json')
    package = read(DATA / pointer['file'])
    builds = {row['id']: row for row in package['package']['builds']}
    keys = {row['id']: row['key'] for row in package['champions']}
    item_ids = {row['id'] for row in package['items']}
    item_refs = delta['referencias_itens']
    dd = read(ROOT / '.work/item-16.22.1-source.json')['data']
    stats = delta['confrontos_e_duplas']
    assert stats['autorizacao'] == 'ausente' and stats['linhas_antes'] == stats['linhas_depois'] == 0
    seen, used_profiles, evolution_ids = set(), set(), set()
    counts = Counter()

    def valid_sources(names):
        return bool(names) and all(name in sources for name in names)

    def evolutions(rows, slots, bid):
        result = []
        for row in rows:
            original, final = row['base_item_id'], row['final_item_id']
            item = dd[str(final)]
            assert original in slots and item['specialRecipe'] == original and item['maps'].get('11'), bid
            assert item['gold']['purchasable'] is False, bid
            assert final not in slots and row['condicao'] and row['fonte'] == 'dd_itens', bid
            evolution_ids.add(final)
            result.append({**row, 'name': item['name']})
        return result

    for row in delta['registros']:
        bid, cid, role = row['build_id'], row['champion_id'], row['role']
        build = builds[bid]
        assert bid not in seen and (cid, role, row['mode'], row['patch']) == (
            build['champion_id'], build['role'], 'RIFT', patch), bid
        assert build['mode'] == 'RIFT' and build['patch'] == patch, bid
        seen.add(bid)
        card = projection['champions'][cid]['variants'][bid]
        original = [*build['items']['boots'], *build['items']['core'], *build['items']['complement']]
        assert card['role'] == role and row['referencia_base_original_ids'] == original, bid
        changes = row['alteracoes']
        assert changes and set(changes) <= {'bota', 'missao_suporte', 'ajuste_da_previa_base', 'combinacoes_adicionadas', 'ordem_habilidades'}, bid
        before = card['base'].copy()
        slots = before.copy()
        corrections = {}
        if boot := changes.get('bota'):
            new = boot['depois']
            item = dd[str(new)]
            assert boot['antes'] == card.get('invalid_boot') == original[0] and new in item_ids, bid
            assert item['maps'].get('11') and 'Boots' in item['tags'] and not item.get('consumed'), bid
            assert boot['status'] == 'correcao_editorial' and boot['justificativa'] and valid_sources(boot['fontes']), bid
            for sibling in boot['variantes_referencia']:
                assert (builds[sibling]['champion_id'], builds[sibling]['role']) == (cid, role), bid
            corrections[0] = slots[0] = new
            card['boot_correction'] = {'from': boot['antes'], 'note': boot['justificativa'], 'sources': boot['fontes']}
            del card['invalid_boot']
            del projection['pending']['boots'][bid]
            counts['boots'] += 1
        if mission := changes.get('missao_suporte'):
            new = mission['item_id']
            assert role == 'SUPPORT' and 'mission' not in card and mission['antes'] is None and new in item_ids, bid
            assert mission['item_origem_id'] == 3867 and str(new) in dd['3867']['into'], bid
            assert mission['status'] == 'revisao_editorial_documental' and valid_sources(mission['fontes']), bid
            assert mission['gatilho_e_contexto'] and mission['condicao'], bid
            corrections[5] = slots[5] = new
            card['mission'] = {'id': new, 'note': mission['gatilho_e_contexto'], 'condition': mission['condicao'],
                               'sources': mission['fontes']}
            projection['pending']['support'].remove(bid)
            counts['missions'] += 1
        if adjustment := changes.get('ajuste_da_previa_base'):
            assert adjustment['antes'] == before and adjustment['depois'] == slots and adjustment['ordem_de_compra'] is None, bid
            card['base_evolutions'] = evolutions(adjustment['evolucoes_condicionais'], slots, bid)
        else:
            assert not corrections, bid
        card['base'] = slots
        existing = card.get('combinations', [])
        for selection in [card['initial'], *(choice['slots'] for choice in existing)]:
            for position, item in corrections.items():
                assert selection[position] == before[position], bid
                selection[position] = item
        combinations = list(existing)
        known = {tuple(choice['slots']) for choice in existing}
        for combo in changes.get('combinacoes_adicionadas', []):
            addition = combo['adicoes_ids']
            assert set(addition) <= set(build['items']['situational']) and len(addition) == (1 if role == 'SUPPORT' else 2), bid
            final = [*slots[:4], *addition, *([slots[5]] if role == 'SUPPORT' else [])]
            assert final == combo['slots'] and len(set(final)) == 6 and set(final) <= item_ids, bid
            assert combo['status'] == 'revisao_editorial_documental' and combo['seis_preenchidos'], bid
            assert combo['condicao_conjunta'] and valid_sources(combo['fontes']) and tuple(final) not in known, bid
            assert all(str(item) in item_refs for item in combo['efeitos_item_ref_ids']), bid
            if sibling := combo['variante_fonte']:
                other = builds[sibling]
                assert (other['champion_id'], other['role'], other['mode'], other['patch']) == (cid, role, 'RIFT', patch), bid
                assert [*other['items']['boots'], *other['items']['core'], *other['items']['complement']] == slots[:4], bid
            combinations.append({'slots': final, 'swaps': [], 'adds': addition, 'condition': combo['condicao_conjunta'],
                                 'sources': combo['fontes'], 'source_variant': sibling,
                                 'evolutions': evolutions(combo['evolucoes_condicionais'], final, bid)})
            known.add(tuple(final))
            counts['combinations'] += 1
        if combinations:
            card['combinations'] = combinations
            if not all(card['initial']):
                card['initial'] = next((choice['slots'] for choice in combinations if all(choice['slots'])), card['initial'])
        if link := changes.get('ordem_habilidades'):
            profile_id = link['perfil_id']
            profile = delta['perfis_habilidades_novos'][profile_id]
            used_profiles.add(profile_id)
            assert 'order' not in card and link['antes'] is None and link['escopo'] == profile['escopo'] == 'funcao', bid
            assert (profile['campeao'], profile['role']) == (keys[cid], role), bid
            assert link['status'] == profile['status'] == 'proposta_editorial_documentada' and profile['fonte'] == 'dd_campeoes', bid
            steps = profile['ordem']
            assert [step['nivel'] for step in steps] == list(range(1, 19)), bid
            levels = [step['ponto'] for step in steps]
            assert Counter(levels) == {'Q': 5, 'W': 5, 'E': 5, 'R': 3}, bid
            assert [i for i, point in enumerate(levels, 1) if point == 'R'] == profile['regras']['R'] == [6, 11, 16], bid
            for level, point in enumerate(levels, 1):
                assert point == 'R' or levels[:level].count(point) <= (level + 1) // 2, bid
            card['order'] = {'scope': 'funcao', 'levels': levels, 'reason': profile['justificativa'], 'profile_id': profile_id}
            counts['orders'] += 1

    coverage = delta['cobertura']
    total = coverage['total']
    cards = {bid: card for champion in projection['champions'].values() for bid, card in champion['variants'].items()}
    missing = {'habilidades': {bid for bid, card in cards.items() if 'order' not in card},
               'seis': {bid for bid, card in cards.items() if not all(card['initial'])}}
    assert set(missing) == set(delta['lacunas_ids']), set(delta['lacunas_ids'])
    for key, ids in missing.items():
        assert ids == set(delta['lacunas_ids'][key]), (key, ids ^ set(delta['lacunas_ids'][key]))
    assert used_profiles == set(delta['perfis_habilidades_novos']) and len(used_profiles) == coverage['perfis_novos']
    assert (len(cards), len(seen), counts['combinations']) == (total['variantes'], total['revisadas_no_delta'], coverage['novas_combinacoes'])
    assert len(cards) - len(projection['pending']['boots']) == total['bota_depois']
    assert sum('mission' in card for card in cards.values()) == total['missao_depois']
    assert len(cards) - len(missing['habilidades']) == total['habilidades_depois']
    assert len(cards) - len(missing['seis']) == total['seis_depois']
    for role, expected in coverage['por_funcao'].items():
        group = {bid: card for bid, card in cards.items() if card['role'] == role}
        assert (len(group), len(seen & group.keys()), sum(bool(card['base'][0]) for card in group.values()),
                len(group.keys() - missing['habilidades']), len(group.keys() - missing['seis'])) == (
            expected['variantes'], expected['revisadas_no_delta'], expected['bota_depois'],
            expected['habilidades_depois'], expected['seis_depois']), role
    assert counts['boots'] == total['bota_depois'] - total['bota_antes']
    assert counts['missions'] == total['missao_depois'] - total['missao_antes']
    assert counts['orders'] == total['habilidades_depois'] - total['habilidades_antes']
    projection['counts'].update(six_items=total['seis_depois'], orders=total['habilidades_depois'], missions=total['missao_depois'])
    projection['p15_1'] = {'counts': dict(counts), 'variants': len(seen), 'profiles': len(used_profiles)}
    projection['evolution_item_ids'] = sorted(evolution_ids)
    return projection


def project_coverage():
    return integrate_coverage(project(), read(DELTA))


def integrate_purchase_orders(projection, batch):
    """Join editorial purchase sequences to the P15.1 variant and exact preview slots."""
    patch, version = projection['patch'], projection['asset_version']
    assert (batch['schema'], batch['patch'], batch['data_dragon'], batch['mode'], batch['package_sha256']) == (
        1, patch, version, 'RIFT', projection['package_sha256'])
    assert batch['historico']['linhas'] == 0 and 'p15_1' in projection
    for key, source in batch['fontes'].items():
        if 'arquivo' in source:
            path = (ROOT / source['arquivo']).resolve()
            assert path.is_relative_to(ROOT) and digest(path) == source['sha256'], key
    dd = read(ROOT / '.work/item-16.22.1-source.json')['data']
    recipes = batch['receitas']
    names = {int(id_): dd[id_]['name'] for id_ in recipes if id_.isdigit() and dd.get(id_, {}).get('maps', {}).get('11')}
    pointer = read(DATA / 'current.json')
    builds = {row['id']: row for row in read(DATA / pointer['file'])['package']['builds']}
    counts = Counter()
    issues = []
    copies = Counter(row.get('build_id') for row in batch['registros'])
    baseline_sha256 = hashlib.sha256(encoded(projection)).hexdigest()

    def require(valid, reason):
        if not valid:
            raise ValueError(reason)

    def images(ids, used):
        require(all(type(id_) is int and id_ in names for id_ in ids), 'item_sem_referencia_rift')
        used.update(ids)
        return ids

    for row in batch['registros']:
        bid = row.get('build_id')
        used = set()
        try:
            require(copies[bid] == 1, 'id_duplicado')
            build = builds.get(bid)
            require(build and (row['champion_id'], row['role'], row['mode'], row['patch']) ==
                    (build['champion_id'], build['role'], build['mode'], build['patch']), 'variante_incompativel')
            cid, role = row['champion_id'], row['role']
            variant = projection['champions'][cid]['variants'][bid]
            expected = variant['base']
            require(row['escopo_ordem'] == 'variante' and row['alvos_base_conforme_catalogo_ids'] == expected[1:4],
                    'base_incompativel')
            opening, boots = row['abertura'], row['bota']
            require(opening['ids_registrados'] == build['items']['starter'], 'abertura_de_outra_variante')
            opening_ids = images(opening['ids'] or [], used)
            alternatives = [{'ids': images(option['ids'], used), 'condition': option['condicao']} for option in opening['opcoes']]
            require(boots['referencia_funcao'] == role and boots['alvo_catalogado_id'] == expected[0], 'bota_incompativel')
            boot_ids = images([boots['inicial_id'], boots['evolucao_compra_id']], used)
            auto = boots['excecao_evolucao_automatico']
            if auto:
                require(role == 'MID' and auto['para_id'] == expected[0] and auto['a_partir_de_id'] == boot_ids[1],
                        'evolucao_de_bota_incompativel')
                images([auto['para_id']], used)
            mission_block = row['missao_suporte']
            require(bool(mission_block) == (role == 'SUPPORT'), 'missao_de_outra_funcao')
            mission = None
            if mission_block:
                require(mission_block['escolha_evolucao_id'] == expected[5] == variant['mission']['id'],
                        'evolucao_de_suporte_incompativel')
                mission = {'ids': images([mission_block['atlas_compra_id'], *mission_block['progresso_ids'],
                                         mission_block['escolha_evolucao_id']], used),
                           'when': mission_block['quando_escolher']}
            routes = {}
            for route in row['rotas_editoriais']:
                key, order = route['id'], route['ordem_itens_completos_ids']
                require(key not in routes and order and route['primeiro_item_completo_id'] == order[0] and
                        sorted(order) == sorted(expected[1:4]) and route['condicao'], 'sequencia_base_incompativel')
                components = [{'id': images([item['id']], used)[0], 'when': item['criterio']}
                              for item in route['componentes_primeiro_retorno']]
                advances = [{'ids': images([item['id'], item['destino_id']], used), 'when': item['quando']}
                            for item in route['compras_adiantadas_condicionais'] if not item['ja_inicial']]
                routes[key] = {'ids': images(order, used), 'condition': route['condicao'], 'preferred': route['preferencial'],
                               'components': components, 'advances': advances}
        except (KeyError, TypeError, ValueError) as error:
            issues.append({'id': bid, 'reason': str(error)})
            continue

        deviations = {}
        slots_available = {tuple(combo['slots']): set(combo['adds']) for combo in variant.get('combinations', [])}
        for deviation in row['desvios_revisados']:
            slots = ()
            candidate_icons = set()
            try:
                slots = tuple(deviation['slots_previstos_ids'])
                require(slots in slots_available and slots not in deviations and
                        set(deviation['adicoes_ids']) == slots_available[slots], 'combinacao_incompativel')
                valid_items = {item for item in slots[1:5] if item is not None}
                if role != 'SUPPORT' and slots[5] is not None:
                    valid_items.add(slots[5])
                sequences = []
                for sequence in deviation.get('sequencias_por_rota', []):
                    ids = sequence['compras_completas_sem_bota_ids']
                    require(sequence['rota_id'] in routes and set(ids) == valid_items and len(ids) == len(valid_items) and
                            sequence['missao_separada_id'] == (expected[5] if role == 'SUPPORT' else None),
                            'sequencia_de_combinacao_incompativel')
                    boot_id = sequence['bota_compra_id']
                    require(boot_id == (boot_ids[1] if slots[0] == expected[0] else slots[0]), 'bota_de_combinacao_incompativel')
                    sequences.append({'route': sequence['rota_id'], 'ids': images(ids, candidate_icons),
                                      'condition': sequence['condicao_ordem_adicoes'], 'boot': images([boot_id], candidate_icons)[0]})
                steps = []
                for step in deviation.get('desvio_componentes', []):
                    require({step['destino_id'], step['antes_de_id']} <= valid_items, 'adiantamento_de_outra_combinacao')
                    steps.append({'ids': images([step['id'], step['destino_id'], step['antes_de_id']], candidate_icons),
                                  'when': step['condicao']})
                if step := deviation.get('desvio_antecipar'):
                    require({step['item_id'], step['antes_de_id']} <= valid_items, 'adiantamento_de_outra_combinacao')
                    steps.append({'ids': images([*step['componente_ids'], step['item_id'], step['antes_de_id']], candidate_icons),
                                  'when': ' '.join([step['condicao'], step['retomar']])})
                deviations[slots] = {'slots': slots, 'condition': deviation['condicao'],
                                     'sequences': sequences, 'advances': steps}
                used.update(candidate_icons)
            except (KeyError, TypeError, ValueError) as error:
                issues.append({'id': bid, 'slots': slots, 'reason': str(error)})
        variant['purchase'] = {
            'opening': {'ids': opening_ids, 'note': opening['motivo'], 'alternatives': alternatives},
            'boots': {'ids': boot_ids, 'condition': boots['condicao_evolucao'], 'rune': boots['aviso_runa'],
                      'timing': boots['posicao_editorial'], 'automatic': auto['para_id'] if auto else None},
            'mission': mission, 'routes': routes, 'deviations': list(deviations.values()), 'asset_ids': sorted(used),
        }
        counts.update(variants=1, opening=bool(opening_ids), base=bool(routes),
                      preferred=any(route['preferred'] for route in routes.values()),
                      six=any(all(slots) and change['sequences'] for slots, change in deviations.items()),
                      deviations=len(deviations))
    issues.extend({'id': bid, 'reason': 'variante_ausente_no_lote'} for bid in sorted(builds.keys() - copies.keys()))
    projection['p15_2'] = {'counts': dict(counts), 'issues': issues, 'baseline_sha256': baseline_sha256}
    projection['purchase_item_names'] = names
    return projection


def project_active():
    return integrate_purchase_orders(project_coverage(), read(PURCHASE))


if __name__ == '__main__':
    result = project_active()
    path = DATA / 'champion-cards-p15.json'
    path.write_bytes(encoded(result))
    print(result['counts'])
    print(result['p15_2'])
