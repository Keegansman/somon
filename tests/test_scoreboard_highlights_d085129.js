'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),ctx=vm.createContext({});
vm.runInContext(source.slice(source.indexOf('  function scoreboardHighlights('),source.indexOf('  function homeMatchTeams(')),ctx);
const board={participants:Array.from({length:10},(_,i)=>({damage:10000-i*500,cs:200-i,gold:15000-i*100,vision:i,first_blood:i===0,multi_kill:i===0?5:null}))};
const saved=JSON.stringify(board),result=ctx.scoreboardHighlights(board);
assert.equal(JSON.stringify(board),saved);assert.deepEqual(result,ctx.scoreboardHighlights(board));
assert.deepEqual(Array.from(result[0],t=>t.id),['first-blood','multi-kill','damage','farm','gold']);
assert.equal(result[9][0].id,'vision');assert.equal(result[0][1].label,'Penta Kill');
const clone=()=>JSON.parse(saved);
let other=clone();other.participants[1].damage=10000;
assert.match(ctx.scoreboardHighlights(other)[1].find(t=>t.id==='damage').tooltip,/empate entre 2/);
for(const bad of [null,undefined,-1,NaN,Infinity,'100',true]){
 other=clone();other.participants[0].damage=bad;assert.ok(ctx.scoreboardHighlights(other).every(tags=>!tags.some(t=>t.id==='damage')));
}
other=clone();other.participants.forEach(p=>{p.vision=0;p.lane_cs=p.cs;p.jungle_cs=1;delete p.cs});
assert.ok(ctx.scoreboardHighlights(other)[0].some(t=>t.id==='farm'));assert.ok(ctx.scoreboardHighlights(other).every(tags=>!tags.some(t=>t.id==='vision')));
for(const [n,label] of [[2,'Double Kill'],[3,'Triple Kill'],[4,'Quadra Kill'],[5,'Penta Kill']]){other=clone();other.participants[0].multi_kill=n;assert.equal(ctx.scoreboardHighlights(other)[0].find(t=>t.id==='multi-kill').label,label)}
for(const n of [0,1,6,'5',true,null]){other=clone();other.participants[0].multi_kill=n;assert.ok(!ctx.scoreboardHighlights(other)[0].some(t=>t.id==='multi-kill'))}
for(const value of [null,{}, {participants:[]}])assert.equal(ctx.scoreboardHighlights(value).length,0);
other=clone();other.participants.pop();assert.ok(ctx.scoreboardHighlights(other).every(tags=>tags.every(t=>['first-blood','multi-kill'].includes(t.id))));
console.log('PASS D08.5.129: destaques determinísticos, empates, dez métricas conhecidas, visão positiva, CS alternativo e metadados opcionais.');
