import copy
import json
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from dashboard_history import _aggregate, _category, _evolution, _explore
from history_store import HistoryStore
from league_client import LeagueClient, LeagueClientError
from local_history import parse_page, filter_history
from local_scoreboard import lcu_game_details
from match_details import MatchDetails, identity_key, DetailsExtractionError
from riot_api import RiotAPI, RiotAPIError
from server import CoachApp
from lcu_history_sync import LcuHistorySync

PROFILE = {'id': 'proof', 'puuid': 'g' * 40, 'region': 'BR1', 'riot_id': 'Conta de prova#TEST'}
LOCAL = 'l' * 40
CATALOG = [{'id': 103, 'key': 'Ahri', 'name': 'Ahri'}]


def game(gid=1, queue=2400):
    return {'gameId': gid, 'platformId': 'BR1', 'queueId': queue, 'gameMode': 'KIWI',
        'gameCreation': 1795000000000, 'gameDuration': 1500,
        'participantIdentities': [{'participantId': i+1, 'player': {'puuid': LOCAL if i==0 else str(i)*40,
            'gameName': 'Conta de prova' if i==0 else 'Prova '+str(i), 'tagLine': 'TEST'}} for i in range(10)],
        'participants': [{'participantId': i+1, 'teamId': 100 if i<5 else 200, 'championId': 103,
            'spell1Id': 4, 'spell2Id': 32, 'stats': {'win': i<5, 'kills': i, 'deaths': 2, 'assists': 3,
                'item0': 3111, 'item6': 2052, 'perk0': 8010, 'minionsKilled': 90,
                'totalDamageDealtToChampions': 1000*(i+1)}} for i in range(10)]}


class AramDetailsTests(unittest.TestCase):
    def test_aram_union_backend_and_old_rows_without_mutation(self):
        rows = [{'profile_id':'proof','match_id':'BR1_'+str(i), 'queue_id':q, 'game_mode':'OTHER',
                 'completed':True,'result':'win' if i%2 else 'loss','champion':'Ahri',
                 'kills':3,'deaths':2,'assists':4,'created_at':'2026-11-'+str(10+i)+'T12:00:00Z'}
                for i,q in enumerate([450,2400,420],1)]
        saved=copy.deepcopy(rows)
        result=_aggregate(rows,'proof')
        self.assertEqual(result['groups']['aram']['count'],2)
        self.assertEqual(result['groups']['aram']['favorites'][0]['count'],2)
        self.assertIn('ARAM: Caos',result['groups']['all']['queueCounts'])
        self.assertEqual(_evolution(rows,'proof','aram',20)['current']['count'],2)
        self.assertEqual(_explore(rows,'proof','aram','all')['current']['count'],2)
        self.assertEqual(len(filter_history(rows,'BR1',limit='all',mode='ARAM')['matches']),2)
        self.assertEqual(rows,saved)
        self.assertEqual(_category(9999,'ARAM'),'aram')
        self.assertEqual(_category(9999,'KIWI'),'aram')
        self.assertEqual(_category(420,'ARAM'),'solo')
        self.assertEqual(parse_page({'games':{'games':[game()]}},LOCAL,'proof','BR1',CATALOG)[0]['game_mode'],'ARAM')

    def test_local_adapter_ids_identity_and_optional_fields(self):
        data=game();details=lcu_game_details(data,LOCAL,'BR1_1','BR1',CATALOG)
        self.assertEqual(len(details['scoreboard']['participants']),10)
        own=details['scoreboard']['participants'][0]
        self.assertEqual(own['name'],'Conta de prova#TEST')
        self.assertEqual(own['spells'],[4,32]);self.assertEqual(own['rune'],8010)
        self.assertEqual(own['lane_cs'],90);self.assertEqual(own['item_slots'][0],3111)
        self.assertNotIn('puuid',json.dumps(details));self.assertNotIn(LOCAL,json.dumps(details))
        self.assertEqual(details['scoreboard']['source'],'lcu')
        for mutate in [lambda d:d.update(gameId=2), lambda d:d.update(platformId='NA1'),
                       lambda d:d['participants'].pop(),lambda d:d['participantIdentities'][0]['player'].update(puuid='x'*40),
                       lambda d:d['participantIdentities'][1].update(participantId=1)]:
            broken=copy.deepcopy(data);mutate(broken)
            with self.assertRaises(DetailsExtractionError):lcu_game_details(broken,LOCAL,'BR1_1','BR1',CATALOG)

    def make_service(self, queue=2400, local=None):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        store=HistoryStore(tmp.name,MagicMock())
        row={'profile_id':'proof','match_id':'BR1_1','created_at':'2026-11-20T12:00:00Z','source':'lcu','queue_id':queue}
        store.add_official('proof','BR1_1',row)
        api=MagicMock();api.status.return_value={'configured':True}
        api.match.side_effect=RiotAPIError('forbidden','Refused',http_status=403)
        service=MatchDetails(store,api,lambda p:True,
            lambda p,m,k,d:store.add_official_details(p['id'],m,k,d),threading.Event(),local_details=local)
        return service,store,api

    def wait(self, service):
        for _ in range(300):
            if service.running is None:return
            time.sleep(.005)
        self.fail('worker did not finish')

    def test_private_mode_local_first_cache_survives_closed_client(self):
        local=MagicMock(return_value=lcu_game_details(game(),LOCAL,'BR1_1','BR1',CATALOG))
        service,store,api=self.make_service(local=local)
        original=store.official_matches('proof',all_rows=True)
        service.start(PROFILE,['BR1_1'],True);self.wait(service)
        result=service.status(PROFILE,['BR1_1'])
        self.assertEqual(result['state'],'ready');self.assertEqual(result['details']['BR1_1']['scoreboard']['source'],'lcu')
        api.match.assert_not_called()
        local.side_effect=DetailsExtractionError('local_unavailable','closed')
        service.start(PROFILE,['BR1_1'],True);self.assertEqual(local.call_count,1)
        self.assertEqual(store.official_matches('proof',all_rows=True),original)
        self.assertEqual(store.official_details('other',identity_key(PROFILE),['BR1_1']),{})

    def test_real_403_fallback_or_honest_error_and_scoped_stale_cache(self):
        details=lcu_game_details(game(queue=450),LOCAL,'BR1_1','BR1',CATALOG)
        service,store,api=self.make_service(queue=450,local=lambda *a:details)
        service.start(PROFILE,['BR1_1'],True);self.wait(service)
        self.assertTrue(service.status(PROFILE,['BR1_1'])['details']['BR1_1']['scoreboard'])
        api.match.assert_called_once()
        service,store,api=self.make_service(queue=450,local=lambda *a:None)
        service.start(PROFILE,['BR1_1'],True);self.wait(service)
        result=service.status(PROFILE,['BR1_1'])
        self.assertEqual(result['match_errors']['BR1_1']['http_status'],403)
        self.assertEqual(result['match_errors']['BR1_1']['fallback_error'],'local_unavailable')
        self.assertEqual(service.status(PROFILE,['BR1_2'])['error'],'')
        service,store,api=self.make_service(local=lambda *a:None)
        service.start(PROFILE,['BR1_1'],True);self.wait(service)
        self.assertEqual(service.status(PROFILE,['BR1_1'])['error'],'local_unavailable')
        api.match.assert_not_called()

    def test_server_fallback_checks_live_account_phase_region_and_changes(self):
        client=SimpleNamespace(player_phase=lambda:'Lobby',current_account=lambda:{'puuid':LOCAL,'gameName':'Conta de prova ','tagLine':'TEST'},
            current_region=lambda:'BR1',match_history_game=lambda gid:game(gid))
        app=CoachApp.__new__(CoachApp);app.settings={'mode':'live','paused':False};app.preparation=SimpleNamespace(client=client)
        app._details_current=lambda p:True;app.champion_assets=SimpleNamespace(status=lambda:{'champions':CATALOG})
        self.assertEqual(len(app._details_local(PROFILE,'BR1_1')['scoreboard']['participants']),10)
        client.current_account=lambda:{'puuid':LOCAL,'gameName':'Outra conta','tagLine':'TEST'}
        with self.assertRaises(DetailsExtractionError):app._details_local(PROFILE,'BR1_1')
        client.current_account=lambda:{'puuid':LOCAL,'gameName':'Conta de prova','tagLine':'TEST'}
        client.player_phase=lambda:'InProgress'
        with self.assertRaises(DetailsExtractionError):app._details_local(PROFILE,'BR1_1')
        client.player_phase=lambda:'Lobby';client.current_region=lambda:'NA1'
        with self.assertRaises(DetailsExtractionError):app._details_local(PROFILE,'BR1_1')
        client.current_region=lambda:'BR1';client.current_account=MagicMock(side_effect=[{'puuid':LOCAL,'gameName':'Conta de prova','tagLine':'TEST'}, {'puuid':'x'*40}])
        with self.assertRaises(DetailsExtractionError):app._details_local(PROFILE,'BR1_1')

    def test_capture_complete_lcu_page_without_extra_reads_or_schema_change(self):
        with tempfile.TemporaryDirectory() as folder:
            store=HistoryStore(folder,MagicMock())
            client=SimpleNamespace(player_phase=lambda:'Lobby',current_account=lambda:{'puuid':LOCAL},
                current_region=lambda:'BR1',match_history_page=lambda *a:{'games':{'games':[game()]}})
            app=CoachApp.__new__(CoachApp);app.lock=threading.RLock();app._details_current=lambda p:True
            app.history_store=store;app.champion_assets=SimpleNamespace(status=lambda:{'champions':CATALOG})
            def commit(profile,rows):
                return sum(store.add_official(profile['id'],row['match_id'],row) for row in rows)
            worker=LcuHistorySync(client,lambda *a:PROFILE,commit,lambda:CATALOG,lambda:True,threading.Event(),capture_details=app._lcu_capture_details)
            self.assertTrue(worker.step())
            cached=store.official_details('proof',identity_key(PROFILE),['BR1_1'])
            self.assertEqual(len(cached['BR1_1']['scoreboard']['participants']),10)
            self.assertEqual(store.official_matches('proof')[0]['game_mode'],'ARAM')
            self.assertNotIn(LOCAL,json.dumps(cached))
            full=copy.deepcopy(cached['BR1_1']);full['scoreboard']['source']='riot_api'
            store.add_official_details('proof','BR1_1',identity_key(PROFILE),full)
            self.assertTrue(worker.step())
            self.assertEqual(store.official_details('proof',identity_key(PROFILE),['BR1_1'])['BR1_1']['scoreboard']['source'],'riot_api')


    def test_client_fixed_read_and_api_route_from_match_platform(self):
        client=LeagueClient.__new__(LeagueClient);client._request=MagicMock(return_value=game())
        client.match_history_game(1);client._request.assert_called_once_with('GET','/lol-match-history/v1/games/1')
        connection=MagicMock();connection.getresponse.return_value.status=200
        connection.getresponse.return_value.read.return_value=json.dumps(game()).encode()
        transport=LeagueClient.__new__(LeagueClient);transport._tls=object();transport._credentials=lambda:(45678,'credential-proof')
        with patch('league_client.http.client.HTTPSConnection',return_value=connection) as factory:
            transport.match_history_game(1)
            self.assertEqual(factory.call_args.args,('127.0.0.1',45678))
            self.assertIs(factory.call_args.kwargs['context'],transport._tls)
        for path in ['/lol-match-history/v1/games/-1','/lol-match-history/v1/games/1?x=1','/lol-match-history/v1/games/1/../2']:
            with self.assertRaises(LeagueClientError):transport._request('GET',path)
        for value in [True,0,-1,'1',2**63]:
            with self.assertRaises(LeagueClientError):client.match_history_game(value)
        api=RiotAPI(key='synthetic-key');api._get=MagicMock(return_value={'metadata':{'matchId':'EUW1_1'},'info':{}})
        api.match('EUW1_1','BR1');self.assertEqual(api._get.call_args.args[0],'europe')
        with self.assertRaises(RiotAPIError):api.match('INVALID_1','BR1')


if __name__=='__main__':unittest.main()
