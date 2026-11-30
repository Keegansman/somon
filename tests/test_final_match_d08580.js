'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8'),cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
const nodes=new Map();function $(id){if(!nodes.has(id))nodes.set(id,{children:[],dataset:{},setAttribute(){},removeAttribute(){},focus(){this.focused=true}});return nodes.get(id)}
const ctx=vm.createContext({$,console});
vm.runInContext(`
let currentView="dashboard",connected=true,stopped=false,current=true;
let state={app:{mode:'live',match_session:'one',connection:'connected',last_read_at:100},server_time:100,
 snapshot:{map_number:11,game_time:120,team_kills:3,enemy_kills:2,allies:[{champion_id:58,self:true,role:'SUPPORT',observed_role:'TOP',items:[{id:1001}]}],enemies:[{champion_id:24,role:'TOP'}]},
 match_panel:{fields:{gold:900,kills:2,time:120}},purchase_guide:{available:true,target:{id:3071,name:'Cutelo Negro'}},alerts:[{id:1,text:'Observado'}],
 client_session:{available:true,fresh:true,phase:'InProgress'}};
const currentMatchPanel=()=>current ? state.match_panel : null,playersCurrent=()=>current;
const observedPlayers=side=>state.snapshot?.[side==='ally'?'allies':'enemies'] || [];
const exactPlayerProfile=()=>({ranked:{tier:'GOLD',division:'IV'}});
let draftDemoScene=null,callbacks=[];
const setText=(id,text)=>$(id).textContent=text,clientSessionView=()=>({heading:'Solo/Duo',elapsed:'0:42'});
function renderSnapshot(){callbacks.push('snapshot')}function renderSmartTab(){callbacks.push('tab')}function renderPurchaseGuide(){callbacks.push('guide')}function renderAlerts(){callbacks.push('alerts')}function renderObjectives(){callbacks.push('objectives')}
${cut('  function tabGroupMember(', '  function d07TabTeam(')}
${cut('  let lastRealMatchReading =', '  const d07ExampleItems =')}
globalThis.api={sync:syncFinalMatchReading,read:retainedMatchReading,stage:renderMatchStage,clear:clearFinalMatchReading,
 state:()=>state,replace(value){state=value},current(value){current=value},cache:()=>lastRealMatchReading,callbacks:()=>callbacks};
`,ctx);
const api=ctx.api,original=JSON.stringify(api.state());api.sync();assert.equal(JSON.stringify(api.state()),original);assert.equal(api.read(),null);
assert.equal(api.cache().teams.ally[0].role,'TOP');assert.equal(api.cache().teams.ally[0].final_ranked.tier,'GOLD');
api.state().app.session_complete=true;api.state().client_session.phase='EndOfGame';api.current(false);api.sync();
const final=api.read();assert.equal(final.snapshot.game_time,120);assert.equal(final.panel.fields.gold,900);
api.state().snapshot.allies[0].items[0].id=999;api.state().match_panel.fields.gold=0;
assert.equal(final.snapshot.allies[0].items[0].id,1001);assert.equal(final.panel.fields.gold,900,'deep copy, no live references');
api.state().snapshot=null;api.state().match_panel=null;api.state().purchase_guide=null;api.sync();
assert.equal(api.read(),final,'backend clearing payload does not erase final');assert.equal(api.stage(),'match');assert.equal($('match-final-notice').hidden,false);
api.state().client_session.phase='Lobby';api.state().app.session_complete=false;api.sync();assert.equal(api.read(),final);assert.equal(api.stage(),'match');
api.state().client_session.phase='Matchmaking';assert.equal(api.stage(),'match','retain until found, not just queue entry');
api.state().client_session.search_state='found';assert.equal(api.stage(),'ready');assert.equal(api.cache(),null);assert.equal($('match-final-notice').hidden,true);
api.replace(JSON.parse(original));api.current(true);api.sync();api.state().app.session_complete=true;api.sync();api.clear();
assert.equal(api.cache(),null);assert.equal(api.read(),null);assert.equal($('dashboard-title').focused,true);assert.equal(api.stage(),'lobby');
api.sync();assert.equal(api.read(),null,'clear stays cleared on subsequent ended polls');
api.replace(JSON.parse(original));api.current(true);api.sync();api.state().app.session_complete=true;api.sync();api.state().app.mode='demo';api.sync();assert.equal(api.cache(),null);
for(const phase of ['ReadyCheck','ChampSelect','GameStart']){
 api.replace(JSON.parse(original));api.current(true);api.sync();api.state().app.session_complete=true;api.sync();api.state().client_session.phase=phase;api.sync();assert.equal(api.read(),null,phase+' clears retained state');
}
api.replace(JSON.parse(original));api.current(true);api.sync();api.state().app.session_complete=true;api.sync();
api.state().app.session_complete=false;api.sync();assert.notEqual(api.read(),null,'same session/read cannot revive a finished match');
api.state().app={mode:'live',match_session:'two',connection:'connected'};api.state().snapshot.game_time=5;api.sync();assert.equal(api.read(),null);assert.equal(api.cache().snapshot.game_time,5);assert.equal(api.cache().app.match_session,'two');
api.cache().snapshot.game_time=7;assert.equal(api.state().snapshot.game_time,5,'render data cannot edit incoming state');
console.log('PASS D08.5.80: real-only deep memory copy, end/empty payload/lobby/queue retention, clear, Demo, new draft and new active session; no persistence or network.');
