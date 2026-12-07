"""Curadoria editorial ARAM 16.23.1: 173 campeões × 3 estratégias.

CURATION escolhe explicitamente três identidades por campeão. BLUEPRINTS
centraliza receitas e PAGES centraliza páginas completas, para revisão por patch.
Principal é a referência editorial de entrada, não uma alegação de maior winrate.
Não há estatísticas inventadas. Alternativas criativas dependem de composição.
Fontes de consulta: Data Dragon 16.23.1 (mapa 12), OP.GG ARAM 16.23 e
https://www.aramonly.com/guide/ (estilos; adaptar itens ao patch fixado acima).
"""
import copy
from build_sanitizer import clean_complete

PATCH = '16.23.1'
CHAMPIONS = {54: 'Malphite', 21: 'Miss Fortune', 102: 'Shyvana', 75: 'Nasus', 29: 'Twitch', 412: 'Thresh', 111: 'Nautilus', 17: 'Teemo', 89: 'Leona', 53: 'Blitzcrank', 98: 'Shen', 432: 'Bardo', 145: "Kai'Sa", 14: 'Sion', 43: 'Karma', 96: "Kog'Maw", 25: 'Morgana', 63: 'Brand', 266: 'Aatrox', 103: 'Ahri', 84: 'Akali', 166: 'Akshan', 12: 'Alistar', 799: 'Ambessa', 32: 'Amumu', 34: 'Anivia', 1: 'Annie', 523: 'Aphelios', 22: 'Ashe', 136: 'Aurelion Sol', 893: 'Aurora', 268: 'Azir', 200: "Bel'Veth", 201: 'Braum', 233: 'Briar', 51: 'Caitlyn', 164: 'Camille', 69: 'Cassiopeia', 31: "Cho'Gath", 42: 'Corki', 122: 'Darius', 131: 'Diana', 36: 'Dr. Mundo', 119: 'Draven', 245: 'Ekko', 60: 'Elise', 28: 'Evelynn', 81: 'Ezreal', 9: 'Fiddlesticks', 114: 'Fiora', 105: 'Fizz', 3: 'Galio', 41: 'Gangplank', 86: 'Garen', 150: 'Gnar', 79: 'Gragas', 104: 'Graves', 887: 'Gwen', 120: 'Hecarim', 74: 'Heimerdinger', 910: 'Hwei', 420: 'Illaoi', 39: 'Irelia', 427: 'Ivern', 40: 'Janna', 59: 'Jarvan IV', 24: 'Jax', 126: 'Jayce', 202: 'Jhin', 222: 'Jinx', 897: "K'Sante", 429: 'Kalista', 30: 'Karthus', 38: 'Kassadin', 55: 'Katarina', 10: 'Kayle', 141: 'Kayn', 85: 'Kennen', 121: "Kha'Zix", 203: 'Kindred', 240: 'Kled', 7: 'LeBlanc', 64: 'Lee Sin', 876: 'Lillia', 127: 'Lissandra', 805: 'Locke', 236: 'Lucian', 117: 'Lulu', 99: 'Lux', 90: 'Malzahar', 57: 'Maokai', 11: 'Master Yi', 800: 'Mel', 902: 'Milio', 82: 'Mordekaiser', 950: 'Naafiri', 267: 'Nami', 518: 'Neeko', 76: 'Nidalee', 895: 'Nilah', 56: 'Nocturne', 20: 'Nunu e Willump', 2: 'Olaf', 61: 'Orianna', 516: 'Ornn', 80: 'Pantheon', 78: 'Poppy', 555: 'Pyke', 246: 'Qiyana', 133: 'Quinn', 497: 'Rakan', 33: 'Rammus', 421: "Rek'Sai", 526: 'Rell', 888: 'Renata Glasc', 58: 'Renekton', 107: 'Rengar', 92: 'Riven', 68: 'Rumble', 13: 'Ryze', 360: 'Samira', 113: 'Sejuani', 235: 'Senna', 147: 'Seraphine', 875: 'Sett', 35: 'Shaco', 27: 'Singed', 15: 'Sivir', 72: 'Skarner', 901: 'Smolder', 37: 'Sona', 16: 'Soraka', 50: 'Swain', 517: 'Sylas', 134: 'Syndra', 223: 'Tahm Kench', 163: 'Taliyah', 91: 'Talon', 44: 'Taric', 18: 'Tristana', 48: 'Trundle', 23: 'Tryndamere', 4: 'Twisted Fate', 77: 'Udyr', 6: 'Urgot', 110: 'Varus', 67: 'Vayne', 45: 'Veigar', 161: "Vel'Koz", 711: 'Vex', 254: 'Vi', 234: 'Viego', 112: 'Viktor', 8: 'Vladimir', 106: 'Volibear', 19: 'Warwick', 62: 'Wukong', 498: 'Xayah', 101: 'Xerath', 5: 'Xin Zhao', 157: 'Yasuo', 777: 'Yone', 83: 'Yorick', 804: 'Yunara', 350: 'Yuumi', 904: 'Zaahen', 154: 'Zac', 238: 'Zed', 221: 'Zeri', 115: 'Ziggs', 26: 'Zilean', 142: 'Zoe', 143: 'Zyra'}
SKILLS = {1: 'Q > W > E', 2: 'Q > W > E', 3: 'Q > W > E', 4: 'Q > E > W', 5: 'Q > W > E', 6: 'W > Q > E', 7: 'Q > W > E', 8: 'Q > W > E', 9: 'Q > E > W', 10: 'Q > E > W', 11: 'Q > E > W', 12: 'Q > E > W', 13: 'Q > W > E', 14: 'Q > W > E', 15: 'Q > W > E', 16: 'E > Q > W', 17: 'E > Q > W', 18: 'Q > W > E', 19: 'Q > E > W', 20: 'Q > E > W', 21: 'W > Q > E', 22: 'W > Q > E', 23: 'Q > E > W', 24: 'W > E > Q', 25: 'W > Q > E', 26: 'Q > E > W', 27: 'Q > E > W', 28: 'Q > W > E', 29: 'Q > W > E', 30: 'Q > E > W', 31: 'Q > W > E', 32: 'E > W > Q', 33: 'Q > E > W', 34: 'Q > W > E', 35: 'Q > E > W', 36: 'Q > E > W', 37: 'E > Q > W', 38: 'Q > W > E', 39: 'Q > W > E', 40: 'W > Q > E', 41: 'Q > W > E', 42: 'Q > W > E', 43: 'Q > E > W', 44: 'E > Q > W', 45: 'Q > E > W', 48: 'Q > W > E', 50: 'Q > W > E', 51: 'Q > W > E', 53: 'W > Q > E', 54: 'Q > E > W', 55: 'Q > E > W', 56: 'Q > W > E', 57: 'W > E > Q', 58: 'Q > W > E', 59: 'Q > W > E', 60: 'W > Q > E', 61: 'Q > W > E', 62: 'Q > E > W', 63: 'W > Q > E', 64: 'Q > W > E', 67: 'W > Q > E', 68: 'Q > W > E', 69: 'Q > E > W', 72: 'Q > E > W', 74: 'Q > W > E', 75: 'E > Q > W', 76: 'Q > W > E', 77: 'R > W > E > Q', 78: 'Q > W > E', 79: 'Q > W > E', 80: 'Q > W > E', 81: 'Q > W > E', 82: 'Q > E > W', 83: 'Q > W > E', 84: 'Q > E > W', 85: 'Q > E > W', 86: 'E > Q > W', 89: 'W > E > Q', 90: 'Q > W > E', 91: 'Q > W > E', 92: 'Q > W > E', 96: 'W > Q > E', 98: 'W > E > Q', 99: 'Q > E > W', 101: 'Q > W > E', 102: 'W > Q > E', 103: 'Q > W > E', 104: 'Q > W > E', 105: 'Q > W > E', 106: 'W > Q > E', 107: 'Q > W > E', 110: 'Q > W > E', 111: 'W > Q > E', 112: 'Q > W > E', 113: 'W > E > Q', 114: 'Q > W > E', 115: 'Q > W > E', 117: 'E > Q > W', 119: 'Q > W > E', 120: 'Q > W > E', 121: 'W > Q > E', 122: 'Q > E > W', 126: 'Q > W > E', 127: 'Q > W > E', 131: 'Q > E > W', 133: 'Q > W > E', 134: 'Q > W > E', 136: 'Q > W > E', 141: 'Q > W > E', 142: 'Q > W > E', 143: 'Q > W > E', 145: 'W > Q > E', 147: 'W > Q > E', 150: 'Q > W > E', 154: 'E > Q > W', 157: 'Q > W > E', 161: 'Q > E > W', 163: 'Q > W > E', 164: 'Q > E > W', 166: 'Q > E > W', 200: 'Q > E > W', 201: 'W > Q > E', 202: 'Q > W > E', 203: 'Q > W > E', 221: 'Q > W > E', 222: 'Q > W > E', 223: 'Q > W > E', 233: 'Q > W > E', 234: 'Q > W > E', 235: 'W > Q > E', 236: 'Q > E > W', 238: 'Q > W > E', 240: 'Q > W > E', 245: 'Q > W > E', 246: 'Q > W > E', 254: 'Q > W > E', 266: 'Q > E > W', 267: 'E > Q > W', 268: 'Q > W > E', 350: 'Q > E > W', 360: 'Q > W > E', 412: 'Q > E > W', 420: 'Q > E > W', 421: 'Q > W > E', 427: 'Q > E > W', 429: 'Q > W > E', 432: 'W > Q > E', 497: 'W > Q > E', 498: 'Q > W > E', 516: 'Q > E > W', 517: 'Q > W > E', 518: 'Q > W > E', 523: 'Q > E > W', 526: 'Q > E > W', 555: 'Q > E > W', 711: 'Q > E > W', 777: 'Q > W > E', 799: 'Q > W > E', 800: 'Q > E > W', 804: 'Q > W > E', 805: 'Q > W > E', 875: 'Q > E > W', 876: 'Q > W > E', 887: 'Q > W > E', 888: 'E > Q > W', 893: 'Q > W > E', 895: 'Q > W > E', 897: 'Q > W > E', 901: 'Q > W > E', 902: 'E > Q > W', 904: 'Q > W > E', 910: 'Q > W > E', 950: 'Q > W > E'}

def aram_skill_order(champion_id, priority_override=None):
    priority = list(priority_override) if priority_override else SKILLS[champion_id].split(' > ')
    labels, automatic = {}, {}
    reason = 'Prioridade editorial de ARAM: ' + ' > '.join(priority) + '. Evolua R nos níveis 6, 11 e 16.'
    if champion_id == 523:
        # Os pontos são atributos, não níveis das armas; R evolui sozinho.
        levels = list('QQQEQEQEQEEEWWWWWW')
        labels = {'Q':'Q · AD', 'W':'W · VA', 'E':'E · Letalidade', 'R':'R · Auto'}
        automatic = {'R':[6,11,16]}
        reason = 'ARAM · Aphelios: Q/W/E representam atributos, com seis pontos em cada. R evolui automaticamente; pontos da grade não são habilidades das armas.'
    elif champion_id == 77:
        chosen = priority[:3]
        if len(set(chosen)) != 3 or any(key not in 'QWER' for key in chosen): raise ValueError('Prioridade inválida para Udyr.')
        remaining = next(key for key in 'QWER' if key not in chosen)
        mapping = dict(zip('RWEQ', chosen + [remaining]))
        levels = [mapping[key] for key in 'RWERRWRWRWEEEWQRWE']
        reason = 'ARAM · Udyr: ' + ' > '.join(chosen) + ', um ponto em ' + remaining + '. Sexto ponto das posturas somente a partir do nível 16; R não usa o padrão de ultimates.'
    elif champion_id == 126:
        levels = list('QWEQQWQWQWQWWEEEEE')
        automatic = {'R':[1,6,11,16]}
        reason = 'ARAM · Jayce poke: Q > W > E, seis pontos em cada habilidade básica. Transformação não recebe pontos manuais.'
    elif champion_id == 350:
        # W já inicia aprendido: seis Q, cinco E, quatro melhorias de W e três R.
        # A ordem acompanha a variante de suporte/E ou de poke/Q.
        counts = {key:0 for key in 'QWER'}
        limits = {'Q':6,'E':5,'W':4,'R':3}
        levels = []
        for level in range(1,19):
            key = 'R' if level in (6,11,16) else next(
                key for key in priority if counts[key] < limits[key]
                and counts[key] + 1 + (key == 'W') <= (level+1)//2)
            levels.append(key); counts[key] += 1
        automatic = {'W':[1]}
        reason = 'ARAM · Yuumi: ' + ' > '.join(priority) + '. W inicia aprendido; a grade mostra os 18 pontos gastos, além desse nível automático.'
    else:
        counts = {key:0 for key in 'QWER'}
        opening = ''.join(priority[:3])
        if champion_id == 221: opening = 'QWE'
        # Zilean W precisa de Q ou E já aprendido; a abertura sempre atende isso.
        levels = list(opening)
        for key in levels: counts[key] += 1
        for level in range(4,19):
            key = 'R' if level in (6,11,16) else next(key for key in priority if counts[key] < min(5,(level+1)//2))
            levels.append(key); counts[key] += 1
        if champion_id in (43,60,76):
            automatic = {'R':[1]}
            reason += ' A transformação/Mantra já começa no primeiro nível; a grade mostra somente os pontos gastos.'
        if champion_id == 910:
            reason += ' Em Hwei, Q/W/E são os livros de habilidades, não feitiços individuais de cada livro.'
    return {'scope':'aram','levels':levels,'priority':priority,'labels':labels,'automatic':automatic,'reason':reason}


# Cada página contém quatro runas principais, duas secundárias em linhas
# distintas e três fragmentos. Atributos adaptativos acompanham AD/AP da build.
PAGES = {
 'conqueror':(8000,8400,[8010,9111,9105,8299,8444,8451,5005,5008,5011]),
 'drain':(8000,8100,[8010,9111,9104,8299,8139,8105,5005,5008,5011]),
 'pta':(8000,8400,[8005,9111,9104,8017,8444,8451,5005,5008,5011]),
 'lethal':(8000,8400,[8008,9111,9104,8017,8444,8451,5005,5008,5011]),
 'fleet':(8000,8200,[8021,8009,9103,8017,8226,8236,5005,5008,5011]),
 'hail':(8100,8000,[9923,8143,8140,8106,8009,8014,5005,5008,5011]),
 'harvest':(8100,8000,[8128,8126,8140,8106,8009,8014,5008,5008,5011]),
 'electrocute':(8100,8200,[8112,8143,8140,8106,8226,8210,5008,5008,5011]),
 'comet':(8200,8300,[8229,8226,8210,8237,8304,8345,5008,5008,5011]),
 'burn':(8200,8000,[8992,8226,8210,8236,8009,8017,5008,5008,5011]),
 'tempo':(8200,8400,[8230,8226,8210,8236,8444,8451,5008,5008,5011]),
 'aery':(8200,8400,[8214,8226,8210,8236,8463,8453,5008,5008,5011]),
 'aery_haste':(8200,8300,[8214,8226,8210,8236,8304,8347,5007,5008,5011]),
 'guardian':(8400,8200,[8465,8463,8444,8453,8226,8210,5007,5001,5011]),
 'glacial':(8300,8400,[8351,8306,8345,8347,8463,8453,5007,5001,5011]),
 'grasp':(8400,8000,[8437,8446,8444,8451,9111,9105,5005,5001,5011]),
 'aftershock':(8400,8000,[8439,8463,8473,8451,9111,9105,5007,5001,5011]),
 'firststrike':(8300,8200,[8369,8304,8345,8347,8226,8236,5008,5008,5011]),
}

def _blueprint(name, core, page, boots, complement, situational, starter, identity):
    return dict(name=name,core=core,page=page,boots=boots,complement=complement,
                situational=situational,starter=starter,identity=identity)

BLUEPRINTS = {
 'burst':_blueprint('AP / Explosão de habilidades',[6655,4645,3089],'electrocute',[3020],[3135,3157],[3102,3165],[3112,2003],'Concentrar dano mágico em combinações curtas.'),
 'poke':_blueprint('AP / Poke de longo alcance',[6655,4628,3089],'comet',[3020],[3135,3157],[3102,3165],[3112,2003],'Desgastar de longe antes de comprometer a equipe.'),
 'burn':_blueprint('AP / Queimadura e controle',[2503,6653,3116],'burn',[3158],[3089,3135],[3157,3165],[3112,2003],'Manter dano de habilidades e controle durante a luta.'),
 'artillery':_blueprint('AP / Mana e artilharia',[3003,4628,3089],'comet',[3020],[3135,3157],[3102,3165],[3070,1052,2003],'Sustentar habilidades repetidas com uma reserva de mana.'),
 'ult':_blueprint('AP / Explosão com ultimate',[3118,4645,3089],'harvest',[3020],[3135,3157],[3102,3165],[3112,2003],'Concentrar recursos na ameaça da ultimate e no dano mágico.'),
 'roa':_blueprint('AP / Mana, vida e combate',[6657,3003,4633],'tempo',[3111],[3089,3135],[3157,3065],[3112,2003],'Trocar explosão imediata por mana, vida e permanência.'),
 'ap_fighter':_blueprint('AP / Lutador de ataques e habilidades',[4633,3115,6653],'conqueror',[3111],[3089,3157],[3065,3135],[3112,2003],'Alternar habilidades e ataques em combate prolongado.'),
 'ap_drain':_blueprint('AP / Sustento em combate próximo',[4633,6653,3065],'drain',[3111],[3157,3089],[3075,3135],[2051,2003],'Manter dano mágico e sustento enquanto permanece perto.'),
 'ap_assassin':_blueprint('AP / Entrada e explosão',[3152,4645,3089],'electrocute',[3020],[3157,3135],[3102,3165],[3112,2003],'Aproximar, executar a combinação e sair ou usar Zhonya.'),
 'ap_onhit':_blueprint('AP / Ataques ao contato',[3115,3124,3089],'pta',[3006],[3135,3157],[3091,3102],[3112,2003],'Aproveitar ataques repetidos junto dos escalamentos mágicos.'),
 'lich':_blueprint('AP / Ataques entre habilidades',[3100,3115,3089],'hail',[3020],[3157,3135],[3102,4645],[3112,2003],'Intercalar habilidades e ataques para aproveitar efeitos ao contato.'),
 'health':_blueprint('Tank / Vida e dano de proximidade',[3084,2502,3065],'grasp',[3111],[3075,6665],[3110,4401],[2051,2003],'Acumular vida e sustentar presença na linha de frente.'),
 'armor':_blueprint('Tank / Armadura e iniciação',[3068,3075,6665],'aftershock',[3047],[3065,2502],[3110,4401],[2051,2003],'Absorver ataques e entrar com controle de grupo.'),
 'aura':_blueprint('Tank / Proteção coletiva',[3190,3107,3083],'guardian',[3111],[3065,6665],[3109,3222],[2051,2003],'Proteger a equipe com escudo ativo, cura e vida.'),
 'mana_tank':_blueprint('Tank / Mana, desaceleração e sustento',[3119,3110,3065],'grasp',[3111],[2502,6665],[3075,4401],[2051,3070],'Usar mana e habilidades de controle para manter proteção.'),
 'iceborn':_blueprint('Bruiser / Controle por ataques',[6662,3748,3065],'pta',[3047],[3053,3071],[3091,3075],[3177,2003],'Conectar habilidades e ataques com dano físico e resistência.'),
 'shields':_blueprint('Suporte / Escudos e curas',[6617,3107,6616],'aery',[3158],[6621,3504],[3222,3190],[4642,1028],'Investir em escudos, curas e proteção em vez de dano próprio.'),
 'healer':_blueprint('Suporte / Cura e buffs de ataques',[6620,6617,3504],'guardian',[3158],[3107,6616],[3222,3190],[4642,1028],'Amplificar a sustentação e os ataques dos aliados.'),
 'haste':_blueprint('Suporte / Aceleração e mobilidade',[2065,4005,3107],'aery_haste',[3158],[3116,3190],[3222,3065],[4642,1028],'Priorizar usos frequentes de utilidade e mobilidade coletiva.'),
 'mandate':_blueprint('AP / Poke e marcação de alvos',[4005,3118,6653],'comet',[3158],[3116,3089],[3165,3157],[3112,2003],'Marcar alvos com controle e oferecer poke à equipe.'),
 'support_attack':_blueprint('Suporte / Ataques e sustentação',[124011,3504,6617],'lethal',[3006],[3107,3115],[3222,3091],[3184,2003],'Combinar ataques frequentes com apoio ao time.'),
 'fighter':_blueprint('Lutador / Dano e vida',[3071,6610,3053],'conqueror',[3111],[6333,3065],[3075,3156],[3177,2003],'Trocar de perto com dano físico, vida e escudo de segurança.'),
 'trinity':_blueprint('Lutador / Fulgor e ataques',[3078,6610,3053],'pta',[3111],[6333,3071],[3065,3091],[3177,2003],'Intercalar habilidades e ataques para aproveitar Fulgor.'),
 'titanic':_blueprint('Bruiser / Vida e Hidra Titânica',[3748,3084,3065],'grasp',[3047],[3053,3071],[3075,4401],[2051,2003],'Converter uma reserva de vida em pressão nos ataques.'),
 'drain':_blueprint('Lutador / Duelos e sustento',[3074,6333,3065],'drain',[3111],[3053,3071],[3156,3075],[3177,2003],'Alongar trocas com ataques, dano físico e sustentação.'),
 'crit':_blueprint('Crítico / Dano contínuo',[3032,3031,3036],'lethal',[3006],[3046,3072],[6673,3033],[3184,2003],'Priorizar ataques críticos e dano contínuo contra a linha de frente.'),
 'crit_burst':_blueprint('Crítico / Explosão de ataques',[6676,3031,3046],'hail',[3006],[3036,3072],[6673,3033],[3184,2003],'Buscar uma sequência curta e forte de ataques críticos.'),
 'crit_sustain':_blueprint('Crítico / Sustento e segurança',[3072,3031,6673],'fleet',[3047],[3036,3046],[3091,3033],[3184,2003],'Manter ataques com cura e uma margem de proteção.'),
 'onhit':_blueprint('On-Hit / Ataques repetidos',[3153,3124,6672],'lethal',[3006],[3091,3072],[3036,6673],[3184,2003],'Pressionar com velocidade de ataque e efeitos ao contato.'),
 'hybrid':_blueprint('Híbrido / Ataques e magia',[6672,3124,3115],'pta',[3006],[3089,3091],[3135,6673],[3184,2003],'Misturar efeitos físicos e mágicos nos ataques.'),
 'adc_utility':_blueprint('AD / Velocidade e utilidade',[3087,6672,3094],'fleet',[3006],[3036,3072],[6673,3091],[3184,2003],'Oferecer ataques, alcance de ataque energizado e mobilidade.'),
 'ad_poke':_blueprint('Letalidade / Poke de habilidades',[3004,6694,3142],'comet',[3158],[3814,6696],[6695,3156],[3177,3070],'Priorizar dano físico à distância antes da entrada.'),
 'lethality':_blueprint('Letalidade / Explosão e execução',[126697,6676,6694],'harvest',[3158],[3814,6699],[6695,3156],[3177,2003],'Concentrar dano físico contra alvos frágeis; Húbris usa o ID próprio de ARAM.'),
 'assassin':_blueprint('AD / Combinação explosiva',[6698,6692,6694],'electrocute',[3158],[3814,6333],[6695,3156],[3177,2003],'Entrar para uma combinação física e reduzir a exposição depois dela.'),
 'caster_ad':_blueprint('AD / Habilidades e Fulgor',[3078,3004,3161],'conqueror',[3158],[3036,3072],[3156,6694],[3177,3070],'Combinar habilidades frequentes e ataques entre recargas.'),
 'duelist':_blueprint('Híbrido / Duelo por ataques',[3153,3078,4633],'pta',[3111],[3091,3065],[6333,3157],[3177,2003],'Misturar ataques, Fulgor e escalamentos mágicos em duelo.'),
 'daisy':_blueprint('AP / Final Boss Daisy',[3118,6655,3089],'comet',[3158],[3135,3157],[3102,3165],[3112,2003],'Investir no poder de habilidade e na presença de Margarida.'),
 'jarvan_ap':_blueprint('AP / E-Max e apoio',[4005,3118,4628],'aery',[3158],[3089,3107],[3157,3165],[3112,2003],'Usar E para poke e auras de velocidade de ataque, com utilidade para o time.'),
 'shyvana_ap':_blueprint('AP / Dragão explosivo',[3115,4645,3089],'harvest',[3020],[3135,3157],[3102,6653],[3112,2003],'Valorizar ataques e o dano mágico do E na forma de dragão.'),
 'nasus_ap':_blueprint('AP / Fogo Espiritual',[2503,6653,3116],'comet',[3158],[3089,3135],[3157,3165],[3112,2003],'Usar E para desgaste e zoneamento, sem depender de acumular Q.'),
 'mf_ap':_blueprint('AP / Chuva de Disparos',[2503,6653,3118],'comet',[3158],[3116,3089],[3165,3157],[3112,2003],'Usar E para desgaste e R para complementar o dano em área.'),
 'kaisa_ap':_blueprint('AP / Poke de W',[6655,4628,3089],'comet',[3020],[3135,3157],[3102,3165],[3112,2003],'Jogar por acertos de W e seu aprimoramento mágico.'),
 'kog_ap':_blueprint('AP / Artilharia e mana',[3003,6653,3116],'comet',[3020],[3089,3135],[3157,3165],[3112,3070],'Priorizar E e o alcance de R com uma reserva de mana.'),
 'twitch_ap':_blueprint('AP / Veneno e Contaminar',[3115,3089,3157],'hail',[3006],[3135,4645],[3102,3165],[3112,2003],'Acumular veneno rapidamente e aproveitar os escalamentos de AP do veneno e E.'),
 'varus_ap':_blueprint('AP / Detonação da Corrupção',[3115,4645,3089],'pta',[3020],[3135,3157],[3102,3165],[3112,2003],'Aplicar as marcas de W com ataques e detoná-las com habilidades.'),
 'maokai_ap':_blueprint('AP / Mudas e zoneamento',[2503,6653,3118],'comet',[3020],[3089,3135],[3157,3165],[3112,2003],'Usar mudas e ultimate para desgaste e domínio de espaço.'),
 'malphite_ap':_blueprint('AP / Ultimate explosiva',[3118,4645,3089],'electrocute',[3020],[3157,3135],[3102,3165],[3112,2003],'Trocar durabilidade pela explosão mágica da combinação com R.'),
 'blitz_ap':_blueprint('AP / Puxão explosivo',[3118,3100,4645],'electrocute',[3020],[3089,3157],[3135,3102],[3112,2003],'Converter Q e R em ameaça mágica e usar Fulgor após habilidades.'),
 'amumu_ap':_blueprint('AP / Iniciação explosiva',[3118,4645,3157],'electrocute',[3020],[3089,3135],[3102,6653],[3112,2003],'Entrar com Q/R e usar Zhonya para reduzir a exposição.'),
 'lucian_ap':_blueprint('AP / Poke com W',[6655,4645,3089],'comet',[3020],[4628,3135],[3157,3102],[3112,2003],'Aproveitar o escalamento mágico do W; R continua sendo ferramenta complementar.'),
 'nunu_ap':_blueprint('AP / Bola de Neve e ultimate',[3152,4645,3089],'harvest',[3020],[3157,3135],[3102,3165],[3112,2003],'Explorar o dano mágico de W/R e a cura de Q com AP.'),
}

# Receitas adicionais com uma função própria, não trocas cosméticas de um item.
BLUEPRINTS.update({
 'magic_wall':_blueprint('Resistência mágica / Anti-poke',[3065,4401,6665],'aftershock',[3111],[3083,2502],[3075,3190],[2051,2003],'Absorver magia e manter a frente; priorizar contra várias ameaças mágicas.'),
 'udyr_ap':_blueprint('AP / Fênix despertada',[3118,6653,4645],'burn',[3020],[3089,3135],[3157,3065],[3112,2003],'Despertar R para dano em área; manter W e resistência para sustentar a aproximação.'),
 'ezreal_ap':_blueprint('AP / W-E e ultimate',[6655,3100,3089],'electrocute',[3020],[3135,3157],[3102,4645],[3112,2003],'Detonar W com E ou R; Q aplica Fulgor, mas não substitui o dano do Ezreal AD.'),
 'spear_ap':_blueprint('AP / Lanças e execução',[6655,4628,3089],'firststrike',[3020],[3135,3157],[3102,3165],[3112,2003],'Aproveitar alcance e escalamento mágico, sem entrar antes da janela de execução.'),
 'attack_support':_blueprint('Utilidade / Ataques e cura',[124011,3504,3107],'fleet',[3006],[6617,3091],[3222,3190],[3184,2003],'Atacar em segurança e converter a Alvorada em cura; opção contextual quando o time já tem dano.'),
 'crit_melee':_blueprint('Crítico / Duelo e sustento',[3153,3031,6673],'lethal',[3006],[3036,3072],[6333,3091],[3177,2003],'Buscar ataques sustentados e críticos, evitando abrir a luta como tanque.'),
})

# Uma linha por campeão: Principal / Estratégia 2 / Contextual 3.
# As notas registram a interação do kit e o custo de abandonar o papel habitual.
_CURATION_ROWS = """
266|fighter,lethality,health|Conquistador e vida para encadear as três partes do Q.;Penetração para atingir carries com Q e finalizar na ultimate.;Frontline de vida: sustentar a iniciação em vez de procurar explosão.
103|burst,lich,haste|Encanto prepara o combo mágico e as cargas de R reposicionam.;Ataques entre habilidades acionam Perdição de Lich e Dente de Na'Shor.;Encanto e velocidade para criar picks, com Redenção apoiando o time.
84|ap_assassin,health,ap_drain|Explosão mágica para eliminar a retaguarda após o primeiro engage.;Coração de Aço e resistências para sobreviver dentro da fumaça.;AP com Criafendas e vida para repetir Q em lutas longas.
166|crit,lethality,onhit|Ataques duplos e E valorizam crítico e dano físico sustentado.;Q e E pressionam alvos frágeis com penetração.;Ataques duplos acumulam efeitos ao contato contra a linha de frente.
12|armor,ap_assassin,aura|Iniciar com W-Q e absorver retaliação durante R.;Combo W-Q com AP para explodir alvos frágeis, sacrificando durabilidade.;Proteger carries com Solari e Redenção, usando Q/W para afastar ameaças.
799|fighter,lethality,health|Alternar habilidades e ataques para sustentar Conquistador.;Mobilidade e R para alcançar um alvo com penetração.;Vida e resistências para absorver a primeira resposta da equipe adversária.
32|armor,amumu_ap,ap_drain|Entrar de Q e segurar a luta com W e E.;Q-R em área com AP e Zhonya para aguardar a resposta aliada.;Liandry e Criafendas para dano prolongado no W sem ficar totalmente frágil.
34|burn,burst,mana_tank|Ultimate mantém queimadura e lentidão na passagem estreita.;Q seguido de E concentra dano em um alvo controlado.;Muro e R protegem o time; resistências e mana trocam explosão por controle.
1|burst,burn,aura|Atordoamento da passiva e Tibbers abrem a janela de explosão.;Tibbers e habilidades repetidas mantêm queimadura nas lutas.;Escudo E, Solari e Redenção apoiam o carry enquanto o stun interrompe entradas.
523|crit,crit_sustain,lethality|Crítico fortalece as armas e o dano em área de Infernum.;Roubo de vida e Escudo Imortal para sobreviver a mergulhos.;Penetração para habilidades e ultimate contra frágeis, abrindo mão de DPS sustentado.
22|crit,mandate,lethality|Ataques sustentados e Q para bater na linha de frente.;W aplica Mandato e R aproveita Malignância, priorizando aceleração.;W físico e R utilitário para cutucar e iniciar sem depender de ataques contínuos.
136|burn,roa,aura|Q e R mantêm Liandry ativo e valorizam o crescimento da passiva.;Bastão e Seraph dão mana e margem para canalizar Q perto da luta.;Controle de E/R e itens de equipe quando já existe dano suficiente no grupo.
893|burst,ap_drain,onhit|Passiva e R delimitam a luta para uma sequência de explosão.;Vida e Criafendas permitem mais ciclos de habilidades e cura da passiva.;Ataques ativam a passiva e efeitos ao contato; exige tempo batendo e alcance seguro.
268|ap_onhit,burn,mana_tank|Soldados aproveitam AP e velocidade de ataque com pressão sustentada.;Soldados e habilidades mantêm queimadura em lutas agrupadas.;R e E para proteção e reposicionamento; tanque perde bastante dano dos soldados.
200|onhit,fighter,crit_burst|Ataques e E aproveitam efeitos ao contato e velocidade de ataque.;Vida, Cutelo e Céu Dividido para sobreviver em combates prolongados.;Crítico para ataques e Q, buscando um alvo antes que o time consiga reagir.
201|aura,health,onhit|Passiva, E e R defendem o carry com escudos e cura de itens.;Acumular vida e resistências para segurar a primeira linha.;Ataques rápidos completam a passiva, mas exigem outro campeão para iniciar.
233|fighter,lethality,crit_melee|Vida e cura sustentam o W enquanto o controle impede a fuga.;Explosão física para isolar um alvo na chegada do R.;Crítico e roubo de vida para duelos, com risco alto durante o frenesi.
51|crit,ad_poke,crit_sustain|Headshot e alcance convertem crítico em dano seguro.;Q e R de longa distância com penetração; armadilhas preparam o alvo.;Roubo de vida e Escudo Imortal para sobreviver contra mergulho, perdendo alcance de itens.
164|trinity,lethality,health|Q2 com Fulgor e vida para repetir trocas na lateral da luta.;AD e penetração aumentam W e Q1; não amplificam o dano verdadeiro do Q2.;Prender uma ameaça no R e absorver dano para liberar o carry.
69|burn,roa,haste|Veneno sustenta queimadura e E repetido contra a linha de frente.;Bastão e Seraph permitem jogar mais perto com mana e resistência.;W/R controlam entradas; Mandato e Redenção apoiam aliados em vez de maximizar DPS.
31|health,burst,onhit|Vida da ultimate e resistências para ocupar espaço e ameaçar execução.;Q-W com AP e R para finalizar após o controle.;E e efeitos ao contato em ataques rápidos; falta mobilidade para alcançar a retaguarda.
42|crit,caster_ad,poke|Crítico e ataques entre habilidades entregam dano físico consistente.;Fulgor, Muramana e Shojin valorizam a sequência de habilidades.;Q e R de alcance com AP: opção contextual de poke, com menos dano dos ataques.
122|fighter,lethality,health|Vida e Conquistador ajudam a acumular Hemorragia e repetir Q.;AD e penetração priorizam a primeira eliminação e o reset do R.;Frontline resistente para puxar ameaças com E e proteger carries.
131|ap_assassin,ap_fighter,health|E-R agrupa inimigos para explosão mágica.;Ataques e passiva com Na'Shor e Criafendas para uma luta prolongada.;Iniciação resistente com R quando o time precisa de alguém na frente.
36|health,crit_melee,aura|Vida e resistências reforçam a regeneração e o AD da passiva do E.;Críticos e roubo de vida usam o AD do E para duelar, sacrificando a função de tanque.;Solari e Redenção ajudam o grupo enquanto Q desestimula aproximações.
119|crit_burst,crit_sustain,lethality|Machados giratórios com crítico para vencer a primeira troca.;Roubo de vida e Escudo Imortal permitem bater mesmo sob pressão.;Machados e R com penetração para eliminar frágeis rapidamente.
245|ap_assassin,ap_fighter,health|Passiva, Q e E dão explosão com R como saída.;Na'Shor e Criafendas premiam ciclos de passiva e ataques entre habilidades.;W e R criam uma frente resistente para o restante do time causar dano.
60|burst,burn,onhit|Combo humano prepara a execução na forma de aranha.;Aranhas e habilidades mantêm pressão de Liandry em lutas maiores.;W de aranha e Na'Shor entregam ataques rápidos quando há espaço para bater.
28|ap_assassin,ap_drain,health|Charme prepara a explosão e R conclui a eliminação.;Criafendas e resistência permitem repetir Q e E em vez de depender de um combo.;Charme e presença resistente para absorver recursos; perde bastante poder de execução.
81|caster_ad,ezreal_ap,iceborn|Q aplica Fulgor enquanto Muramana converte mana em dano.;W-E e R usam AP com Perdição de Lich no Q.;Q aplica a zona de Manopla, trocando explosão por lentidão e resistência.
9|burn,burst,aura|R em área e W sustentam dano de queimadura contra vários alvos.;Ultimate com AP de explosão para punir um grupo sem visão.;Medo e silêncio protegem o time; Solari e Redenção compensam o dano reduzido.
114|drain,crit_melee,health|Sustento e AD para acertar vitais durante uma luta longa.;Ataques críticos pressionam entre vitais, com menor margem para errar o W.;Vital e R ainda curam, mas a prioridade passa a ser resistir e dividir a atenção.
105|ap_assassin,ap_fighter,onhit|R e E criam a janela de explosão mágica.;W e passiva com Criafendas para trocas prolongadas.;Na'Shor e efeitos ao contato aproveitam W e Q, exigindo ataques contínuos.
3|armor,burst,aura|Controle em área e redução de dano para iniciar e proteger aliados.;Q e passiva com AP para converter o combo em ameaça de dano.;R defensivo e controle para manter o carry vivo com Solari e Redenção.
41|crit,lethality,burn|Crítico nos barris para dano em área e pressão de zona.;Barris e Q com penetração contra uma equipe frágil.;AP fortalece R e cura de W; Liandry mantém pressão global na ponte.
86|fighter,crit_burst,health|Vida e dano para manter E ativo antes da execução.;Crítico fortalece E e ataques, exigindo uma entrada curta e precisa.;Vida e resistência para absorver controle e ameaçar o R pela lateral.
150|trinity,onhit,armor|Fulgor nas trocas do Mini Gnar com vida para a transformação.;Velocidade de ataque ativa W e pressiona tanques na forma pequena.;Resistências para iniciar como Mega Gnar e controlar vários alvos.
79|roa,ap_assassin,armor|Mana, AP e vida para repetir Q e sustentar trocas de W.;Combo de barril com AP para separar e eliminar um alvo.;E e R viram ferramentas de iniciação e peel com forte defesa física.
104|crit_burst,lethality,fighter|Ataques curtos e crítico para punir a aproximação.;Q e R com penetração para explosão à distância.;Cutelo, vida e resistências para lutar perto da linha de frente.
887|ap_fighter,ap_assassin,health|Na'Shor e Criafendas permitem muitos Q e ataques na proteção do W.;AP e penetração priorizam o dano concentrado de Q/R.;Vida e resistências para ocupar espaço; mantém o corte percentual do kit.
120|fighter,lethality,aura|Aceleração e vida para encadear Q durante a iniciação.;E e R com AD e penetração para alcançar um alvo vulnerável.;Medo em área e itens de proteção, com menos dano mas mais apoio ao grupo.
74|burn,burst,haste|Torres e granadas mantêm Liandry e Rylai ativos.;AP de explosão para punir granada seguida de foguetes.;Controle das torres, Mandato e Redenção para proteger a posição aliada.
910|burn,burst,shields|QQ/QE mantêm queimadura e controle na passagem estreita.;Combinar dois feitiços ofensivos e R para concentrar dano.;Priorizar o escudo do livro W e os controles de E com poder de cura e escudo.
420|fighter,lethality,health|AD e vida para sobreviver no R e repetir tentáculos.;Tentáculos e E com penetração para punir um espírito capturado.;Frontline de vida: comprar tempo em cima do R para o grupo avançar.
39|onhit,ap_assassin,health|Q e ataques ativam efeitos ao contato quando a passiva está acumulada.;W, E e R têm escalamento mágico; Q passa a ser mobilidade, não o dano principal.;Q e controle mantêm a presença enquanto a build absorve dano para o time.
427|shields,daisy,haste|Escudo E e cura de itens para proteger quem carrega.;AP aumenta Daisy e o escudo; Rabadon troca utilidade por ameaça.;Velocidade e aceleração para repetir E e reposicionar o grupo.
40|shields,poke,attack_support|Escudo E e R protegem aliados com poder de cura e escudo.;W e Q com AP para pressionar antes da luta, com menos proteção.;Ataques com Alvorada geram cura contextual quando é seguro atacar.
59|fighter,lethality,jarvan_ap|E-Q inicia e Céu Dividido sustenta a presença dentro do R.;Q e R com penetração para explodir o alvo preso.;E maximizado aplica Aery; Mandato usa Q/R e Malignância aproveita o R.
24|trinity,ap_fighter,crit_burst|Q-W e Fulgor para duelar sem abandonar a resistência.;W e R com AP, usando Na'Shor nos ataques e Criafendas na luta longa.;Críticos e ataques rápidos para punir uma janela curta do E.
126|ad_poke,crit_burst,aura|Q-E de canhão pressiona antes da luta com mana e penetração.;W de canhão aplica ataques críticos rapidamente contra um alvo exposto.;Acelerar aliados com E e afastar ameaças no martelo, usando itens de proteção.
202|crit_sustain,lethality,adc_utility|Crítico e sustento para chegar ao quarto disparo com segurança.;W e R de longo alcance aproveitam penetração.;Statikk e Canhão oferecem limpeza e alcance enquanto W/R dão controle ao time.
222|crit,onhit,lethality|Foguetes críticos e resets para limpar uma luta agrupada.;Ataques rápidos com minigun e efeitos ao contato contra alvos resistentes.;W e R com penetração para jogar em alcance, abrindo mão do DPS dos críticos.
897|armor,fighter,magic_wall|Resistências escalam com o kit e permitem entrar com Q3.;AD, vida e Conquistador para aproveitar a janela ofensiva do R.;Defesa mágica e regeneração contra poke: usar controle para manter o carry seguro.
429|onhit,crit_sustain,lethality|Ataques acumulam lanças e efeitos ao contato para o E.;Crítico e roubo de vida para sustentar as trocas durante os saltos.;Q e E com AD e penetração para jogar por lanças de alcance.
30|burn,burst,aura|Q repetido e E em área mantêm dano de queimadura.;AP e penetração para aumentar Q e a pressão global do R.;Q/E ainda pressionam e a passiva permite usar Redenção após cair; opção de apoio contextual.
38|roa,ap_assassin,health|Mana e vida preparam os saltos repetidos do R.;AP de explosão para eliminar um alvo em poucos saltos.;Resistências para absorver magia e usar silêncio/lentidão como utilidade.
55|ap_assassin,onhit,health|Adagas e resets de R convertem AP em explosão.;E, adagas e R aplicam efeitos ao contato; avaliar as reduções próprias do kit.;Coração de Aço e resistência para permanecer entre vários alvos.
10|ap_onhit,crit_sustain,shields|Na'Shor e AP escalam com as ondas e o E após os níveis de poder.;AD, crítico e roubo de vida priorizam ataques seguros.;W e R protegem o carry principal; itens de suporte sacrificam o dano das ondas.
141|fighter,lethality,health|Rhaast: vida e AD para sustentar Q e recuperar vida com R.;Assassino das Sombras: W e Q com penetração contra frágeis.;Rhaast resistente para controlar com W e comprar tempo; não usar como Assassino das Sombras.
85|ap_assassin,onhit,health|Ultimate com AP e Zhonya para iniciar em área.;Ataques aplicam marcas de W e dano ao contato contra alvos próximos.;R e atordoamentos em uma frente resistente, com perda de explosão.
121|lethality,fighter,health|Q e saltos para eliminar um alvo isolado.;AD e vida para repetir Q no centro da luta.;W evoluído e resistências para desacelerar vários inimigos e abrir espaço.
203|onhit,crit_sustain,fighter|Ataques e Q valorizam efeitos ao contato e pressão sustentada.;Crítico e sustento para lutar até a janela de uso do R.;Vida e Cutelo para trocar a distância curta e reduzir armadura para aliados.
240|fighter,lethality,crit_burst|Vida e AD para manter a luta até remontar em Skaarl.;Q e R com penetração para buscar a primeira eliminação.;W aplica críticos em sequência, com grande risco ao ficar desmontado.
7|burst,lich,haste|Q-R e mobilidade de W para explosão com uma rota de saída.;Ataques com Fulgor entre correntes e saltos para dano misto.;Correntes e mobilidade para picks, usando Mandato e Redenção como apoio.
64|fighter,lethality,shields|Q e ataques entre habilidades com vida para acompanhar a iniciação.;Húbris e Coletora para explodir o alvo do Q e finalizar com R.;W maximizado: Aery, Pedra Lunar e Redenção para escudos e suporte.
876|ap_drain,burst,health|Queimadura e Criafendas sustentam o dano enquanto a passiva mantém mobilidade.;AP de explosão para punir W central e o despertar após R.;Vida e resistências para aplicar sono em área sem cair na aproximação.
127|burst,burn,aura|E aproxima e R cria a janela de explosão em área.;Q repetido e R mantêm queimadura em lutas agrupadas.;W e R interrompem assassinos, com Solari e Redenção protegendo o grupo.
805|crit,lethality,fighter|AD e ataques para converter as marcas do kit em pressão.;Penetração física prioriza a eliminação antes da resposta inimiga.;Vida e resistências para manter presença na curta distância.
236|crit,lucian_ap,caster_ad|Alternar habilidades e disparos da passiva para DPS crítico.;W com AP pressiona à distância; R complementa, sem depender de escalamento AP.;Fulgor, Muramana e Shojin para ciclos de habilidades e ataques da passiva.
117|shields,poke,onhit|E e R protegem o carry com poder de escudo e cura.;Q e E ofensivo com AP para pressão antes da luta.;Pix e velocidade de ataque para dano sustentado; perde a proteção da build de suporte.
99|poke,burn,shields|Q-E-R com alcance e Foco do Horizonte para picks.;E mantém queimadura e lentidão contra a primeira linha.;W duplo com Pedra Lunar e poder de escudo para apoiar a equipe.
90|burn,burst,aura|E e voidlings mantêm Liandry enquanto R segura um alvo.;AP de explosão para converter Q e R em eliminação rápida.;Supressão e silêncio como utilidade, com escudos e cura de itens para o time.
11|onhit,crit_burst,health|Ataques duplos, E e resets para dano sustentado.;Críticos e Chuva de Lâminas para abater o primeiro alvo rapidamente.;W e vida para absorver recursos; opção contextual quando falta alguém na frente.
800|poke,burn,haste|Projéteis mágicos e passiva para pressionar à distância.;Dano repetido em área mantém queimadura contra alvos resistentes.;Reflexão e controle para defender entradas, com Mandato e Redenção apoiando os aliados.
902|shields,poke,attack_support|W, E e R amplificam a segurança do atirador.;Q com AP para poke; o dano próprio da passiva não justifica abandonar todo o suporte.;Alvorada transforma ataques seguros em cura, apoiada pelo alcance concedido por W.
82|ap_drain,ap_assassin,health|Q e passiva mantêm Criafendas e Liandry em duelos prolongados.;Penetração e AP para eliminar o alvo durante o Reino da Morte.;Vida e resistência para absorver pressão e retirar uma ameaça com R.
950|lethality,fighter,health|Q e a matilha pressionam antes da entrada com W.;AD e vida para continuar lutando após o primeiro avanço.;Frontline contextual de vida: proteger aliados usando o corpo e o controle do grupo.
267|healer,poke,haste|W e E ativam os itens de suporte e mantêm aliados na troca.;W, Q e R com AP para dano e pressão de área.;Aceleração e velocidade para repetir E e preparar bolhas/ultimate.
518|burst,onhit,haste|E seguido de R para explosão e controle em área.;W e ataques acelerados aplicam dano ao contato.;E/R para controle e itens de apoio, usando o disfarce para criar oportunidade.
76|spear_ap,ap_fighter,shields|Lanças longas antes de executar em forma de puma.;Na'Shor e Criafendas para Q de puma e ataques entre habilidades.;E maximizado para cura e velocidade de ataque nos aliados.
895|crit,drain,lethality|Crítico reforça Q, cura e dano das trocas.;Sustento e resistências para permanecer entre múltiplos oponentes.;Q e R com penetração para eliminar frágeis; perde os bônus ligados ao crítico.
56|fighter,lethality,health|Q e ataques para duelo sustentado após entrar com R.;Ultimate e penetração para chegar em um alvo já enfraquecido.;Medo e escudo de feitiço criam espaço com uma build de vida.
20|health,nunu_ap,haste|Vida e cura de Q para iniciar com W e permanecer na frente.;Bola de Neve e R com AP para ameaça de explosão.;W/E para controle e Redenção para apoio quando a equipe já tem dano.
2|fighter,crit_melee,health|Machados, vida e sustento para continuar batendo durante R.;Ataques críticos com a velocidade de ataque da passiva.;Resistências e vida para atravessar o controle e forçar espaço para o carry.
61|poke,burn,shields|Q-W e R com AP para controlar a luta pelo posicionamento da esfera.;Habilidades repetidas e Rylai pressionam alvos resistentes.;E concede escudo e resistências, com Pedra Lunar e Redenção para apoio.
516|armor,burn,aura|Resistências e controle para iniciar com R e devolver dano no W.;AP fortalece R; W aplica os itens de queimadura sem ter escalamento AP próprio.;Controle e melhorias da passiva com Solari/Redenção protegendo aliados.
80|fighter,lethality,health|AD, vida e Conquistador para alternar habilidades e ataques.;Q e W fortalecido com penetração para abater um alvo.;W e E para absorver entradas e criar espaço com resistência.
78|armor,lethality,aura|Escudo da passiva e controle contra investidas.;Q, E e ataque da passiva com penetração para dano concentrado.;W/R afastam ameaças e Solari/Redenção mantêm o carry vivo.
555|lethality,fighter,aura|Penetração para o dano e a execução do kit, buscando resets.;Resistências e aceleração para repetir E/Q; vida de itens vira AD pela passiva.;Solari e Redenção apoiam o grupo; não tratar Pyke como tanque que acumula vida.
246|lethality,fighter,crit_burst|Elementos e ultimate para explosão contra um alvo junto à parede.;AD e vida para repetir controles e sobreviver após R.;Críticos em ataques entre habilidades, usando elementos para abrir a janela.
133|crit,lethality,iceborn|Marca da passiva e ataques críticos para pressão sustentada.;Q e E com penetração para picks e dano concentrado.;Manopla e vida para kite e perseguição, com menos explosão.
497|shields,ap_assassin,armor|Q, E e R sustentam proteção e iniciação para o time.;W-Q e R aproveitam AP para uma entrada explosiva.;Resistências para atravessar a equipe inimiga com W/R sem cair na entrada.
33|armor,ap_assassin,aura|Armadura e W punem quem depende de ataques físicos.;Q e R com AP para iniciar causando dano; perde a função de anticarry resistente.;Provocação e Solari/Redenção protegem o grupo contra mergulhos.
421|fighter,lethality,health|Ataques e mordida com vida para sustentar a primeira troca.;Q e R com penetração para executar um alvo vulnerável.;W de desenterrar controla a frente com vida e resistências.
526|armor,ap_assassin,aura|W e R agrupam inimigos para uma iniciação resistente.;Explosão mágica no combo W-Q-R como opção contextual de dano.;Controle em área e itens de proteção para lutar perto do carry.
888|shields,poke,attack_support|E e W mantêm o carry lutando enquanto R interrompe a entrada.;Q e E com AP dão pressão de alcance e utilidade.;Ataques alternados ativam a passiva e Alvorada para cura contextual.
58|fighter,lethality,health|Fúria e cura do Q com vida para repetir rotações.;W fortalecido com penetração para dano concentrado.;E e W dão acesso e controle numa frente mais resistente.
107|lethality,ap_assassin,crit_melee|Saltos e Q com penetração para eliminar o primeiro alvo.;W duplo fortalecido com AP para explosão e recuperação de vida.;Q e ataques críticos para duelos, com menos proteção contra controle.
92|fighter,lethality,crit_burst|Vida e aceleração para repetir escudos e rotações do Q.;Q/W/R com AD e penetração para uma janela de explosão.;Ataques entre habilidades aplicam críticos enquanto a passiva aumenta o dano.
68|ap_assassin,ap_drain,health|AP e penetração para calor controlado e ultimate em área.;Criafendas e Liandry para pressionar com Q por mais tempo.;Vida e resistência permitem zonear com R e permanecer com Q ligado.
13|roa,burn,mana_tank|Mana e AP escalam com Q e E em lutas prolongadas.;Liandry e Rylai para propagar queimadura e lentidão com E-Q.;Fimbulwinter e Coração Congelado para uma frente resistente baseada em mana.
360|crit_burst,drain,lethality|Crítico e ataques entre habilidades antes de canalizar R.;Roubo de vida e resistência para sustentar uma luta em curta distância.;Q e R com penetração para punir uma equipe frágil.
113|health,ap_assassin,aura|Vida e resistência para aplicar passiva, E e R na linha de frente.;Q e R com AP para iniciar com explosão mágica.;Controle e itens defensivos de equipe para proteger o carry.
235|crit_sustain,lethality,shields|Almas, crítico e sustento para ataques de alcance.;Q e R com penetração para poke e execução à distância.;Q cura e R escuda com Pedra Lunar e Redenção para sustentar aliados.
147|poke,burn,shields|Q-E e R com AP para pressionar antes de iniciar.;Habilidades repetidas mantêm dano de queimadura e lentidão.;W duplo e R com poder de escudo para proteger o time.
875|fighter,crit_burst,armor|Vida alimenta o W e AD sustenta ataques durante a luta.;Crítico e penetração nos ataques duplos para abater um alvo rapidamente.;E/R iniciam e resistências permitem absorver dano antes do W.
35|burn,lethality,haste|Caixas e clone explodem com AP e queimadura em zonas preparadas.;Q e ataque pelas costas com penetração para eliminar um alvo.;Caixas e clone protegem a área enquanto Mandato e Redenção apoiam aliados.
27|ap_drain,burst,health|Veneno e Liandry mantêm dano enquanto corre entre os adversários.;AP e penetração para transformar veneno e arremesso em dano rápido.;Vida e resistências para lançar uma ameaça e manter o veneno na frente.
15|crit,ad_poke,crit_sustain|Ricochetes e crítico para atingir um grupo após limpar a onda.;Q nos dois sentidos com AD e penetração para poke.;Roubo de vida e escudo para sobreviver à aproximação e sustentar ataques.
72|health,fighter,aura|Vida e resistências para conduzir inimigos com E e R.;AD e vida para aumentar pressão de ataques e Q durante a luta.;Controle e itens de proteção para atuar junto do carry.
901|caster_ad,burn,health|Q e mana para empilhar a passiva com Fulgor e aceleração.;W e E com AP e queimadura para pressionar antes das cargas altas.;Vida e resistências para sobreviver enquanto o dano da passiva cresce.
37|shields,lich,haste|W e auras com Pedra Lunar para sustentação do grupo.;AP e Perdição de Lich nos ataques do Acorde, perdendo cura de itens.;Aceleração e velocidade para alternar auras e encontrar a janela de R.
16|healer,poke,health|Q prepara W e itens de cura para sustentar os aliados.;Q e E com AP para dano e silêncio em vez de cura máxima.;Warmog e vida para renovar a reserva de W entre lutas; cuidado com redução de cura.
50|ap_drain,burst,mana_tank|R e Criafendas para drenar vários inimigos em combate prolongado.;E seguido de W/Q com AP para explosão e picks.;R, lentidão e puxão sustentam uma frente resistente com mana.
517|ap_fighter,ap_assassin,crit_burst|W, passiva e Criafendas para trocas repetidas em curta distância.;AP e penetração para eliminar um alvo com E-W e ultimate roubada.;Críticos nos ataques entre habilidades; o dano mágico da passiva não ganha crítico.
134|burst,burn,mana_tank|Esferas e ultimate com penetração para eliminar um alvo.;Q e W repetidos com queimadura contra alvos resistentes.;E protege o carry e itens de mana/defesa compram tempo entre controles.
223|health,ap_assassin,attack_support|Vida amplifica o kit e permite salvar aliados com R.;Q e W com AP para dano e entradas explosivas.;Ataques com Alvorada e proteção do R como apoio contextual.
163|burn,burst,haste|Q e campos de E sustentam queimadura na passagem estreita.;W-E com AP de explosão para punir uma aproximação.;E e W controlam entradas com Mandato e Redenção a favor da equipe.
91|lethality,fighter,crit_burst|Q e W com penetração para eliminar antes da resposta.;Vida e Conquistador para repetir passiva durante a luta.;Ataques críticos após Q para uma janela curta, com menos aceleração de combate.
44|healer,armor,onhit|Ataques renovam Q e E enquanto os itens amplificam a cura.;W, armadura e invulnerabilidade para proteger contra mergulho físico.;Passiva reinicia ataques e acelera habilidades; precisa de acesso constante ao alvo.
18|crit,lethality,onhit|Ataques críticos e E carregado para pressão em um alvo.;AD e penetração para a explosão do E, sem escalar o dano mágico do salto.;Velocidade de ataque carrega E e aplica efeitos ao contato contra a frente.
48|trinity,crit_melee,health|Q e Fulgor para duelar enquanto R retira resistências.;Ataques críticos e sustento com a velocidade do W.;Vida e resistências para pillar, R e ocupação de espaço a favor do time.
23|crit_melee,lethality,ap_drain|Crítico e sustento aproveitam a fúria e a janela imortal.;E e ataques com AD e penetração para alcançar e eliminar frágeis.;AP aumenta cura de Q e dano de E; opção contextual de sustain e rotações.
4|burst,onhit,haste|Carta dourada seguida de Q com AP para dano concentrado.;E e W aplicam pressão com velocidade de ataque e efeitos ao contato.;Cartas douradas frequentes e Redenção para preparar o dano dos aliados.
77|health,udyr_ap,crit_burst|R e W com vida para sustentar a frente e controlar a zona.;R despertado com AP e queimadura para pressionar um grupo.;Q despertado, crítico e penetração no estilo Saitama, com pouca resistência.
6|fighter,onhit,health|Vida e Cutelo reforçam a presença durante W e passiva.;Efeitos ao contato no W têm eficiência reduzida; alternar ataques fora dele quando possível.;Vida e resistências para controle com E e ameaça de execução do R.
110|onhit,varus_ap,ad_poke|W e ataques rápidos para derrubar a linha de frente.;AP valoriza detonações das marcas do W com Q/E e R.;Q carregado com penetração para poke à distância antes de entrar.
67|onhit,lethality,iceborn|Ataques rápidos repetem W contra tanques.;Q e E físicos com penetração: opção de alvo frágil, sem aumentar dano verdadeiro do W.;Manopla, vida e resistência para kite e duelos longos mantendo o W.
45|burst,burn,mana_tank|AP da passiva e ultimate para execução após a gaiola.;Q/W repetidos mantêm queimadura em alvos controlados.;Armadura, mana e gaiola para sobreviver enquanto o AP da passiva cresce.
161|poke,burn,haste|Alcance e geometria de Q para preparar a ultimate.;Habilidades em área mantêm queimadura contra grupos resistentes.;E e lentidão apoiam aliados com Mandato e Redenção, sem fingir amplificar dano verdadeiro.
711|burst,burn,aura|Medo e R preparam a explosão e os resets.;Q e E repetidos queimam quem tenta avançar.;Medo para interromper mergulhos com Solari e Redenção protegendo o carry.
254|fighter,lethality,health|AD e vida para entrar com Q/R e continuar batendo.;Q e R com penetração para eliminar um alvo isolado.;Controle garantido do R e resistências para comprar tempo na linha de frente.
234|onhit,crit_burst,fighter|Q e passiva com efeitos ao contato até a primeira possessão.;Crítico para acelerar a eliminação inicial e buscar o reset.;Vida e resistência para lutar perto da frente e esperar a primeira alma.
112|poke,burn,mana_tank|E de alcance e Q para dano mágico com reposicionamento.;Ultimate e E mantêm queimadura em grupos.;W e Q para controle e escudo com itens de mana e defesa.
8|ap_assassin,ap_drain,health|AP de explosão para E-R e execução durante a aproximação.;Cura de Q e Criafendas sustentam mais de uma rotação.;Vida e resistência para segurar recursos e manter a ameaça da ultimate.
106|health,ap_fighter,trinity|W e resistências para sustentar a linha de frente.;Na'Shor e AP valorizam passiva e E em lutas longas.;Q-W com Fulgor e AD para trocas de lutador.
19|fighter,ap_fighter,crit_melee|Cura de Q e ataques com vida para sustentar o combate.;AP no Q com Na'Shor e Criafendas para dano misto.;Críticos e velocidade de ataque para duelos, com maior risco de explodir na entrada.
62|fighter,lethality,health|Q e clone com AD/vida para repetir as duas ativações de R.;E-Q e ultimate com penetração para explodir a retaguarda.;Controle em área e resistências quando falta iniciação na equipe.
498|crit,ad_poke,crit_sustain|Críticos e velocidade preparam penas e dano sustentado.;Q e retorno de penas com AD e penetração para poke.;Roubo de vida e Escudo Imortal para sobreviver até o próximo E/R.
101|poke,burn,haste|Q e R pressionam pela distância com amplificação de alcance.;Habilidades repetidas mantêm queimadura contra a linha de frente.;E e W controlam entradas com Mandato e Redenção, trocando explosão por apoio.
5|fighter,crit_burst,ap_fighter|Q e vida para sustentar trocas enquanto R isola a luta.;Q e ataques críticos para dano concentrado no alvo alcançado.;Na'Shor e AP valorizam W/E e a cura da passiva em combates longos.
157|crit_melee,fighter,health|Crítico e velocidade de ataque aproveitam a passiva e Q.;AD e vida para manter Conquistador sem depender de críticos.;Tornado e R dão controle com resistências; precisa de dano vindo dos aliados.
777|crit_melee,fighter,health|Crítico na passiva e ataques para pressão sustentada.;Vida e AD para lutas mais longas com W e Conquistador.;Q3 e R iniciam com vida e resistências, sacrificando a ameaça de execução.
83|fighter,lethality,ap_drain|Q e vida permitem pressionar com os aliados invocados.;AD e penetração nos andarilhos após acertar E.;E tem escalamento AP e marca para invocações; queimadura é contextual, sem AP nos andarilhos.
804|onhit,crit_sustain,lethality|Ataques em sequência para pressão sustentada e efeitos ao contato.;Crítico e sustento para sobreviver à aproximação.;Penetração física para poke e alvos frágeis, com menor dano prolongado dos ataques.
350|shields,poke,haste|Escudos e cura no aliado vinculado com poder de suporte.;Q com AP para pressionar antes de uma luta, com menos escudo e cura.;Aceleração para repetir Q/E e velocidade para reposicionar o melhor amigo.
904|fighter,crit_melee,health|AD e vida para acumular Determinação sem cair antes da cura.;Q de ataques duplos com crítico e roubo de vida.;Vida e resistência para sobreviver até a Determinação e iniciar com R.
154|health,ap_assassin,aura|Vida e cura dos fragmentos sustentam E e controle em área.;E-R com AP para uma entrada explosiva e de alto risco.;E/R afastam ameaças enquanto Solari e Redenção protegem o grupo.
238|lethality,fighter,crit_burst|Sombras e shurikens com penetração para eliminar o alvo do R.;AD e vida para repetir habilidades e sobreviver após usar o combo.;Ataques críticos nos intervalos do combo, sem transformar o dano do R em crítico.
221|crit,onhit,fighter|Q funciona como ataque e cresce com crítico e velocidade.;Q aplica efeitos ao contato para pressão sustentada.;Vida e Cutelo para jogar a curta distância com mobilidade, perdendo pico de crítico.
115|poke,burn,haste|Q e R com AP para pressão de alcance e explosão.;Minas e bombas mantêm queimadura e lentidão na passagem.;W/E para zoneamento, Mandato e Redenção como apoio ao grupo.
26|haste,burst,shields|E e W aceleram aliados e renovam o controle das bombas.;Bombas duplas com AP para explosão em área.;Itens de proteção ajudam o time e o poder de cura amplia o R, sem criar escudo no kit.
142|poke,burst,haste|Q de longa distância após E para picks e pressão.;Combo de alcance curto com penetração para uma janela de explosão.;Sono e lentidão com Mandato e Redenção para preparar o dano aliado.
143|burn,burst,haste|Plantas mantêm queimadura enquanto E e R controlam o avanço.;E-R e plantas com AP de explosão contra frágeis.;Raiz e plantas lentas aplicam Mandato com Redenção para apoio.
54|armor,malphite_ap,aura|Armadura reforça o kit e R permite iniciar contra dano físico.;R com AP e Malignância para eliminar um grupo frágil.;R para contra-iniciar e Solari/Redenção para proteger os aliados.
21|crit,mf_ap,ad_poke|Crítico e ataques alternados com a passiva para dano físico.;E mantém queimadura e lentidão, com Malignância no R.;Q e R físicos com penetração para punir quem fica agrupado.
102|health,shyvana_ap,crit_melee|Vida e resistências para entrar em forma de dragão.;E de dragão com AP e Na'Shor para dano de explosão e ataques.;Q e ataques com crítico para duelo, exigindo acesso seguro ao alvo.
75|trinity,nasus_ap,health|Q com Fulgor e vida para crescer durante a partida.;E maximizado com AP e queimadura para controle de zona.;W e R para absorver pressão enquanto as cargas de Q continuam crescendo.
29|crit,twitch_ap,onhit|R e crítico para perfurar a equipe em linha.;AP amplifica veneno e E, com Na'Shor para aplicar marcas.;Velocidade de ataque e dano ao contato contra uma frente resistente.
412|aura,crit_burst,burn|Lanterna e controle para manter o carry vivo.;Ataques críticos acompanham o E carregado; o bônus mágico do E não recebe crítico.;Escalamentos AP de Q/E/R com queimadura para punir entradas.
111|armor,burst,aura|Gancho e ultimate para iniciar com resistência.;Q-E-R com AP para explodir um alvo controlado.;Controle perto do carry e itens de proteção para absorver o mergulho.
17|burn,onhit,haste|Cogumelos e veneno mantêm queimadura em zonas de passagem.;E e velocidade de ataque para pressão sustentada em alvos visíveis.;Cegueira e cogumelos com Mandato e Redenção apoiam aliados.
89|armor,ap_assassin,onhit|W e controles para travar o alvo durante a iniciação.;Q-E-R com AP de explosão quando já existe outra linha de frente.;Q reinicia ataques e o controle abre tempo para aplicar efeitos ao contato.
53|aura,blitz_ap,crit_burst|Q e E criam picks enquanto itens de proteção seguram a resposta.;Q e R com AP, usando E para aplicar Perdição de Lich.;E e ataques críticos contra um alvo puxado; não contar com crítico no dano mágico do R.
98|health,ap_fighter,crit_burst|Vida e resistência reforçam a linha de frente e o escudo da passiva.;AP fortalece Q e escudo de R, com Na'Shor para ataques prolongados.;Q e críticos para dano pontual, sem trocar a proteção de W por uma entrada cega.
432|lich,aura,onhit|Meep e ataques com Perdição de Lich para pressão mágica.;Redenção, Solari e Warmog dão apoio e resistência para usar o R.;Velocidade de ataque e efeitos ao contato aproveitam ataques com meeps.
145|onhit,kaisa_ap,crit_sustain|Ataques e efeitos ao contato para acumular a passiva.;W evoluído com AP e Foco do Horizonte para poke, priorizando atingir 100 AP.;Crítico e sustento para jogar por Q e ataques sem depender do poke do W.
14|health,lethality,crit_burst|Vida da passiva e controle de Q/R para uma frente resistente.;Q e R com penetração para punir frágeis e ameaçar torres.;Críticos nos ataques e na passiva após morrer, com pouca margem defensiva.
43|shields,poke,health|Mantra-E e poder de escudo para proteger e acelerar a equipe.;Mantra-Q com AP para pressão e explosão à distância.;Mantra-W cura pela vida perdida, com vida e resistência para atrair foco.
96|onhit,kog_ap,crit_sustain|W e ataques rápidos para derreter tanques.;Arcanjo, Liandry e Rylai para artilharia do R com mana.;Crítico e roubo de vida para bater com proteção contra mergulho.
57|health,maokai_ap,aura|Passiva e resistência para absorver dano e iniciar com W/R.;Mudas e ultimate com AP e queimadura para negar a passagem.;W/R protegem o carry com Solari e Redenção quando já existe outro tanque.
25|burn,burst,shields|W mantém queimadura enquanto Q e R prendem o avanço.;Q e R com AP de explosão para punir um alvo sem mobilidade.;E e controle com poder de escudo para defender o carry de dano mágico e controle.
63|burn,burst,haste|Passiva e habilidades espalham queimadura em grupos.;AP e penetração para combo de atordoamento e explosão rápida.;Atordoamento e R com Mandato e Redenção para complementar uma equipe já ofensiva.
"""

def _curation_rows():
    rows = {}
    for line in _CURATION_ROWS.strip().splitlines():
        identifier, recipes, notes = line.split('|')
        keys, descriptions = recipes.split(','), notes.split('.;')
        if int(identifier) in rows or len(keys) != 3 or len(descriptions) != 3:
            raise ValueError('Curadoria deve ter três estratégias: ' + identifier)
        rows[int(identifier)] = [dict(blueprint=key, note=note.rstrip('.') + '.') for key,note in zip(keys,descriptions)]
    if set(rows) != set(CHAMPIONS):
        raise ValueError('Cobertura de campeões ARAM incompleta.')
    return rows

CURATION = _curation_rows()

# Ajustes deliberados por campeão/variante. A receita compartilhada é apenas o
# ponto de partida; estas escolhas preservam os escalamentos e a função do kit.
# Índices 1, 2, 3 correspondem às três abas, não a uma ordenação por popularidade.
OVERRIDES = {
 (266,1):dict(core=[6692,6610,3161],complement=[3053,3065]),
 (103,1):dict(core=[3118,4628,3089]),
 (84,1):dict(core=[3152,4645,3157],complement=[3089,3135]),
 (166,3):dict(page='pta'),
 (799,1):dict(core=[6692,3071,6333],complement=[3053,3065]),
 (32,1):dict(core=[3068,2502,6665],complement=[3065,3075]),
 (34,1):dict(core=[3003,6653,3116]),
 (1,1):dict(core=[6655,4645,3157],complement=[3089,3135]),
 (22,1):dict(core=[6672,3085,3031],complement=[3036,3072]),
 (22,3):dict(core=[3004,6696,6694],complement=[3814,3142],starter=[3177,3070],name='Letalidade / Salva e utilidade'),
 (136,1):dict(core=[3116,6653,3089],complement=[3003,3135]),
 (268,1):dict(core=[3115,4645,3089],page='lethal'),
 (200,1):dict(core=[6672,3153,3091],complement=[3124,3072]),
 (201,2):dict(core=[3084,2502,6665],complement=[3065,3075]),
 (233,1):dict(core=[6610,3071,3053]),
 (164,1):dict(core=[3078,3074,3053],complement=[6333,3065]),
 (69,1):dict(core=[3003,6653,3116],boots=[],complement=[3089,3135]),
 (69,2):dict(boots=[]),
 (69,3):dict(boots=[],complement=[3222,3190]),
 (31,3):dict(name='On-Hit / Voracidade e espinhos',skills='EWQ'),
 (42,1):dict(core=[3078,6676,3031],complement=[3036,3072],page='fleet'),
 (42,2):dict(core=[3004,6694,3161],name='AD / Foguetes e aceleração',page='conqueror'),
 (122,1):dict(core=[6631,3053,6333],complement=[3071,3065]),
 (36,1):dict(core=[3084,3083,3065],complement=[2502,3075]),
 (119,1):dict(core=[6676,3031,3036],complement=[3094,3072]),
 (245,1):dict(core=[3152,3100,3089],complement=[3157,3135]),
 (60,3):dict(name='On-Hit / Aranha duelista',skills='WQE'),
 (81,1):dict(page='pta'),
 (81,3):dict(page='grasp',name='Bruiser / Manopla e kite'),
 (9,1):dict(core=[3118,6653,3157],complement=[3089,3135],page='harvest'),
 (114,1):dict(core=[3074,3078,6333],complement=[3053,3065],page='conqueror'),
 (105,3):dict(core=[3115,3153,3091],complement=[3124,3072]),
 (3,1):dict(core=[2502,3065,6665],complement=[3075,4401]),
 (41,1):dict(core=[3508,6676,3031],complement=[3036,3072],page='fleet'),
 (41,3):dict(name='AP / Bombardeio e cura',skills='QWE'),
 (86,1):dict(core=[6631,3046,3053],complement=[3071,6333]),
 (150,1):dict(core=[3078,3071,3053],complement=[6333,3065]),
 (79,1):dict(core=[6657,4629,3119],complement=[3157,3065]),
 (104,1):dict(core=[6676,3031,3036],complement=[3072,3046],page='fleet'),
 (887,1):dict(core=[3115,4633,3089],complement=[3157,3135]),
 (120,1):dict(core=[3161,6610,3053],complement=[6333,3065]),
 (74,1):dict(core=[2503,6653,3157],complement=[3116,3089]),
 (910,3):dict(name='Suporte / Escudo do livro W',skills='WQE'),
 (420,1):dict(core=[3071,3053,6610],complement=[6333,3065]),
 (39,1):dict(core=[3153,3091,6333],complement=[3053,3071],page='conqueror'),
 (39,2):dict(name='AP / Dança Desafiadora e ultimate',skills='WEQ'),
 (427,1):dict(skills='EQW'),
 (427,2):dict(name='AP / Final Boss Margarida',skills='EQW'),
 (427,3):dict(skills='EQW',complement=[6616,3222]),
 (40,1):dict(skills='EWQ'),
 (40,2):dict(skills='WQE'),
 (40,3):dict(skills='WEQ'),
 (59,3):dict(name='AP / E-Max com Aery',skills='EQW'),
 (24,1):dict(core=[3078,3153,3053],complement=[6333,3065]),
 (24,2):dict(name='AP / W e passiva do R',skills='WQE'),
 (24,3):dict(name='Crítico / Explosão após o E',skills='WQE'),
 (126,3):dict(complement=[3109,3222]),
 (202,1):dict(core=[6676,3094,3031],complement=[3036,3072]),
 (202,3):dict(page='comet',name='AD / Limpeza e alcance utilitário'),
 (222,1):dict(core=[3032,3085,3031],complement=[3036,3072]),
 (222,2):dict(page='pta'),
 (897,1):dict(core=[6662,2502,6665],complement=[3065,3075],page='grasp'),
 (897,2):dict(core=[3078,3053,6333],complement=[3071,3065],name='Bruiser / Dano em Tudo ou Nada'),
 (897,3):dict(name='Frontline / Anti-magia e proteção'),
 (429,1):dict(core=[3153,3124,3085],complement=[3091,3072]),
 (30,1):dict(core=[2503,6653,3089],complement=[3135,3157],page='harvest'),
 (38,1):dict(core=[3003,3118,3089],complement=[3157,3135],page='conqueror'),
 (55,2):dict(name='On-Hit / Adagas e Lotus',skills='EQW',page='conqueror'),
 (10,1):dict(core=[3115,3089,3124],page='lethal'),
 (10,3):dict(skills='WQE'),
 (141,1):dict(name='Rhaast / Lutador e cura'),
 (141,2):dict(name='Assassino das Sombras / Letalidade'),
 (141,3):dict(name='Rhaast / Frontline de vida'),
 (85,1):dict(core=[3152,3157,3089],complement=[4645,3135]),
 (85,2):dict(skills='WQE'),
 (121,1):dict(core=[6698,126697,6694],complement=[3814,6699]),
 (121,3):dict(skills='WQE'),
 (203,1):dict(core=[6672,3091,3124],complement=[3153,3072]),
 (240,1):dict(core=[3074,3071,3053],complement=[6333,3065]),
 (7,1):dict(core=[6655,4645,3135],complement=[3089,3157]),
 (64,1):dict(core=[6610,3161,3053],complement=[6333,3065]),
 (64,2):dict(name='Letalidade / Húbris e execução'),
 (64,3):dict(name='Suporte / Escudo gigante no W',skills='WQE',starter=[3112,2003],complement=[6621,4629]),
 (876,1):dict(core=[6653,4633,4629],complement=[3157,3089],page='conqueror'),
 (127,1):dict(core=[3118,3157,4645],complement=[3089,3135]),
 (805,1):dict(blueprint='ap_onhit',name='AP / Pregos e dano ao contato',page='pta',note='AP e ataques rápidos aproveitam o dano mágico da passiva; manter a janela de recuperação do W.'),
 (805,2):dict(blueprint='ap_assassin',name='AP / Exorcismo explosivo',note='AP e penetração para eliminar um alvo com as habilidades e a passiva.'),
 (805,3):dict(blueprint='health',name='Bruiser / Vida e recuperação',note='Resistências ajudam a atravessar a janela de dano próprio do W; perde bastante poder de execução.'),
 (236,1):dict(core=[3508,6675,3031],complement=[3036,3072],page='pta'),
 (236,2):dict(skills='WQE'),
 (117,1):dict(core=[6617,3504,6616],complement=[3107,6621]),
 (117,3):dict(skills='EQW'),
 (99,3):dict(skills='WEQ'),
 (90,1):dict(core=[2503,6653,3116],page='harvest'),
 (800,3):dict(skills='WQE'),
 (902,3):dict(complement=[6617,3091]),
 (82,1):dict(core=[3116,4633,6653],complement=[3065,3157],page='conqueror'),
 (950,1):dict(core=[6698,6692,6694],complement=[3814,126697]),
 (267,1):dict(skills='WEQ'),
 (267,3):dict(skills='EWQ',complement=[6616,3222]),
 (76,2):dict(skills='EQW'),
 (76,3):dict(name='Suporte / Cura de E',skills='EQW'),
 (895,1):dict(core=[6676,3031,3036],complement=[3072,6673],page='conqueror'),
 (56,1):dict(core=[6631,3071,3053],complement=[6333,3065]),
 (20,3):dict(complement=[3222,3190],skills='EWQ'),
 (2,1):dict(core=[6631,3053,6333],complement=[3065,3071]),
 (61,3):dict(skills='EQW'),
 (516,2):dict(name='AP / Sopro e queimadura',skills='WQE'),
 (80,1):dict(core=[6692,3071,3161],complement=[3053,6333]),
 (555,2):dict(core=[6692,6333,3156],complement=[3161,3814],name='AD / Resistências e aceleração'),
 (555,3):dict(core=[3190,3107,3110],complement=[3222,3156],name='Utilidade / Peel com resistências'),
 (133,1):dict(core=[3087,3094,3031],complement=[3036,3072],page='fleet'),
 (497,1):dict(skills='EWQ'),
 (497,2):dict(skills='WQE'),
 (33,2):dict(name='AP / Bola demolidora'),
 (526,2):dict(name='AP / Magnetismo explosivo'),
 (888,1):dict(skills='EWQ'),
 (888,3):dict(skills='WEQ'),
 (58,1):dict(core=[6692,6610,3053],complement=[6333,3065]),
 (107,2):dict(name='AP / Rugido duplo',skills='WQE'),
 (107,3):dict(name='Crítico / Predador de ataques'),
 (92,1):dict(core=[6692,3161,6610],complement=[6333,3053]),
 (68,1):dict(core=[6653,4645,3157],complement=[3089,3135],page='comet'),
 (13,1):dict(core=[6657,3003,3089],complement=[3135,3157]),
 (360,1):dict(core=[6676,3031,3072],complement=[3036,6673],page='conqueror'),
 (113,2):dict(skills='QEW'),
 (235,1):dict(core=[3094,3031,3036],complement=[3072,6673]),
 (235,3):dict(skills='QWE'),
 (147,3):dict(skills='WQE'),
 (875,1):dict(core=[6631,2501,3053],complement=[3748,3065]),
 (875,2):dict(core=[126697,6676,3031],complement=[3036,3072],name='Crítico / Letalidade nos punhos'),
 (35,2):dict(skills='EQW'),
 (35,3):dict(skills='WQE'),
 (15,1):dict(core=[3508,6675,3031],complement=[3036,3072]),
 (27,1):dict(core=[3116,6653,4633],complement=[3065,3157],page='conqueror'),
 (72,2):dict(core=[3748,3071,3053],complement=[3065,6333]),
 (901,3):dict(core=[3084,3748,3065],complement=[3071,2502],name='Bruiser / Vida e Hidra'),
 (37,1):dict(skills='WQE'),
 (37,2):dict(skills='QWE'),
 (37,3):dict(skills='EWQ',complement=[6616,3222]),
 (16,1):dict(core=[6617,6621,3504],complement=[3107,6616],page='aery',skills='WQE'),
 (16,3):dict(core=[3083,3065,3107],complement=[6617,3222],page='guardian',name='Suporte / Warmog e reserva de vida',skills='WQE'),
 (50,1):dict(core=[6653,4633,3116],complement=[3065,3157],page='conqueror'),
 (517,1):dict(core=[4629,4633,3157],complement=[3089,3135],name='AP / Lutador de W e passiva',skills='WEQ'),
 (517,2):dict(skills='EWQ'),
 (517,3):dict(core=[3078,3031,6673],complement=[3036,3072],name='Crítico / Ataques entre passivas',skills='WEQ'),
 (134,1):dict(core=[6655,4645,3135],complement=[3089,3157]),
 (223,2):dict(name='AP / Língua e mergulho'),
 (18,2):dict(name='Letalidade / Bomba Explosiva',skills='EQW'),
 (18,3):dict(page='pta'),
 (48,1):dict(core=[3078,3748,3065],complement=[3053,6333]),
 (23,3):dict(name='AP / Cura de Q e giros',skills='QEW'),
 (4,1):dict(core=[6655,3100,3089]),
 (4,2):dict(skills='EWQ'),
 (4,3):dict(skills='WQE'),
 (77,1):dict(core=[3068,2502,3065],complement=[6665,3075],skills='RWE'),
 (77,2):dict(skills='RWE'),
 (77,3):dict(core=[126697,6676,3031],complement=[3036,3153],name='Crítico / Q despertado Saitama',skills='QEW'),
 (6,1):dict(core=[3071,3053,3748],complement=[6333,3065],page='pta'),
 (6,2):dict(core=[3153,3091,6672],complement=[3124,3072],page='fleet'),
 (110,1):dict(core=[3153,3124,6672],skills='WQE'),
 (110,2):dict(skills='WQE'),
 (110,3):dict(skills='QEW'),
 (67,2):dict(name='Letalidade / Rolamento e Condenar',skills='QEW'),
 (67,3):dict(skills='WQE'),
 (161,1):dict(page='harvest'),
 (711,1):dict(core=[3118,4645,3089]),
 (254,1):dict(core=[6610,3071,3053],complement=[6333,3065]),
 (234,1):dict(core=[3153,6672,3091],complement=[3072,3124],page='conqueror'),
 (234,3):dict(page='pta'),
 (112,1):dict(core=[6655,3100,3089]),
 (8,1):dict(core=[3152,4629,3089],complement=[3157,3135],page='tempo'),
 (106,1):dict(core=[6662,2502,3065],complement=[3084,6665]),
 (106,3):dict(page='pta'),
 (19,2):dict(page='pta',name='AP / Mordida e sustento'),
 (62,1):dict(core=[6610,3071,3053],complement=[6333,3065]),
 (498,1):dict(core=[3508,6675,3031],complement=[3036,3072]),
 (5,1):dict(core=[6610,3161,3053],complement=[6333,3065]),
 (5,3):dict(page='pta'),
 (157,1):dict(core=[3153,3046,3031],complement=[6673,3036]),
 (777,1):dict(core=[3153,6673,3031],complement=[6333,3036]),
 (83,1):dict(core=[3078,3071,3053],complement=[6333,3065]),
 (83,3):dict(core=[6653,3116,4633],complement=[3157,3065],name='AP / E e pressão de invocações',skills='EQW'),
 (804,1):dict(blueprint='crit',note='Críticos ativam o dano mágico adicional da passiva; manter ataques seguros durante a transformação.'),
 (804,2):dict(blueprint='onhit',page='pta',note='Q e ataques rápidos pressionam a frente com efeitos ao contato, trocando pico de crítico por constância.'),
 (804,3):dict(blueprint='crit_sustain',note='Crítico, roubo de vida e Escudo Imortal para resistir a mergulhos antes de reposicionar.'),
 (350,1):dict(skills='EQW'),
 (350,3):dict(skills='EQW',complement=[6616,3222]),
 (904,1):dict(core=[3078,6610,3053],complement=[6333,3065]),
 (238,1):dict(core=[6698,126697,6694],complement=[3814,6699]),
 (221,1):dict(core=[3087,3085,3031],complement=[3036,3072]),
 (221,2):dict(page='pta'),
 (26,1):dict(skills='EQW'),
 (26,3):dict(core=[6617,3107,6621],complement=[3222,3190],page='guardian',name='Suporte / Proteção e Renascimento',skills='EWQ'),
 (142,2):dict(core=[3100,4645,3089],name='AP / Passiva e explosão de perto'),
 (21,1):dict(core=[6676,3031,3036],complement=[3072,3094],page='pta'),
 (21,2):dict(skills='EWQ'),
 (21,3):dict(page='harvest'),
 (102,2):dict(skills='EWQ'),
 (102,3):dict(skills='QWE'),
 (75,1):dict(core=[3078,6333,3065],complement=[3053,3071]),
 (75,2):dict(skills='EWQ'),
 (29,1):dict(core=[3153,3085,3031],complement=[3036,3072]),
 (29,2):dict(skills='EWQ'),
 (29,3):dict(page='pta'),
 (412,1):dict(skills='QWE'),
 (412,2):dict(name='Crítico / Ceifador de ataques',skills='EQW'),
 (412,3):dict(name='AP / Correntes e Caixa',skills='EQW'),
 (17,1):dict(core=[3118,6653,3089],complement=[3135,3157]),
 (17,3):dict(complement=[3222,3190]),
 (53,3):dict(name='Crítico / Punho poderoso',skills='EWQ'),
 (98,2):dict(name='AP / Espada e escudo global',skills='QEW'),
 (98,3):dict(name='Crítico / Golpes da Espada Espiritual',skills='QEW'),
 (432,1):dict(core=[3100,3094,3089],complement=[3115,3157],page='harvest'),
 (432,3):dict(page='lethal'),
 (145,1):dict(core=[6672,3124,3115],complement=[3091,3089],skills='QEW'),
 (145,2):dict(skills='WQE'),
 (14,1):dict(core=[3084,3748,2502],complement=[3065,6665]),
 (43,1):dict(skills='EQW'),
 (43,3):dict(name='Tank / Mantra-W e resistência',skills='WQE'),
 (96,2):dict(skills='EQW'),
 (25,3):dict(skills='EQW'),
}

# Sem mana: nenhuma página desperdiça Faixa de Fluxo de Mana ou Presença de Espírito.
# Regeneração de mana em itens de suporte pode ser um custo inevitável de seu passivo.
NO_MANA = {266,84,799,200,233,36,86,150,55,85,240,64,82,58,107,92,68,98,102,23,234,8,154,238,157,777,421}


def _strategy(champion_id, index):
    choice = copy.deepcopy(CURATION[champion_id][index - 1])
    override = copy.deepcopy(OVERRIDES.get((champion_id,index), {}))
    key = override.pop('blueprint', choice['blueprint'])
    recipe = copy.deepcopy(BLUEPRINTS[key])
    recipe['note'] = choice['note']
    recipe.update(override)
    if champion_id in NO_MANA:
        # Randuin mantém a alternativa defensiva física sem mana desperdiçada.
        for group in ('starter','boots','core','complement','situational'):
            recipe[group] = [3143 if i == 3110 else i for i in recipe[group]]
    # Componentes de uma receita que passou a fazer parte do núcleo não se repetem
    # como complementos ou sugestões alternativas na mesma variante.
    used = set(recipe['core'])
    recipe['complement'] = [i for i in recipe['complement'] if i not in used]
    used.update(recipe['complement'])
    recipe['situational'] = [i for i in recipe['situational'] if i not in used]
    return recipe


def _rune_page(key, champion_id):
    primary, secondary, selected = PAGES[key]
    selected = selected[:]
    if champion_id in NO_MANA:
        selected = [{8226:8275,8009:9111}.get(i,i) for i in selected]
    return primary, secondary, selected


def editorial(rules=None, champion_id=None):
    """519 linhas no contrato já consumido pelo renderizador rico e guia de compras."""
    rows = []
    champions = CHAMPIONS.items() if champion_id is None else [(champion_id, CHAMPIONS[champion_id])] if champion_id in CHAMPIONS else ()
    for champion_id, champion_name in champions:
        for index in (1,2,3):
            recipe = _strategy(champion_id,index)
            primary, secondary, selected = _rune_page(recipe['page'],champion_id)
            row = clean_complete({
                'id':f'aram-main-{champion_id}-{index}',
                'champion_id':champion_id,'champion_name':champion_name,
                'role':'ARAM','mode':'ARAM','patch':PATCH,
                'name':recipe['name'],'style':recipe['note'],
                'primary':primary,'secondary':secondary,'runes':selected,
                'items':{group:recipe[group][:] for group in ('starter','boots','core','complement','situational')},
                'purchase_order':recipe['core'][:],'order_basis':'editorial',
                'skill_order':aram_skill_order(champion_id,recipe.get('skills')),
                'main_aram':True,
            }, rules)
            if row is not None:
                rows.append(row)
    return rows


def loadouts(rules=None):
    """Contrato de ativação e prévia de runas; nunca escreve uma página no cliente."""
    return [{
        'id':row['id'],'champion_id':row['champion_id'],'champion_name':row['champion_name'],
        'mode':'ARAM','role':'ARAM','name':row['name'],'summary':row['style'],
        'build':{key+'_ids':row['items'][key][:] for key in ('starter','boots','core')},
        'runes':{'primaryStyleId':row['primary'],'subStyleId':row['secondary'],'selectedPerkIds':row['runes'][:]},
    } for row in editorial(rules)]


# Nomes, preços e receitas oficiais fixados no Data Dragon 16.23.1.
# Inclui os componentes para a Trilha de Compras funcionar sem consulta externa.
ITEM_NAMES = {'1001': 'Botas',
 '1004': 'Amuleto da Fada',
 '1006': 'Pérola do Rejuvenescimento',
 '1011': 'Cinto do Gigante',
 '1018': 'Capa da Agilidade',
 '1026': 'Varinha Explosiva',
 '1027': 'Cristal de Safira',
 '1028': 'Cristal de Rubi',
 '1029': 'Couraça de Pano',
 '1031': 'Cota de Malha',
 '1033': 'Manto Anula-Magia',
 '1036': 'Espada Longa',
 '1037': 'Picareta',
 '1038': 'Espada G. p. C.',
 '1042': 'Adaga',
 '1043': 'Arco Recurvo',
 '1052': 'Tomo Amplificador',
 '1053': 'Cetro Vampírico',
 '1057': 'Capa Negatron',
 '1058': 'Bastão Desnecessariamente Grande',
 '2003': 'Poção de Vida',
 '2019': 'Sigilo de Aço',
 '2020': 'Brutalizador',
 '2021': 'Tunelizador',
 '2022': 'Partícula Brilhante',
 '2051': 'Berrante do Guardião',
 '2065': 'Hino Bélico de Shurelya',
 '2420': 'Armaguarda da Caçadora',
 '2501': 'Armadura Sangrenta do Suserano',
 '2502': 'Desespero Eterno',
 '2503': 'Tocha de Chamas Negras',
 '2508': 'Cinzas do Destino',
 '3003': 'Cajado do Arcanjo',
 '3004': 'Manamune',
 '3006': 'Grevas do Berserker',
 '3020': 'Sapatos do Feiticeiro',
 '3024': 'Broquel Glacial',
 '3031': 'Gume do Infinito',
 '3032': 'Flechatroz de Yun Tal',
 '3033': 'Lembrete Mortal',
 '3035': 'Último Sussurro',
 '3036': 'Lembranças do Lorde Dominik',
 '3044': 'Fago',
 '3046': 'Dançarina Fantasma',
 '3047': 'Botas Galvanizadas de Aço',
 '3051': 'Machado Termestre',
 '3053': 'Sinal de Sterak',
 '3057': 'Fulgor',
 '3065': 'Semblante Espiritual',
 '3066': 'Couraça Lunar Alada',
 '3067': 'Gema Ardente',
 '3068': 'Égide de Fogo Solar',
 '3070': 'Lágrima da Deusa',
 '3071': 'Cutelo Negro',
 '3072': 'Sedenta por Sangue',
 '3074': 'Hidra Raivosa',
 '3075': 'Armadura de Espinhos',
 '3076': 'Colete Espinhoso',
 '3077': 'Tiamat',
 '3078': 'Força da Trindade',
 '3082': 'Carapaça do Vigia',
 '3083': 'Armadura de Warmog',
 '3084': 'Coração de Aço',
 '3085': 'Furacão de Runaan',
 '3086': 'Zelo',
 '3087': 'Faca de Statikk',
 '3089': 'Capuz da Morte de Rabadon',
 '3091': 'Limite da Razão',
 '3094': 'Canhão Fumegante',
 '3100': 'Perdição de Lich',
 '3102': 'Véu da Banshee',
 '3107': 'Redenção',
 '3108': 'Códex Demoníaco',
 '3109': 'Juramento do Cavaleiro',
 '3110': 'Coração Congelado',
 '3111': 'Passos de Mercúrio',
 '3112': 'Orbe do Guardião',
 '3113': 'Cintilação Etérea',
 '3114': 'Ídolo Proibido',
 '3115': "Dente de Na'Shor",
 '3116': 'Cetro de Cristal de Rylai',
 '3118': 'Malevolência',
 '3119': 'Aproximação Invernal',
 '3123': 'Chamado do Carrasco',
 '3124': 'Lâmina da Fúria de Guinsoo',
 '3133': 'Martelo de Guerra de Caulfield',
 '3134': 'Punhal Serrilhado',
 '3135': 'Cajado do Vazio',
 '3142': 'Lâmina Fantasma de Youmuu',
 '3143': 'Presságio de Randuin',
 '3144': 'Estilingue do Patrulheiro',
 '3145': 'Alternador Hextec',
 '3147': 'Máscara Assustadora',
 '3152': 'Explocinturão Hextec',
 '3153': 'Espada do Rei Destruído',
 '3155': 'Hexdrinker',
 '3156': 'Mandíbula de Malmortius',
 '3157': 'Ampulheta de Zhonya',
 '3158': 'Botas Ionianas da Lucidez',
 '3161': 'Lança de Shojin',
 '3165': 'Morellonomicon',
 '3177': 'Lâmina do Guardião',
 '3184': 'Martelo do Guardião',
 '3190': 'Medalhão dos Solari de Ferro',
 '3211': 'Capuz do Espectro',
 '3222': 'Bênção de Mikael',
 '3504': 'Turíbulo Ardente',
 '3508': 'Colhedor de Essência',
 '3748': 'Hidra Titânica',
 '3801': 'Braçadeira Cristalina',
 '3802': 'Capítulo Perdido',
 '3803': 'Catalisador das Eras',
 '3814': 'Limiar da Noite',
 '3916': 'Orbe do Oblívio',
 '4005': 'Mandato Imperial',
 '4401': 'Força da Natureza',
 '4628': 'Foco do Horizonte',
 '4629': 'Ímpeto Cósmico',
 '4630': 'Joia da Ruína',
 '4632': 'Barreira Verdejante',
 '4633': 'Criafendas',
 '4642': 'Espelho de Bandópolis',
 '4645': 'Chama Sombria',
 '6333': 'Dança da Morte',
 '6610': 'Céu Dividido',
 '6616': 'Cajado Aquafluxo',
 '6617': 'Regenerador de Pedra Lunar',
 '6620': 'Ecos de Helia',
 '6621': 'Auronúcleo',
 '6631': 'Quebrapassos',
 '6653': 'Tormento de Liandry',
 '6655': 'Eco de Luden',
 '6657': 'Bastão das Eras',
 '6660': 'Brasa de Bami',
 '6662': 'Manopla dos Glacinatas',
 '6665': "Jak'Sho, o Inconstante",
 '6670': 'Aljava Vespertina',
 '6672': 'Mata-Cráquens',
 '6673': 'Arco-escudo Imortal',
 '6675': 'Adaga Oscilante Navori',
 '6676': 'A Coletora',
 '6690': 'Retriz',
 '6692': 'Eclipse',
 '6694': 'Rancor de Serylda',
 '6695': 'Presa da Serpente',
 '6696': 'Arco do Axioma',
 '6698': 'Hidra Profana',
 '6699': 'Cicloespada Voltaica',
 '124011': 'Espada da Alvorada Florescente',
 '126697': 'Húbris'}

ITEM_DETAILS = {1001: {'cost': 300, 'boots': True, 'attributes': '25 de Velocidade de Movimento', 'from': []},
 1004: {'cost': 200, 'boots': False, 'attributes': '50% de Regeneração de Mana base', 'from': []},
 1006: {'cost': 300, 'boots': False, 'attributes': '100% de Regeneração de Vida base', 'from': []},
 1011: {'cost': 900, 'boots': False, 'attributes': '350 de Vida', 'from': [1028]},
 1018: {'cost': 600, 'boots': False, 'attributes': '15% de Chance de Acerto Crítico', 'from': []},
 1026: {'cost': 850, 'boots': False, 'attributes': '45 de Poder de Habilidade', 'from': []},
 1027: {'cost': 300, 'boots': False, 'attributes': '300 de Mana', 'from': []},
 1028: {'cost': 400, 'boots': False, 'attributes': '150 de Vida', 'from': []},
 1029: {'cost': 300, 'boots': False, 'attributes': '15 de Armadura', 'from': []},
 1031: {'cost': 800, 'boots': False, 'attributes': '40 de Armadura', 'from': [1029]},
 1033: {'cost': 400, 'boots': False, 'attributes': '20 de Resistência Mágica', 'from': []},
 1036: {'cost': 350, 'boots': False, 'attributes': '10 de Dano de Ataque', 'from': []},
 1037: {'cost': 875, 'boots': False, 'attributes': '25 de Dano de Ataque', 'from': []},
 1038: {'cost': 1300, 'boots': False, 'attributes': '40 de Dano de Ataque', 'from': []},
 1042: {'cost': 250, 'boots': False, 'attributes': '10% de Velocidade de Ataque', 'from': []},
 1043: {'cost': 700, 'boots': False, 'attributes': '15% de Velocidade de Ataque', 'from': [1042]},
 1052: {'cost': 400, 'boots': False, 'attributes': '20 de Poder de Habilidade', 'from': []},
 1053: {'cost': 900,
        'boots': False,
        'attributes': '15 de Dano de Ataque 7% de Roubo de Vida',
        'from': [1036]},
 1057: {'cost': 850, 'boots': False, 'attributes': '45 de Resistência Mágica', 'from': [1033]},
 1058: {'cost': 1200, 'boots': False, 'attributes': '65 de Poder de Habilidade', 'from': []},
 2003: {'cost': 50, 'boots': False, 'attributes': '', 'from': []},
 2019: {'cost': 1100,
        'boots': False,
        'attributes': '15 de Dano de Ataque 30 de Armadura',
        'from': [1029, 1036, 1029]},
 2020: {'cost': 1337,
        'boots': False,
        'attributes': '25 de Dano de Ataque 10 de Aceleração de Habilidade 5 de Letalidade',
        'from': [2022, 1037]},
 2021: {'cost': 1150, 'boots': False, 'attributes': '15 de Dano de Ataque 250 de Vida', 'from': [1036, 1028]},
 2022: {'cost': 250, 'boots': False, 'attributes': '5 de Aceleração de Habilidade', 'from': []},
 2051: {'cost': 950, 'boots': False, 'attributes': '150 de Vida', 'from': []},
 2065: {'cost': 2200,
        'boots': False,
        'attributes': '50 de Poder de Habilidade 15 de Aceleração de Habilidade 4% de Velocidade de '
                      'Movimento 125% de Regeneração de Mana base',
        'from': [3113, 4642]},
 2420: {'cost': 1600,
        'boots': False,
        'attributes': '40 de Poder de Habilidade 25 de Armadura',
        'from': [1052, 1029, 1052]},
 2501: {'cost': 3300, 'boots': False, 'attributes': '40 de Dano de Ataque 550 de Vida', 'from': [2021, 2021]},
 2502: {'cost': 2800,
        'boots': False,
        'attributes': '400 de Vida 50 de Armadura 15 de Aceleração de Habilidade',
        'from': [1031, 3067, 1028]},
 2503: {'cost': 2800,
        'boots': False,
        'attributes': '80 de Poder de Habilidade 600 de Mana 20 de Aceleração de Habilidade',
        'from': [3802, 2508]},
 2508: {'cost': 900, 'boots': False, 'attributes': '30 de Poder de Habilidade', 'from': [1052]},
 3003: {'cost': 2900,
        'boots': False,
        'attributes': '70 de Poder de Habilidade 600 de Mana 25 de Aceleração de Habilidade',
        'from': [3070, 3802, 3108]},
 3004: {'cost': 2900,
        'boots': False,
        'attributes': '35 de Dano de Ataque 500 de Mana 15 de Aceleração de Habilidade',
        'from': [3070, 3133, 1036]},
 3006: {'cost': 1100,
        'boots': True,
        'attributes': '30% de Velocidade de Ataque 45 de Velocidade de Movimento',
        'from': [1001, 1042, 1042]},
 3020: {'cost': 1100,
        'boots': True,
        'attributes': '12 de Penetração Mágica 45 de Velocidade de Movimento',
        'from': [1001]},
 3024: {'cost': 900,
        'boots': False,
        'attributes': '25 de Armadura 300 de Mana 10 de Aceleração de Habilidade',
        'from': [1029, 1027, 2022]},
 3031: {'cost': 3500,
        'boots': False,
        'attributes': '75 de Dano de Ataque 25% de Chance de Acerto Crítico 30% de Dano de Acerto Crítico',
        'from': [1038, 1037, 1018]},
 3032: {'cost': 3000,
        'boots': False,
        'attributes': '50 de Dano de Ataque 45% de Velocidade de Ataque 0% de Chance de Acerto Crítico',
        'from': [1038, 3144, 1036]},
 3033: {'cost': 3000,
        'boots': False,
        'attributes': '35 de Dano de Ataque 30% de Penetração de Armadura 25% de Chance de Acerto Crítico',
        'from': [3123, 3035, 1018]},
 3035: {'cost': 1450,
        'boots': False,
        'attributes': '20 de Dano de Ataque 18% de Penetração de Armadura',
        'from': [1036, 1036]},
 3036: {'cost': 3300,
        'boots': False,
        'attributes': '35 de Dano de Ataque 35% de Penetração de Armadura 25% de Chance de Acerto Crítico',
        'from': [3035, 6670]},
 3044: {'cost': 1100, 'boots': False, 'attributes': '15 de Dano de Ataque 200 de Vida', 'from': [1028, 1036]},
 3046: {'cost': 2650,
        'boots': False,
        'attributes': '65% de Velocidade de Ataque 25% de Chance de Acerto Crítico 10% de Velocidade de '
                      'Movimento',
        'from': [1042, 3086, 1042]},
 3047: {'cost': 1200,
        'boots': True,
        'attributes': '25 de Armadura 45 de Velocidade de Movimento',
        'from': [1001, 1029]},
 3051: {'cost': 1200,
        'boots': False,
        'attributes': '20 de Dano de Ataque 20% de Velocidade de Ataque',
        'from': [1036, 1042, 1036]},
 3053: {'cost': 3200,
        'boots': False,
        'attributes': '400 de Vida 20% de Tenacidade',
        'from': [1037, 2021, 1028]},
 3057: {'cost': 900, 'boots': False, 'attributes': '10 de Aceleração de Habilidade', 'from': [2022]},
 3065: {'cost': 2700,
        'boots': False,
        'attributes': '400 de Vida 50 de Resistência Mágica 10 de Aceleração de Habilidade 100% de '
                      'Regeneração de Vida base',
        'from': [3211, 3067]},
 3066: {'cost': 800,
        'boots': False,
        'attributes': '200 de Vida 4% de Velocidade de Movimento',
        'from': [1028]},
 3067: {'cost': 800,
        'boots': False,
        'attributes': '200 de Vida 10 de Aceleração de Habilidade',
        'from': [1028, 2022]},
 3068: {'cost': 2800,
        'boots': False,
        'attributes': '350 de Vida 50 de Armadura 10 de Aceleração de Habilidade',
        'from': [6660, 1031, 1028]},
 3070: {'cost': 400, 'boots': False, 'attributes': '240 de Mana', 'from': []},
 3071: {'cost': 3000,
        'boots': False,
        'attributes': '45 de Dano de Ataque 400 de Vida 20 de Aceleração de Habilidade',
        'from': [3044, 3067, 1037]},
 3072: {'cost': 3400,
        'boots': False,
        'attributes': '80 de Dano de Ataque 15% de Roubo de Vida',
        'from': [1038, 1037, 1053]},
 3074: {'cost': 3300,
        'boots': False,
        'attributes': '65 de Dano de Ataque 15 de Aceleração de Habilidade 12% de Roubo de Vida',
        'from': [3077, 1053, 3133]},
 3075: {'cost': 2450, 'boots': False, 'attributes': '150 de Vida 75 de Armadura', 'from': [3076, 1031, 1028]},
 3076: {'cost': 800, 'boots': False, 'attributes': '30 de Armadura', 'from': [1029, 1029]},
 3077: {'cost': 1200, 'boots': False, 'attributes': '25 de Dano de Ataque', 'from': [1036, 1036]},
 3078: {'cost': 3333,
        'boots': False,
        'attributes': '36 de Dano de Ataque 30% de Velocidade de Ataque 333 de Vida 15 de Aceleração de '
                      'Habilidade',
        'from': [3057, 3044, 3051]},
 3082: {'cost': 1000, 'boots': False, 'attributes': '40 de Armadura', 'from': [1029, 1029]},
 3083: {'cost': 3100,
        'boots': False,
        'attributes': '1000 de Vida 100% de Regeneração de Vida base',
        'from': [1011, 1011, 3801]},
 3084: {'cost': 3000,
        'boots': False,
        'attributes': '900 de Vida 100% de Regeneração de Vida base',
        'from': [1011, 3801, 1011]},
 3085: {'cost': 2650,
        'boots': False,
        'attributes': '40% de Velocidade de Ataque 25% de Chance de Acerto Crítico 5% de Velocidade de '
                      'Movimento',
        'from': [3086, 3144]},
 3086: {'cost': 1200,
        'boots': False,
        'attributes': '15% de Velocidade de Ataque 15% de Chance de Acerto Crítico 4% de Velocidade de '
                      'Movimento',
        'from': [1018, 1042]},
 3087: {'cost': 3000,
        'boots': False,
        'attributes': '45 de Dano de Ataque 45 de Poder de Habilidade 30% de Velocidade de Ataque 4% de '
                      'Velocidade de Movimento',
        'from': [3144, 3113, 1037]},
 3089: {'cost': 3500, 'boots': False, 'attributes': '130 de Poder de Habilidade', 'from': [1058, 1058]},
 3091: {'cost': 2800,
        'boots': False,
        'attributes': '50% de Velocidade de Ataque 45 de Resistência Mágica 20% de Tenacidade',
        'from': [1043, 1057, 1043]},
 3094: {'cost': 2650,
        'boots': False,
        'attributes': '35% de Velocidade de Ataque 25% de Chance de Acerto Crítico 4% de Velocidade de '
                      'Movimento',
        'from': [3086, 3144]},
 3100: {'cost': 2900,
        'boots': False,
        'attributes': '100 de Poder de Habilidade 6% de Velocidade de Movimento 10 de Aceleração de '
                      'Habilidade',
        'from': [3057, 3113, 1026]},
 3102: {'cost': 3000,
        'boots': False,
        'attributes': '105 de Poder de Habilidade 40 de Resistência Mágica',
        'from': [1058, 4632]},
 3107: {'cost': 2300,
        'boots': False,
        'attributes': '30 de Poder de Habilidade 15 de Aceleração de Habilidade 100% de Regeneração de Mana '
                      'base 10% de Cura e Resistência do Escudo',
        'from': [3108, 3114]},
 3108: {'cost': 850,
        'boots': False,
        'attributes': '25 de Poder de Habilidade 10 de Aceleração de Habilidade',
        'from': [1052, 2022]},
 3109: {'cost': 2300,
        'boots': False,
        'attributes': '200 de Vida 40 de Armadura 10 de Aceleração de Habilidade 100% de Regeneração de Vida '
                      'base',
        'from': [3067, 1031, 1006]},
 3110: {'cost': 2500,
        'boots': False,
        'attributes': '75 de Armadura 400 de Mana 20 de Aceleração de Habilidade',
        'from': [3082, 3024]},
 3111: {'cost': 1250,
        'boots': True,
        'attributes': '20 de Resistência Mágica 45 de Velocidade de Movimento 30% de Tenacidade',
        'from': [1001, 1033]},
 3112: {'cost': 950, 'boots': False, 'attributes': '50 de Poder de Habilidade 150 de Vida', 'from': []},
 3113: {'cost': 900,
        'boots': False,
        'attributes': '30 de Poder de Habilidade 4% de Velocidade de Movimento',
        'from': [1052]},
 3114: {'cost': 600,
        'boots': False,
        'attributes': '50% de Regeneração de Mana base 8% de Cura e Resistência do Escudo',
        'from': [1004]},
 3115: {'cost': 2900,
        'boots': False,
        'attributes': '80 de Poder de Habilidade 50% de Velocidade de Ataque 15 de Aceleração de Habilidade',
        'from': [1043, 1026, 3108]},
 3116: {'cost': 2600,
        'boots': False,
        'attributes': '65 de Poder de Habilidade 400 de Vida',
        'from': [1026, 1011, 1052]},
 3118: {'cost': 2700,
        'boots': False,
        'attributes': '90 de Poder de Habilidade 600 de Mana 15 de Aceleração de Habilidade',
        'from': [3802, 1026]},
 3119: {'cost': 2400,
        'boots': False,
        'attributes': '550 de Vida 500 de Mana 15 de Aceleração de Habilidade',
        'from': [3070, 1011, 3067]},
 3123: {'cost': 800, 'boots': False, 'attributes': '15 de Dano de Ataque', 'from': [1036]},
 3124: {'cost': 3000,
        'boots': False,
        'attributes': '30 de Dano de Ataque 30 de Poder de Habilidade 25% de Velocidade de Ataque',
        'from': [1052, 1043, 1037]},
 3133: {'cost': 1050,
        'boots': False,
        'attributes': '20 de Dano de Ataque 10 de Aceleração de Habilidade',
        'from': [1036, 2022, 1036]},
 3134: {'cost': 1000,
        'boots': False,
        'attributes': '20 de Dano de Ataque 10 de Letalidade',
        'from': [1036, 1036]},
 3135: {'cost': 3000,
        'boots': False,
        'attributes': '95 de Poder de Habilidade 40% de Penetração Mágica',
        'from': [4630, 1026]},
 3142: {'cost': 2800,
        'boots': False,
        'attributes': '55 de Dano de Ataque 18 de Letalidade 4% de Velocidade de Movimento',
        'from': [3134, 6690, 1036]},
 3143: {'cost': 2700, 'boots': False, 'attributes': '350 de Vida 75 de Armadura', 'from': [3082, 1011]},
 3144: {'cost': 600, 'boots': False, 'attributes': '20% de Velocidade de Ataque', 'from': [1042, 1042]},
 3145: {'cost': 1100, 'boots': False, 'attributes': '45 de Poder de Habilidade', 'from': [1052, 1052]},
 3147: {'cost': 1300,
        'boots': False,
        'attributes': '30 de Poder de Habilidade 200 de Vida',
        'from': [1052, 1028]},
 3152: {'cost': 2650,
        'boots': False,
        'attributes': '60 de Poder de Habilidade 350 de Vida 10 de Aceleração de Habilidade',
        'from': [3145, 3067, 1028]},
 3153: {'cost': 3200,
        'boots': False,
        'attributes': '40 de Dano de Ataque 25% de Velocidade de Ataque 10% de Roubo de Vida',
        'from': [1053, 1043, 1037]},
 3155: {'cost': 1300,
        'boots': False,
        'attributes': '25 de Dano de Ataque 25 de Resistência Mágica',
        'from': [1036, 1033, 1036]},
 3156: {'cost': 3100,
        'boots': False,
        'attributes': '60 de Dano de Ataque 15 de Aceleração de Habilidade 40 de Resistência Mágica',
        'from': [3155, 3133]},
 3157: {'cost': 3250,
        'boots': False,
        'attributes': '105 de Poder de Habilidade 50 de Armadura',
        'from': [1058, 2420]},
 3158: {'cost': 900,
        'boots': True,
        'attributes': '10 de Aceleração de Habilidade 45 de Velocidade de Movimento',
        'from': [1001, 2022]},
 3161: {'cost': 3100,
        'boots': False,
        'attributes': '45 de Dano de Ataque 450 de Vida',
        'from': [1037, 2021, 1028]},
 3165: {'cost': 2850,
        'boots': False,
        'attributes': '75 de Poder de Habilidade 350 de Vida 15 de Aceleração de Habilidade',
        'from': [3916, 1026, 3067]},
 3177: {'cost': 950,
        'boots': False,
        'attributes': '30 de Dano de Ataque 150 de Vida 15 de Aceleração de Habilidade',
        'from': []},
 3184: {'cost': 950,
        'boots': False,
        'attributes': '25 de Dano de Ataque 150 de Vida 5% de Roubo de Vida',
        'from': []},
 3190: {'cost': 2200,
        'boots': False,
        'attributes': '200 de Vida 30 de Armadura 30 de Resistência Mágica 10 de Aceleração de Habilidade',
        'from': [3067, 1029, 1033]},
 3211: {'cost': 1250,
        'boots': False,
        'attributes': '200 de Vida 35 de Resistência Mágica 100% de Regeneração de Vida base',
        'from': [1028, 1033, 1006]},
 3222: {'cost': 2300,
        'boots': False,
        'attributes': '250 de Vida 100% de Regeneração de Mana base 12% de Cura e Resistência do Escudo 15 '
                      'de Aceleração de Habilidade',
        'from': [3067, 3114]},
 3504: {'cost': 2200,
        'boots': False,
        'attributes': '45 de Poder de Habilidade 10% de Cura e Resistência do Escudo 125% de Regeneração de '
                      'Mana base 4% de Velocidade de Movimento',
        'from': [3113, 3114]},
 3508: {'cost': 3050,
        'boots': False,
        'attributes': '50 de Dano de Ataque 20 de Aceleração de Habilidade 25% de Chance de Acerto Crítico',
        'from': [3057, 3133, 1018]},
 3748: {'cost': 3300,
        'boots': False,
        'attributes': '40 de Dano de Ataque 600 de Vida',
        'from': [3077, 2021, 1011]},
 3801: {'cost': 800,
        'boots': False,
        'attributes': '200 de Vida 100% de Regeneração de Vida base',
        'from': [1028, 1006]},
 3802: {'cost': 1200,
        'boots': False,
        'attributes': '40 de Poder de Habilidade 300 de Mana 10 de Aceleração de Habilidade',
        'from': [1052, 1027, 2022]},
 3803: {'cost': 1300, 'boots': False, 'attributes': '300 de Vida 375 de Mana', 'from': [1028, 1028, 1027]},
 3814: {'cost': 3000,
        'boots': False,
        'attributes': '50 de Dano de Ataque 15 de Letalidade 250 de Vida',
        'from': [3134, 2021]},
 3916: {'cost': 800, 'boots': False, 'attributes': '25 de Poder de Habilidade', 'from': [1052]},
 4005: {'cost': 2400,
        'boots': False,
        'attributes': '60 de Poder de Habilidade 15 de Aceleração de Habilidade 150% de Regeneração de Mana '
                      'base',
        'from': [1052, 4642, 1052]},
 4401: {'cost': 2800,
        'boots': False,
        'attributes': '400 de Vida 55 de Resistência Mágica 4% de Velocidade de Movimento',
        'from': [1057, 1028, 3066]},
 4628: {'cost': 2700,
        'boots': False,
        'attributes': '75 de Poder de Habilidade 25 de Aceleração de Habilidade',
        'from': [3108, 3108, 1052]},
 4629: {'cost': 3000,
        'boots': False,
        'attributes': '70 de Poder de Habilidade 350 de Vida 25 de Aceleração de Habilidade 4% de Velocidade '
                      'de Movimento',
        'from': [3067, 3113, 3108]},
 4630: {'cost': 1100,
        'boots': False,
        'attributes': '25 de Poder de Habilidade 13% de Penetração Mágica',
        'from': [1052]},
 4632: {'cost': 1600,
        'boots': False,
        'attributes': '40 de Poder de Habilidade 25 de Resistência Mágica',
        'from': [1052, 1033, 1052]},
 4633: {'cost': 3100,
        'boots': False,
        'attributes': '70 de Poder de Habilidade 350 de Vida 15 de Aceleração de Habilidade',
        'from': [3147, 3108]},
 4642: {'cost': 900,
        'boots': False,
        'attributes': '20 de Poder de Habilidade 100% de Regeneração de Mana base 10 de Aceleração de '
                      'Habilidade',
        'from': [1004, 1052, 2022]},
 4645: {'cost': 3200,
        'boots': False,
        'attributes': '110 de Poder de Habilidade 15 de Penetração Mágica',
        'from': [3145, 1058]},
 6333: {'cost': 3300,
        'boots': False,
        'attributes': '60 de Dano de Ataque 50 de Armadura 15 de Aceleração de Habilidade',
        'from': [2019, 1037, 3133]},
 6610: {'cost': 3100,
        'boots': False,
        'attributes': '40 de Dano de Ataque 400 de Vida 10 de Aceleração de Habilidade',
        'from': [2021, 3133]},
 6616: {'cost': 2250,
        'boots': False,
        'attributes': '35 de Poder de Habilidade 10% de Cura e Resistência do Escudo 125% de Regeneração de '
                      'Mana base 10 de Aceleração de Habilidade',
        'from': [3108, 3114]},
 6617: {'cost': 2200,
        'boots': False,
        'attributes': '25 de Poder de Habilidade 200 de Vida 20 de Aceleração de Habilidade 125% de '
                      'Regeneração de Mana base',
        'from': [3067, 4642]},
 6620: {'cost': 2200,
        'boots': False,
        'attributes': '35 de Poder de Habilidade 200 de Vida 20 de Aceleração de Habilidade 125% de '
                      'Regeneração de Mana base',
        'from': [3067, 4642]},
 6621: {'cost': 2500,
        'boots': False,
        'attributes': '45 de Poder de Habilidade 16% de Cura e Resistência do Escudo 100% de Regeneração de '
                      'Mana base',
        'from': [1026, 3114, 3114]},
 6631: {'cost': 3300,
        'boots': False,
        'attributes': '40 de Dano de Ataque 25% de Velocidade de Ataque 450 de Vida',
        'from': [3077, 3044, 1042]},
 6653: {'cost': 3000,
        'boots': False,
        'attributes': '60 de Poder de Habilidade 300 de Vida',
        'from': [3147, 2508]},
 6655: {'cost': 2750,
        'boots': False,
        'attributes': '100 de Poder de Habilidade 600 de Mana 10 de Aceleração de Habilidade',
        'from': [3802, 3145]},
 6657: {'cost': 2600,
        'boots': False,
        'attributes': '45 de Poder de Habilidade 350 de Vida 500 de Mana',
        'from': [1026, 3803]},
 6660: {'cost': 900,
        'boots': False,
        'attributes': '150 de Vida 5 de Aceleração de Habilidade',
        'from': [1028, 2022]},
 6662: {'cost': 2900,
        'boots': False,
        'attributes': '300 de Vida 50 de Armadura 15 de Aceleração de Habilidade',
        'from': [3057, 1028, 1031]},
 6665: {'cost': 3200,
        'boots': False,
        'attributes': '350 de Vida 45 de Armadura 45 de Resistência Mágica',
        'from': [1011, 1031, 1057]},
 6670: {'cost': 1300,
        'boots': False,
        'attributes': '15 de Dano de Ataque 20% de Chance de Acerto Crítico',
        'from': [1036, 1018]},
 6672: {'cost': 3000,
        'boots': False,
        'attributes': '45 de Dano de Ataque 40% de Velocidade de Ataque 4% de Velocidade de Movimento',
        'from': [6690, 3051, 1043]},
 6673: {'cost': 3000,
        'boots': False,
        'attributes': '55 de Dano de Ataque 25% de Chance de Acerto Crítico',
        'from': [1037, 6670]},
 6675: {'cost': 2650,
        'boots': False,
        'attributes': '40% de Velocidade de Ataque 25% de Chance de Acerto Crítico 4% de Velocidade de '
                      'Movimento',
        'from': [1042, 3086, 1042]},
 6676: {'cost': 3000,
        'boots': False,
        'attributes': '50 de Dano de Ataque 10 de Letalidade 25% de Chance de Acerto Crítico',
        'from': [1037, 3134, 1018]},
 6690: {'cost': 775,
        'boots': False,
        'attributes': '15 de Dano de Ataque 4% de Velocidade de Movimento',
        'from': [1036]},
 6692: {'cost': 2900,
        'boots': False,
        'attributes': '60 de Dano de Ataque 15 de Aceleração de Habilidade',
        'from': [3133, 1037, 1036]},
 6694: {'cost': 3000,
        'boots': False,
        'attributes': '45 de Dano de Ataque 35% de Penetração de Armadura 15 de Aceleração de Habilidade',
        'from': [3133, 3035]},
 6695: {'cost': 2500,
        'boots': False,
        'attributes': '55 de Dano de Ataque 15 de Letalidade',
        'from': [3134, 1037]},
 6696: {'cost': 2750,
        'boots': False,
        'attributes': '55 de Dano de Ataque 18 de Letalidade 20 de Aceleração de Habilidade',
        'from': [2020, 3133]},
 6698: {'cost': 2850,
        'boots': False,
        'attributes': '55 de Dano de Ataque 18 de Letalidade 10 de Aceleração de Habilidade',
        'from': [3077, 2020]},
 6699: {'cost': 3000,
        'boots': False,
        'attributes': '55 de Dano de Ataque 10 de Letalidade 10 de Aceleração de Habilidade',
        'from': [2020, 1036, 1036]},
 124011: {'cost': 2350,
          'boots': False,
          'attributes': '45 de Poder de Habilidade 200 de Vida 12% de Cura e Resistência do Escudo 15 de '
                        'Aceleração de Habilidade',
          'from': [3114, 1052, 3067]},
 126697: {'cost': 2950,
          'boots': False,
          'attributes': '55 de Dano de Ataque 18 de Letalidade 10 de Aceleração de Habilidade',
          'from': [3134, 3133]}}
