'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8');
const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
const ctx=vm.createContext({console});
vm.runInContext(`
let connected=true,stopped=false,preparationClient=null,preparationClientUpdatedAt=0;
let state={app:{mode:'live'},client_session:{available:true,fresh:true,phase:'ChampSelect',queue_id:420,draft:{allies:[{champion_id:58,name:'Renekton',role:'TOP',self:true},{champion_id:64,name:'Lee Sin',role:'JUNGLE'}],enemies:[{champion_id:103,name:'Ahri',role:'MID'}]}}};
let draftProfilePick=null,draftDemoScene=null,draftManualChampion=null;
const d07TabRoles=['TOP','JUNGLE','MID','ADC','SUPPORT'];
const scene={own:{champion_id:58,name:'Renekton'},opponent:{champion_id:24,name:'Jax'},role:'TOP',mode:'RIFT'};
function draftDemoSceneFor(key){return key ? scene : null}
function d07DemoDraftTeam(lead){return lead ? [{...lead,role:scene.role}] : []}
function championCatalogEntry(player){return {id:player.champion_id,name:"Consultado"}}
function quickBuildChampion(player){return player && {id:player.champion_id,name:player.name}}
${cut('  function matchExperienceStage(', '  function renderMatchStage(')}
${cut('  function quickDraftBuildMode(', '  function quickBuildChampion(')}
${cut('  function draftPreparationSubject(', '  function renderClientSession(')}
globalThis.stage=matchExperienceStage;
globalThis.subject=draftPreparationSubject;
globalThis.select=(side,index,id)=>{draftProfilePick={side,index,id}};
globalThis.reset=()=>{draftProfilePick=null};
globalThis.manual=id=>draftManualChampion=id;
globalThis.client=()=>state.client_session;
globalThis.mode=value=>state.app.mode=value;
globalThis.demo=key=>draftDemoScene=key;
`,ctx);
const base={enabled:true,demo:false,matchActive:false,finished:false,browsing:false};
for(const [phase,expected] of [['None','lobby'],['Lobby','lobby'],['Matchmaking','queue'],['ReadyCheck','ready'],['ChampSelect','selection'],['GameStart','match'],['InProgress','match'],['Reconnect','match'],['EndOfGame','lobby']]){
 assert.equal(ctx.stage({...base,phase,finished:phase==='EndOfGame'}),expected);
}
assert.equal(ctx.stage({...base,phase:'Matchmaking',searchState:'found'}),'ready');
for(const phase of ['Lobby','Matchmaking','ReadyCheck','ChampSelect'])assert.notEqual(ctx.stage({...base,phase,matchActive:true}),'match','pregame wins over stale snapshot');
assert.equal(ctx.stage({...base,phase:null,matchActive:true}),'match','fresh snapshot without LCU');
assert.equal(ctx.stage({...base,phase:null,browsing:true}),'lobby','old browser flag cannot force Draft outside selection');
assert.equal(ctx.stage({...base,demo:true,matchActive:true}),'match');
assert.equal(ctx.stage({...base,demo:true,draftDemo:true,matchActive:true}),'selection','demo Draft replaces TAB');
assert.equal(ctx.stage({...base,enabled:false,matchActive:true,draftDemo:true}),'lobby');
assert.equal(ctx.stage({...base,finished:true,matchActive:true}),'lobby');
assert.equal(ctx.subject().id,58);assert.equal(ctx.subject().role,'TOP');
ctx.select('allies',1,64);assert.equal(ctx.subject().id,64);assert.equal(ctx.subject().role,'JUNGLE');
ctx.select('enemies',0,103);assert.equal(ctx.subject().id,103);assert.equal(ctx.subject().role,'MID');
ctx.client().queue_id=2400;assert.equal(ctx.subject().mode,'ARAM');assert.equal(ctx.subject().role,'ARAM');
ctx.client().draft.enemies[0].provisional=true;assert.equal(ctx.subject(),null,'no provisional target');
ctx.client().draft.enemies[0].provisional=false;ctx.select('enemies',0,999);assert.equal(ctx.subject().id,58,'stale champion selection falls back to own');
ctx.manual(202);assert.equal(ctx.subject().id,202);assert.equal(ctx.subject().role,'ARAM');ctx.manual(null);
ctx.client().fresh=false;assert.equal(ctx.subject(),null);
ctx.mode('demo');ctx.demo('reviewed');ctx.reset();assert.equal(ctx.subject().id,58);assert.equal(ctx.subject().demo,true);
ctx.select('enemies',0,24);assert.equal(ctx.subject().id,24);
console.log('PASS D08.5.79: stage precedence, stale snapshot, explicit consultation, Demo/live and contextual Draft own/ally/enemy/ARAM without writes.');
