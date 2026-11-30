'use strict';
const {execFileSync}=require('node:child_process');
process.env.HISTORY_MOTION_D128='1';
process.env.HISTORY_OBJECTIVES_D128=execFileSync('runtime/python.exe',['-c',
 "import json;from match_details import extract_team_objectives;print(json.dumps(extract_team_objectives([{'teamId':100,'objectives':{k:{'kills':v} for k,v in [('dragon',3),('baron',1),('riftHerald',1),('tower',8),('horde',6)]}},{'teamId':200,'objectives':{k:{'kills':v} for k,v in [('dragon',1),('baron',0),('riftHerald',0),('tower',2),('horde',0)]}}])))"
],{encoding:'utf8'});
require('./test_history_kit_d085127.cjs');
