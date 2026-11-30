"""NV-04: checagem focada, sem rede, sem cliente real e sem arquivos do usuário."""
import json
import threading
import time
import unittest
from unittest.mock import Mock

from draft_advisor import DraftAdvisor
from league_client import LeagueClient, LeagueClientError
from offline_builds import load_current
from queue_status import _public
from scouting import public_stats


def envelope(phase, **fields):
    return {'available':True,'phase':phase,'queue_id':420,'queue_type':'ranked_solo_duo',
            'ranked_confirmed':True,'search_state':'found','party_size':None,**fields}


class DraftAdvisorNV04Tests(unittest.TestCase):
    def test_real_complete_history_isolated_by_profile_role_and_match_id(self):
        ids=[1,103,99,238,45,7,134,61,127,50,112,161]
        champions=[{'id':i,'name':str(i),'key':str(i)} for i in ids]
        meta={'patch':'16.23','rows':[{'champion_id':i,'role':'MID','source_tier':2,'rank':n,
              'win_rate':52.,'pick_rate':5.,'ban_rate':5.,'counters':[]} for n,i in enumerate(ids)]}
        meta['rows'][3]['counters']=[{'champion_id':1,'games':100,'wins':40}]
        engine=DraftAdvisor(champions,meta=meta,profiles={})
        def match(mid,cid=1,win=True,**extra):
            return {'match_id':mid,'profile_id':'mine','champion_id':cid,'source':'riot_api','role':'MIDDLE',
                    'queue_id':420,'completed':True,'completeness':'complete','duration':1500,
                    'result':'win' if win else 'loss','kills':8 if win else 1,'deaths':2 if win else 7,'assists':5,**extra}
        rows=[match('a'+str(i),win=i<3) for i in range(4)]+[match('b'+str(i),103,False) for i in range(3)]+[match('tiny',99)]
        rows += [dict(rows[0]),match('demo',source='demo'),match('fake',mode='demo'),match('partial',completed=False),
                 match('foreign',profile_id='other'),match('top',role='TOP'),match('aram',queue_id=450),
                 match('remake',duration=90),match('incomplete',completeness='partial'),match('no-role',role=None)]
        details={r['match_id']:{'scoreboard':{'participants':[
            {'champion_id':r['champion_id'],'selected':True,'team':100},
            {'champion_id':238,'selected':False,'team':200}]}} for r in rows[:8]}
        draft={'allies':[{'champion_id':112,'self':False}],
               'enemies':[{'champion_id':238,'role':'MID'}],'bans':[45]}
        data=engine.recommend(rows,details,'mine','MID',draft)
        self.assertEqual(data['games'],8)
        self.assertEqual(data['power_picks'][0]['champion_id'],1)
        self.assertEqual({p['champion_id'] for p in data['power_picks']},{1,103})
        self.assertEqual(data['power_picks'][0]['personal']['count'],4)
        self.assertEqual(len(data['picks']),6)
        self.assertEqual(len(data['bans']),5)
        self.assertFalse({r['champion_id'] for r in data['picks']} & {112,238,45})
        chosen=next(r for r in data['picks'] if r['champion_id']==1)
        self.assertGreater(chosen['pillars']['counter'],50)
        self.assertEqual(chosen['counter_evidence']['games'],100)
        self.assertFalse(data['opponent_estimated'])
        self.assertTrue(all(set(r['pillars'])=={'personal','meta','synergy','counter'} for r in data['picks']))
        self.assertEqual(engine.recommend(rows,details,'other','MID',draft)['games'],1)

    def test_snapshot_covers_all_routes_without_personal_fabrication(self):
        engine=DraftAdvisor(load_current()['champions'])
        for lane in ('TOP','JUNGLE','MID','ADC','SUPPORT'):
            data=engine.recommend([],{},None,lane,{'allies':[],'enemies':[],'bans':[]})
            self.assertEqual((len(data['picks']),len(data['bans'])),(6,5))
            self.assertTrue(data['tier_list'])
            self.assertEqual(data['power_picks'],[])
            self.assertTrue(all(r['personal'] is None for r in data['picks']))
            self.assertEqual(data['meta']['patch'],'16.23')
            self.assertTrue(all(r['tier'] in ('S+','S','A') for r in data['tier_list']))

    def test_background_cache_reused_for_another_champion_and_endpoint_failure(self):
        client=LeagueClient(discovery=lambda:[])
        puuid='scout_player_123456789012345'
        rank={'queueMap':{'RANKED_SOLO_5x5':{'tier':'GOLD','division':'II','wins':60,'losses':40}}}
        games=[]
        for gid,cid,win in ((1,64,True),(2,24,False)):
            games.append({'gameId':gid,'gameDuration':1500,'participantIdentities':[{'participantId':1,'player':{'puuid':puuid}}],
                          'participants':[{'participantId':1,'championId':cid,'stats':{'win':win,'kills':6,'deaths':2,'assists':4}}]})
        client.ranked_stats=Mock(return_value=rank)
        client.recent_matches=Mock(return_value={'games':{'games':games}})
        client.summoner_profile=Mock(return_value={'puuid':puuid,'summonerLevel':321})
        self.assertIsNone(client._draft_ally_stats(puuid,64))
        deadline=time.monotonic()+2
        while client._draft_stats_cache[puuid]['loading'] and time.monotonic()<deadline:
            threading.Event().wait(.005)
        stats=client._draft_ally_stats(puuid,64)
        self.assertEqual(stats['rank']['label'],'Ouro II')
        self.assertEqual((stats['overall']['rate'],stats['champion']['rate'],stats['level']),(60,100,321))
        self.assertEqual(stats['kda']['rate'],5)
        self.assertEqual(client._draft_ally_stats(puuid,24)['champion']['rate'],0)
        self.assertEqual(client.ranked_stats.call_count,1)
        self.assertEqual(client.recent_matches.call_count,1)
        self.assertEqual(client.summoner_profile.call_count,1)
        client._draft_stats_cache[puuid]['time']=time.monotonic()-601
        for name in ('ranked_stats','recent_matches','summoner_profile'):
            setattr(client,name,Mock(side_effect=LeagueClientError('offline')))
        client._draft_ally_stats(puuid,64)
        deadline=time.monotonic()+2
        while client._draft_stats_cache[puuid]['loading'] and time.monotonic()<deadline:
            threading.Event().wait(.005)
        self.assertIsNone(client._draft_ally_stats(puuid,64))
        self.assertEqual(client.ranked_stats.call_count,1)

    def test_hidden_selection_and_public_stats_survive_queue_whitelist(self):
        client=LeagueClient(discovery=lambda:[])
        puuid='visible_1234567890123456789'
        secret='hidden_1234567890123456789'
        stats={'overall':{'wins':8,'losses':2,'source':'solo'},'champion':{'wins':2,'losses':1},
               'rank':{'tier':'GOLD','division':'II','queue':'solo'},
               'kda':{'rate':3.,'count':3,'kills':5.,'deaths':3.,'assists':4.},'level':99,'puuid':puuid}
        client._draft_ally_stats=Mock(return_value=stats)
        raw={'localPlayerCellId':0,'myTeam':[{'cellId':0,'championId':64,'assignedPosition':'JUNGLE','puuid':puuid},
            {'cellId':1,'championId':1,'puuid':secret,'nameVisibilityType':'HIDDEN'}],
            'theirTeam':[{'cellId':5,'championId':238,'assignedPosition':'MIDDLE','puuid':secret}],
            'actions':[[{'type':'pick','completed':True,'actorCellId':5,'championId':238},
                        {'type':'ban','completed':True,'championId':45}]]}
        draft=client.draft_state(raw)
        client._draft_ally_stats.assert_called_once_with(puuid,64)
        public=_public(envelope('ChampSelect',draft=draft))
        self.assertEqual(public['draft']['allies'][0]['role'],'JUNGLE')
        self.assertEqual(public['draft']['allies'][0]['ally_stats']['rank']['label'],'Ouro II')
        self.assertEqual(public['draft']['enemies'][0]['role'],'MID')
        self.assertNotIn('ally_stats',public['draft']['allies'][1])
        self.assertNotIn('ally_stats',public['draft']['enemies'][0])
        self.assertEqual(public['draft']['bans'],[45])
        self.assertNotIn(puuid,json.dumps(public))
        self.assertNotIn(secret,json.dumps(public))
        self.assertIsNone(public_stats({'rank':{'tier':{}}}))

    def test_loading_roster_uses_local_puuid_to_choose_red_allies(self):
        client=LeagueClient(discovery=lambda:[])
        ids=['player_'+str(i)+'_12345678901234567890' for i in range(10)]
        client._local_scout_puuid=ids[7]
        client._draft_ally_stats=Mock(return_value={'rank':{'tier':'SILVER','division':'III','queue':'flex'},'level':88})
        players=[{'puuid':p,'championId':i+1,'gameName':'Player'+str(i),'tagLine':'BR1'} for i,p in enumerate(ids)]
        players[0]['nameVisibilityType']='HIDDEN'
        flow={'gameData':{'gameId':123,'teamOne':players[:5],'teamTwo':players[5:]}}
        scouting=client._gameflow_scouting(flow)
        self.assertTrue(scouting['perspective_confirmed'])
        self.assertEqual([p['champion_id'] for p in scouting['allies']],[6,7,8,9,10])
        self.assertTrue(scouting['allies'][2]['self'])
        self.assertEqual(client._draft_ally_stats.call_count,9)
        public=_public(envelope('GameStart',scouting=scouting))['scouting']
        self.assertEqual(len(public['allies'])+len(public['enemies']),10)
        self.assertEqual(public['allies'][2]['stats']['rank']['label'],'Prata III')
        self.assertNotIn('stats',public['enemies'][0])
        self.assertTrue(all(p not in json.dumps(public) for p in ids))


if __name__ == '__main__':
    unittest.main()
