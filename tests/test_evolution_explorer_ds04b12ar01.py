import unittest
from dashboard_history import _explore
from tests.test_dashboard_evolution_ds04b12a import row

class ExplorerTests(unittest.TestCase):
    def test_moving_kda_comparison_and_roles(self):
        rows=[{**row(i,result='win' if i>=20 else 'loss'),'champion':'Ahri','role':'MIDDLE'} for i in range(40)]
        data=_explore(rows,'a','solo','20')
        self.assertEqual(data['current']['wins'],20);self.assertEqual(data['previous']['losses'],20)
        self.assertEqual(data['current']['kda'],5);self.assertEqual(data['charts'][4]['moving'],100)
        self.assertEqual(data['charts'][4]['window_wins'],5);self.assertIsNone(data['charts'][3]['moving'])
        self.assertEqual(data['current_breakdown']['roles']['MIDDLE'],20)
        self.assertEqual(data['current_breakdown']['champions'][0]['count'],20)
    def test_missing_dates_kda_aram_and_filters(self):
        rows=[{**row(1,450),'champion':'Ahri','role':'MIDDLE','deaths':0}, {**row(2,450),'champion':'Jinx','kills':None}, {**row(3,420),'created_at':'invalid'},row(4,999)]
        data=_explore(rows,'a','aram','10');self.assertEqual(data['current']['count'],2);self.assertFalse(data['current']['kda_available'])
        self.assertTrue(data['charts'][0]['zero_deaths']);self.assertEqual(data['current_breakdown']['roles'],{})
        self.assertIsNone(data['previous']);self.assertEqual(_explore(rows,'a','all','all')['undated_excluded'],1)
        self.assertEqual(_explore(rows,'a','other','all')['current']['count'],1)
        self.assertEqual(_explore(rows,'a','all','all','2026-01-03','')['current']['count'],2)
    def test_bounded_charts_and_profile_isolation(self):
        rows=[{**row(i),'champion':'Ahri'} for i in range(300)]+[row(400,profile='b')]
        data=_explore(rows,'a','all','all');self.assertEqual(data['current']['count'],300);self.assertEqual(len(data['charts']),200)
        self.assertTrue(data['charts_truncated']);self.assertIsNone(data['previous'])

if __name__=='__main__':unittest.main()
