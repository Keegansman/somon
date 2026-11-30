'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8');
const start=src.indexOf('  function refreshHomeExtended('),end=src.indexOf('  function selectedRiotProfile(',start);
assert(start>=0 && end>start);
const pending=[],nodes=new Map();
const $=id=>{if(!nodes.has(id))nodes.set(id,{disabled:false,textContent:''});return nodes.get(id)};
const ctx=vm.createContext({$,Date,setText:(id,v)=>$(id).textContent=v,clearTimeout(){},setTimeout(){return 1},api:(path,options)=>new Promise((resolve,reject)=>pending.push({path,options,resolve,reject}))});
vm.runInContext(`let homeMatchSerial=1,homeMatchProfile='a',homeFullHistory=null,homeFullHistoryAt=0,homeBackfill=null,homeBackfillTimer=null,currentView='home',riotAccounts={selected_id:'a'};let rerenders=0,syncs=0;
function selectedRiotProfile(a){return {id:a.selected_id}} function renderHomeMatches(){rerenders++} function syncHomeMatches(){syncs++}
${src.slice(start,end)}
globalThis.h={refreshHomeExtended,changeHomeBackfill,select(id){riotAccounts.selected_id=id;homeMatchProfile=id;homeMatchSerial++},state(){return {homeFullHistory,homeBackfill,rerenders,syncs}}};`,ctx);
(async()=>{
 const h=ctx.h; h.refreshHomeExtended('a',1);assert.equal(pending.length,2);
 const oldStats=pending.shift(),oldState=pending.shift();h.select('b');
 oldStats.resolve({profile_id:'a',groups:{all:{count:999}}});oldState.resolve({profile_id:'a',state:'running'});await new Promise(setImmediate);
 assert.equal(h.state().homeFullHistory,null);assert.equal(h.state().homeBackfill,null);
 h.refreshHomeExtended('b',2);const stats=pending.shift(),status=pending.shift();
 stats.resolve({profile_id:'b',groups:{all:{count:620}}});status.resolve({profile_id:'b',state:'idle'});await new Promise(setImmediate);
 assert.equal(h.state().homeFullHistory.groups.all.count,620);assert.equal(h.state().homeBackfill.state,'idle');
 h.changeHomeBackfill();const startCall=pending.shift();assert.equal(startCall.options.body.action,'start');assert.equal(startCall.options.body.profile_id,'b');
 startCall.resolve({profile_id:'b',state:'running'});await new Promise(setImmediate);assert.equal(h.state().syncs,1);
 console.log('PASS recuperação: ação explícita, dados agregados e rejeição de respostas atrasadas');
})().catch(e=>{console.error(e);process.exitCode=1});
