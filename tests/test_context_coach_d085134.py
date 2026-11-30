import copy
import json
import threading
import tempfile
import unittest
from unittest.mock import Mock

from coach import ContextCoach, champion_compositions, key
from engine import DEFAULT_SETTINGS, Engine
from server import CoachApp
from test_engine import raw


def preferences(**changes):
    result = copy.deepcopy(DEFAULT_SETTINGS)
    result.update(mode='live', opponent_comparison_enabled=True)
    result.update(changes)
    return result


def frame(at=0):
    own = dict(champion='Renekton', role='TOP', level=5, kills=0, deaths=0, assists=0,
               items=[], items_available=True, gold_exact=500)
    allies = [dict(own, self=True)] + [dict(own, champion=name, role=role) for name, role in
             [('Lee Sin','JUNGLE'), ('Ahri','MID'), ('Jhin','ADC'), ('Leona','SUPPORT')]]
    enemies = [dict(own, champion=name, role=role) for name, role in
               [('Jax','TOP'), ('Viego','JUNGLE'), ('Zed','MID'), ('Caitlyn','ADC'), ('Bardo','SUPPORT')]]
    return dict(game_time=at, map_number=11, game_mode='CLASSIC', player=own,
                allies=allies, enemies=enemies, objectives=[],
                lane_opponent=dict(status='available', own=own, opponent=enemies[0]))


def tick(coach, snapshot, context=None, baseline=False, settings=None, clock=None):
    return coach.observe(snapshot, context or {}, settings or preferences(), baseline,
                         snapshot['game_time'] if clock is None else clock)


def guide(cost=3000, identifier=3071, components=None):
    return {'guide': {'available': True, 'target': {'id': identifier, 'name': 'Cutelo Negro',
            'remaining_cost': cost}, 'affordable': components or [], 'upcoming': []}}


class ObjectiveTests(unittest.TestCase):
    def test_all_initial_births_once_and_no_aram(self):
        for at, name in [(300,'Dragão'), (360,'Vastilarvas'), (840,'Arauto'), (1200,'Barão')]:
            with self.subTest(name=name):
                coach=ContextCoach();tick(coach,frame(0),baseline=True)
                notices=[a for a in tick(coach,frame(at-45)) if a['kind']=='objectives']
                self.assertEqual(len(notices),1);self.assertIn(name,notices[0]['text'])
                self.assertIn('estimado',notices[0]['text'])
                self.assertFalse(tick(coach,frame(at-40)))
                self.assertFalse(tick(coach,frame(at+1)))
        snap=frame(255);snap.update(map_number=12,game_mode='KIWI')
        self.assertFalse([a for a in tick(ContextCoach(),snap) if a['kind']=='objectives'])

    def test_equipment_ahead_behind_balanced_and_unknown(self):
        for diff, text in [(1800,'seu time +1.800g'), (-1800,'inimigos +1.800g'), (500,'prepare visão')]:
            coach=ContextCoach();tick(coach,frame(),baseline=True);snap=frame(255)
            side='allies' if diff>0 else 'enemies'
            snap[side][0]['items']=[{'id':1,'count':1,'slot':0}]
            result=tick(coach,snap,{'items':{1:{'total':abs(diff)}}})
            self.assertIn(text,result[0]['text'])
        coach=ContextCoach();tick(coach,frame(),baseline=True);snap=frame(255)
        snap['enemies'][0]['items_available']=False
        self.assertIsNone(coach.equipment(snap,{}))
        self.assertIn('prepare visão',tick(coach,snap)[0]['text'])

    def test_observed_dragon_cycle_and_baseline_inside_window(self):
        coach=ContextCoach();snap=frame(400);snap['objectives']=[{'name':'Dragão abatido','time':350}]
        tick(coach,snap,baseline=True);snap['game_time']=605
        self.assertIn('Dragão',tick(coach,snap)[0]['text']);snap['game_time']=608
        self.assertFalse(tick(coach,snap))
        coach=ContextCoach();tick(coach,frame(255),baseline=True)
        self.assertFalse(tick(coach,frame(256)))

    def test_late_or_disabled_window_is_consumed(self):
        coach=ContextCoach();tick(coach,frame(0),baseline=True)
        self.assertFalse([a for a in tick(coach,frame(280)) if a['kind']=='objectives'])
        coach=ContextCoach();settings=preferences();settings['modules']['objectives']=False
        tick(coach,frame(0),baseline=True);self.assertFalse([a for a in tick(coach,frame(255),settings=settings) if a['kind']=='objectives'])
        self.assertFalse(tick(coach,frame(256)))

    def test_already_observed_first_spawn_never_gets_a_preparation_notice(self):
        coach=ContextCoach();tick(coach,frame(),baseline=True);snap=frame(315)
        snap['objectives']=[{'name':'Vastilarva abatida','time':300}]
        self.assertFalse([a for a in tick(coach,snap) if a['kind']=='objectives'])


class PurchaseTests(unittest.TestCase):
    def test_crossing_remaining_cost_and_dedup(self):
        coach=ContextCoach();snap=frame();tick(coach,snap,guide(1200),baseline=True)
        snap['game_time']=10;snap['player']['gold_exact']=1200
        alerts=tick(coach,snap,guide(1200));self.assertEqual(len(alerts),1)
        self.assertIn('Cutelo Negro (1.200g)',alerts[0]['text'])
        snap['game_time']=20;snap['player']['gold_exact']=800;tick(coach,snap,guide(1200))
        snap['game_time']=30;snap['player']['gold_exact']=1200;self.assertFalse(tick(coach,snap,guide(1200)))

    def test_components_minimum_and_new_target_seed(self):
        coach=ContextCoach();snap=frame();ctx=guide(3000)
        ctx['guide']['upcoming']=[{'id':100,'name':'Tiamat','cost':1200},{'id':101,'name':'Pequeno','cost':700}]
        tick(coach,snap,ctx,baseline=True);snap['game_time']=10;snap['player']['gold_exact']=1200
        self.assertIn('Tiamat',tick(coach,snap,ctx)[0]['text'])
        snap['game_time']=20;self.assertFalse(tick(coach,snap,guide(900,identifier=2)))
        snap['player']['gold_exact']=0;tick(coach,snap,guide(900,identifier=2))
        snap['player']['gold_exact']=900;self.assertTrue(tick(coach,snap,guide(900,identifier=2)))

    def test_already_affordable_baseline_pause_and_missing_gold(self):
        coach=ContextCoach();snap=frame();snap['player']['gold_exact']=4000
        tick(coach,snap,guide(),baseline=True);snap['game_time']=10;self.assertFalse(tick(coach,snap,guide()))
        coach=ContextCoach();snap=frame();tick(coach,snap,guide(),baseline=True)
        snap['player']['gold_exact']=4000;tick(coach,snap,guide(),settings=preferences(paused=True))
        self.assertFalse(tick(coach,snap,guide()))
        coach=ContextCoach();snap=frame();snap['player']['gold_exact']=None;tick(coach,snap,guide(),baseline=True)
        snap['player']['gold_exact']=4000;self.assertFalse(tick(coach,snap,guide()))

    def test_slot_block_and_component_first_seen_after_crossing(self):
        coach=ContextCoach();snap=frame();tick(coach,snap,guide(),baseline=True)
        ctx=guide(3000,components=[{'id':100,'name':'Tiamat','cost':1200}])
        snap['player']['gold_exact']=1200;self.assertIn('Tiamat',tick(coach,snap,ctx)[0]['text'])
        coach=ContextCoach();snap=frame();tick(coach,snap,guide(),baseline=True)
        snap['player']['gold_exact']=4000;ctx=guide();ctx['guide']['target']['needs_slot']=True
        self.assertFalse(tick(coach,snap,ctx))

    def test_missing_inventory_does_not_erase_dedup_but_acquisition_rearms(self):
        coach=ContextCoach();snap=frame();ctx=guide(1200);tick(coach,snap,ctx,baseline=True)
        snap['player']['gold_exact']=1200;self.assertTrue(tick(coach,snap,ctx))
        tick(coach,snap,{'guide':{'available':False}})
        snap['player']['gold_exact']=500;tick(coach,snap,ctx)
        snap['player']['gold_exact']=1200;self.assertFalse(tick(coach,snap,ctx))
        snap['player']['items']=[{'id':3071,'slot':0,'count':1}]
        snap['player']['gold_exact']=0;tick(coach,snap,ctx)
        snap['player']['gold_exact']=1200;self.assertTrue(tick(coach,snap,ctx))


class OpponentTests(unittest.TestCase):
    def test_level_six_gap_cooldown_and_new_item(self):
        coach=ContextCoach();snap=frame();tick(coach,snap,baseline=True)
        snap['game_time']=10;snap['enemies'][0]['level']=6
        alert=tick(coach,snap)[0];self.assertIn('Nv. 6 × 5',alert['text'])
        snap['game_time']=20;snap['enemies'][0]['level']=7;self.assertFalse(tick(coach,snap))
        snap['game_time']=110;snap['enemies'][0]['items']=[{'id':3078,'slot':0,'count':1}]
        ctx={'items':{3078:{'name':'Força da Trindade','total':3333,'complete':True}}}
        self.assertIn('Força da Trindade',tick(coach,snap,ctx)[0]['text'])
        snap['game_time']=210;self.assertFalse(tick(coach,snap,ctx))

    def test_ambiguous_incomplete_baseline_and_toggle(self):
        coach=ContextCoach();snap=frame();snap['enemies'][0]['level']=6
        tick(coach,snap,baseline=True);snap['game_time']=10;self.assertFalse(tick(coach,snap))
        snap['enemies'][0]['level']=7
        self.assertFalse(tick(coach,snap,settings=preferences(opponent_comparison_enabled=False)))
        snap['game_time']=110;self.assertFalse(tick(coach,snap))
        snap['lane_opponent']['status']='ambiguous';snap['enemies'][0]['level']=8
        self.assertFalse(tick(coach,snap))

    def test_large_component_does_not_become_a_complete_item(self):
        coach=ContextCoach();snap=frame();tick(coach,snap,baseline=True)
        snap['game_time']=10;snap['enemies'][0]['items']=[{'id':1,'slot':0,'count':1}]
        self.assertFalse(tick(coach,snap,{'items':{1:{'name':'Componente','total':2300,'complete':False}}}))

    def test_strong_enemy_milestones_unknown_stats_and_privacy(self):
        coach=ContextCoach();snap=frame();tick(coach,snap,baseline=True)
        rival=snap['enemies'][1];rival.update(kills=5,deaths=0);snap['game_time']=20
        result=tick(coach,snap);self.assertEqual(len(result),1);self.assertIn('Viego está 5/0',result[0]['text'])
        self.assertNotIn('bounty',json.dumps(result));self.assertNotIn('recompensa',result[0]['text'])
        snap['game_time']=30;self.assertFalse(tick(coach,snap))
        rival.update(kills=6,deaths=2,assists=3);self.assertTrue(tick(coach,snap))
        rival.update(kills=8,deaths=None);self.assertFalse(tick(coach,snap))
        coach=ContextCoach();rival.update(kills=8,deaths=0);tick(coach,snap,baseline=True)
        self.assertFalse(tick(coach,snap))


class CompositionTests(unittest.TestCase):
    def test_ap_ad_cc_item_and_one_per_match(self):
        for damage,cc,item_id,text in [('ap','low',3156,'resistência mágica'),('ad','low',3075,'armadura'),('mixed','high',3111,'tenacidade')]:
            coach=ContextCoach();snap=frame();profiles={key(p['champion']):{'damage':damage,'cc':cc} for p in snap['enemies']}
            ctx={'compositions':profiles,'situational':[{'id':item_id,'name':'Item da variante'}]}
            tick(coach,snap,ctx,baseline=True);snap['game_time']=240
            result=[a for a in tick(coach,snap,ctx) if a['title']=='Composição inimiga']
            self.assertEqual(len(result),1);self.assertIn(text,result[0]['text']);self.assertIn('Item da variante',result[0]['text'])
            snap['game_time']=241;self.assertFalse(tick(coach,snap,ctx))

    def test_aram_threshold_baseline_and_missing_profiles(self):
        snap=frame();snap.update(map_number=12,game_mode='KIWI');profiles={key(p['champion']):{'damage':'ap','cc':'high'} for p in snap['enemies']}
        ctx={'compositions':profiles};coach=ContextCoach();tick(coach,snap,ctx,baseline=True)
        snap['game_time']=119;self.assertFalse(tick(coach,snap,ctx));snap['game_time']=120;self.assertTrue(tick(coach,snap,ctx))
        coach=ContextCoach();tick(coach,snap,ctx,baseline=True);snap['game_time']=121;self.assertFalse(tick(coach,snap,ctx))
        coach=ContextCoach();snap=frame();tick(coach,snap,baseline=True);snap['game_time']=240
        self.assertFalse(tick(coach,snap,{'compositions':{}}))

    def test_catalog_all_champions_available_without_modification(self):
        self.assertEqual(len(champion_compositions()),173)
        self.assertIn(key("Kha'Zix"),champion_compositions())


class EngineIntegrationTests(unittest.TestCase):
    def engine(self, module='objectives', **settings):
        modules=dict.fromkeys(DEFAULT_SETTINGS['modules'],False);modules[module]=True
        return Engine(preferences(modules=modules,**settings))

    def test_global_gap_even_focused_no_backlog(self):
        engine=self.engine(coach_profile='focused',speech_gap=120)
        engine.update(raw(0),now=0)
        self.assertTrue(engine.update(raw(255),now=10)['alerts'])
        self.assertFalse(engine.update(raw(315),now=20)['alerts'])
        self.assertFalse(engine.update(raw(320),now=200)['alerts'])

    def test_pause_resume_reconnect_reset_and_demo_isolation(self):
        engine=self.engine();engine.update(raw(0),now=0);engine.configure({'paused':True})
        self.assertFalse(engine.update(raw(255),now=255)['alerts']);engine.configure({'paused':False})
        self.assertFalse(engine.update(raw(256),now=256)['alerts'])
        engine.update({},now=300);self.assertFalse(engine.update(raw(315),now=315)['alerts'])
        engine.reset();engine.update(raw(0),now=400);self.assertTrue(engine.update(raw(255),now=450)['alerts'])
        engine=self.engine(mode='demo');engine.update(raw(0),now=0);self.assertFalse(engine.update(raw(255),now=255)['alerts'])

    def test_provider_uses_current_frame_and_gold_crossing(self):
        engine=self.engine(module='gold');seen=[]
        def provider(snapshot):
            seen.append(snapshot['player']['gold_exact']);return guide(900)
        engine.coach_context_provider=provider;engine.update(raw(0,gold=800),now=0)
        result=engine.update(raw(20,gold=900),now=20)
        self.assertEqual(seen,[800,900]);self.assertEqual(result['alerts'][0]['title'],'Compra pronta')
        self.assertNotIn('_strict_gap',result['alerts'][0])

    def test_higher_priority_health_consumes_purchase_without_backlog(self):
        engine=self.engine(module='gold');engine.configure({'modules':{'health':True}})
        engine.coach_context_provider=lambda snap:guide(900)
        engine.update(raw(0,gold=800),now=0)
        output=engine.update(raw(20,gold=900,health=20),now=20)
        self.assertEqual(output['alerts'][0]['kind'],'health')
        self.assertFalse(engine.update(raw(60,gold=1000,health=20),now=60)['alerts'])

    def test_real_host_delivers_new_alert_to_feed_and_silent_overlay(self):
        with tempfile.TemporaryDirectory() as directory:
            app=CoachApp(directory,no_voice=True,no_notifications=True,no_overlay=True)
            try:
                app.settings.update(preferences(modules=dict.fromkeys(DEFAULT_SETTINGS['modules'],False)))
                app.settings['modules']['gold']=True;app.settings.update(overlay_enabled=True,notification_enabled=False,voice_enabled=False)
                app.engine.configure(app.settings);app.engine.coach_context_provider=lambda snap:guide(900)
                app.player_profiles=Mock();app.friend_highlights=Mock();app.notifications=Mock();app.speech=Mock()
                app.overlay=Mock();app._ensure_overlay=Mock(return_value=app.overlay)
                app._restore_purchase_plan=Mock();app._sync_purchase_overlay=Mock();app._build_match_panel=Mock()
                app._consume(raw(0,gold=800),'live',0);app._consume(raw(20,gold=900),'live',20)
                self.assertEqual(app.alerts[0]['title'],'Compra pronta')
                app.overlay.notify.assert_called_once()
                app.notifications.notify.assert_not_called();app.speech.say.assert_not_called()
            finally:app.close()

    def test_server_context_only_reads_loaded_catalog_and_selected_variant(self):
        app=CoachApp.__new__(CoachApp);app.settings={'mode':'live'}
        app.purchase_guide=Mock();app.purchase_guide._lock=threading.Lock()
        app.purchase_guide.status.return_value=guide()['guide']
        app.purchase_guide._catalog={3156:{'name':'Mandíbula','total':2900,'valid':True,'recipe':[1]}}
        app.purchase_overlay_plan={'champion_id':58,'role':'TOP','mode':'RIFT'}
        app.purchase_selection={'editorial_id':'selected'}
        app.complete_builds={'builds':[]}
        from unittest.mock import patch
        with patch('server.find_complete',return_value=[{'id':'selected','items':{'complement':[3156],'situational':[]}}]):
            ctx=app._coach_context(frame())
        self.assertEqual(ctx['situational'],[{'id':3156,'name':'Mandíbula'}])
        app.purchase_guide.start.assert_not_called();app.purchase_guide.load_catalog.assert_not_called()
        app.purchase_overlay_plan['role']='MID';self.assertFalse(app._coach_context(frame())['guide'])


if __name__=='__main__':unittest.main()
