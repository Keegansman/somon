'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8'),cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
const ctx=vm.createContext({championNameKey:x=>x.toLowerCase().replace(/[^a-z0-9]/g,'')});
vm.runInContext(`let homeQueueSelection='aram',homeYearSelection='2026';
${cut('  function reliableHomeTimestamp(', '  function homeFilteredSample(')}
${cut('  function aggregateHomeMatches(', '  function homeAggregateKda(')}
${cut('  function homeMatchQueue(', '  function matchPerformanceGrade(')}
${cut('  function homePeriodMatches(', '  function bindHomeScoreboardImage(')}
${cut('  function scoreboardFailure(', '  function homeHasScoreboard(')}
globalThis.h={homeQueueCategory,aggregateHomeMatches,homeTrendRows,homeMatchRows,homeMatchQueue,scoreboardFailure};`,ctx);
const rows=[450,2400,9999,420,490].map((queue_id,i)=>({profile_id:'proof',match_id:'BR1_'+i,queue_id,game_mode:i===2?'KIWI':'OTHER',completed:true,result:i===1?'loss':'win',champion:i===1?'Jinx':'Ahri',kills:3,deaths:2,assists:4,created_at:'2026-11-'+(10+i)+'T12:00:00Z'}));
const snapshot=JSON.stringify(rows),h=ctx.h;
assert.deepEqual(Array.from(h.homeMatchRows(rows,'proof'),r=>r.queue_id),[9999,2400,450]);
const aram=rows.filter(row=>h.homeQueueCategory(row)==='aram'),agg=h.aggregateHomeMatches(aram,'proof');
assert.equal(agg.count,3);assert.equal(agg.wins,2);assert.equal(agg.favorites[0].name,'Ahri');assert.equal(agg.favorites[0].count,2);
assert.equal(h.homeTrendRows(rows,'proof','aram','2026','season',Date.parse('2026-11-20T18:00:00Z')).length,3);
assert.equal(h.homeMatchQueue(rows[0]),'ARAM');assert.equal(h.homeMatchQueue(rows[1]),'ARAM: Caos');
assert.equal(h.homeQueueCategory({queue_id:9998,game_mode:'ARAM'}),'aram');
assert.equal(h.homeQueueCategory({queue_id:420,game_mode:'ARAM'}),'solo');
assert.equal(h.homeQueueCategory({queue_id:1700,game_mode:'OTHER'}),'other');assert.equal(JSON.stringify(rows),snapshot);
const failure=h.scoreboardFailure({match_errors:{BR1_1:{category:'forbidden',http_status:403,fallback_error:'local_unavailable'}}},'BR1_1');assert.match(failure.message,/HTTP 403.*cliente do LoL/);assert.doesNotMatch(failure.message,/chave/i);assert.equal(h.scoreboardFailure({error:'local_unavailable'},'BR1_1').retryable,true);
console.log('PASS D08.5.69: ARAM/2400/KIWI, KPIs/melhores/evolução/recentes, rótulos específicos, filas tradicionais e dados intactos.');
