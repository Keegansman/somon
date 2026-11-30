'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),context=vm.createContext({homeMatchQueue:()=> 'Solo/Duo'});
vm.runInContext(source.slice(source.indexOf('  function reliableHomeTimestamp('),source.indexOf('  function homeQueueCategory(')),context);
const calculate=rows=>context.homeMomentum(rows.map((result,i)=>({result,time:i})));
for(const [results,expected] of [[[],[]],[['win'],[1]],[['loss'],[-1]],[['win','loss','win'],[1,0,1]],[['loss','loss','win'],[-1,-2,-1]],[['win','win','win'],[1,2,3]],[['loss','loss','loss'],[-1,-2,-3]]]){
 const value=calculate(results);assert.deepEqual(Array.from(value.points,p=>p.balance),expected);
 assert.equal(value.balance,expected.at(-1)||0);assert.equal(value.min,Math.min(0,...expected));assert.equal(value.max,Math.max(0,...expected));
}
const input=[{result:'win',time:1},{result:'loss',time:2}],snapshot=JSON.stringify(input);
assert.deepEqual(context.homeMomentum(input),context.homeMomentum(input));assert.equal(JSON.stringify(input),snapshot);
const matches=Array.from({length:25},(_,i)=>({profile_id:'fixture',queue_id:420,result:i%2?'loss':'win',created_at:`2026-06-${String(i+1).padStart(2,'0')}T12:00:00Z`}));
const overview=context.homeSituation({count:25,sample:matches.slice().reverse()},matches,'fixture');
assert.equal(overview.trend.length,20);
assert.equal(overview.trend[0].time,Date.parse(matches[5].created_at));assert.equal(overview.trend.at(-1).time,Date.parse(matches[24].created_at));
assert.equal(context.homeMomentum(overview.trend).balance,0);
const invalid={...matches[0],created_at:'invalid'};
assert.equal(context.homeSituation({count:1,sample:[invalid]},[invalid],'fixture').trend.length,0);
console.log('PASS D08.5.58: saldo determinístico/puro, zero inicial, extremos, ordem cronológica, últimas 20, datas inválidas e saldo neutro.');
