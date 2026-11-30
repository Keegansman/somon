'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const src = fs.readFileSync('web/app.js', 'utf8');
const start = src.indexOf('  const lastDraftRender =');
const end = src.indexOf('  function renderClientSession()', start);
const quickStart = src.indexOf('  let quickBuildCatalog,');
const quickEnd = src.indexOf('  const d07ExampleItems', quickStart);
const itemsStart = src.indexOf('  function d07Items(');
const itemsEnd = src.indexOf('  function d07Gold(', itemsStart);
const finalStart = src.indexOf('  function finalBuildEntries(');
const finalEnd = src.indexOf('  function editorialItemName(', finalStart);
const bindingsStart = src.indexOf('  $("draft-champion-select").addEventListener(');
const bindingsEnd = src.indexOf('  $("export-diagnostics").addEventListener(', bindingsStart);
assert(start >= 0 && end > start && bindingsStart >= 0 && bindingsEnd > bindingsStart);

const nodes = new Map();
let focused;
let openedView;
let tabRenders = 0;
const pending = [];
function element(tag, cls = '', text = '') {
  const classes = new Set(cls.split(' '));
  return {
    tag, cls, text, children: [], hidden: false, attrs: {}, handlers: {}, dataset: {},
    get textContent() { return this.text; },
    set textContent(value) { this.text = value; },
    classList: {add: name => classes.add(name), remove: name => classes.delete(name), contains: name => classes.has(name)},
    append(...children) { this.children.push(...children); },
    prepend(...children) { this.children.unshift(...children); },
    replaceChild(child, previous) { this.children[this.children.indexOf(previous)] = child; },
    replaceChildren(...children) { this.children = children; },
    setAttribute(name, value) { this.attrs[name] = value; },
    addEventListener(name, handler) { this.handlers[name] = handler; },
    querySelectorAll(tag) { return this.children.flatMap(child => [...(child.tag === tag ? [child] : []), ...child.querySelectorAll(tag)]); },
    querySelector(tag) { return this.querySelectorAll(tag)[0]; },
    focus() { focused = this; }
  };
}
function $(id) {
  if (!nodes.has(id)) nodes.set(id, element('div'));
  return nodes.get(id);
}
const ctx = vm.createContext({
  $, element, setText: (id, text) => { $(id).text = text; },
  AbortController, selectedRiotProfile: accounts => accounts, homeMatchDate: value => value?.slice(0,10) || 'Data indisponível',
  homeMatchQueue: row => row.queue_id === 420 ? 'Solo/Duo' : row.queue_id === 450 ? 'ARAM' : 'Modo não informado',
  api: (path, options) => new Promise(resolve => pending.push({path,options,resolve})),
  EDITORIAL_NAMES: {8010:'Conquistador', 8005:'Pressione o Ataque', 8008:'Ritmo Fatal'},
  renderSmartTab() { tabRenders++; },
  currentMatchPanel:()=>null, playersCurrent:()=>false, clientSessionView:()=>({heading:"",elapsed:""}),
  icon: name => Object.assign(element('svg', 'icon'), {name}),
  gameIcon: (src, name, cls) => Object.assign(element('span', cls), {src, name}),
  showView: (view, options) => { openedView = [view, options.focus]; },
  championCatalogEntry: ({champion_id}) => ({id:champion_id, name: 'Campeão ' + champion_id}),
  championPortrait: ({champion_id}, cls) => Object.assign(element('img', cls), {champion_id})
});
vm.runInContext(`
let currentView="dashboard",connected=true,stopped=false,preparationClient=null,preparationClientUpdatedAt=0;
let riotAccounts=null, riotAccountsMutation=false;
let state={app:{mode:'live'},client_session:{available:true,fresh:true,phase:'ReadyCheck'},champion_icons:{version:'1',ready:3}};
${src.slice(start,end)}
${src.slice(quickStart,quickEnd)}
${src.slice(itemsStart,itemsEnd)}
${src.slice(finalStart,finalEnd)}
quickBuildCatalog={patch:"26.22",item_names:{1001:"Botas"},rune_names:{},byChampion:new Map()};
globalThis.addQuickRows=rows=>{
  quickBuildCatalog.byChampion = indexQuickBuilds(rows);
};
${src.slice(bindingsStart,bindingsEnd)}
globalThis.run=renderDraft; globalThis.setSession=x=>state.client_session=x; globalThis.setConnection=x=>connected=x;
globalThis.setOffline=x=>state.offline_draft=x; globalThis.setMode=x=>state.app.mode=x;
globalThis.setAccount=x=>{riotAccounts=x;renderDraft();};
globalThis.setCatalog=rows=>{state.champion_icons.champions=rows;};
globalThis.setPlanCatalog=x=>state.draft_plan_catalog=x; globalThis.resolvePlan=findDraftPlan;
globalThis.setDemoStats=rows=>state.demo_matchup_stats=rows;
globalThis.candidates=selectDraftCandidates;`, ctx);

// D08.5.105 moves the legacy slot banners/cards into the contextual panel.
// Keep candidate/source and async-personal contracts here; real DOM/layout coverage
// lives in test_draft_d085105.cjs instead of asserting the removed giant cards.
const catalog=JSON.parse(fs.readFileSync('offline-data/draft-plans.json','utf8'));
ctx.setPlanCatalog(catalog);
vm.runInContext('syncDraftPlanCatalog(state.draft_plan_catalog);',ctx);
const context={demo:false,role:'TOP',mode:'RIFT',patch:'16.22.1',queue:420};
const candidate={champion_id:4,opponent_id:24,role:'TOP',mode:'RIFT',patch:'16.22.1',result:'favorable',win_rate:54.2,sample_games:1234,source:'Fonte de teste',source_url:'https://example.invalid/statistics'};
for(const count of [0,1,2,3,4]){
 const rows=Array.from({length:count},(_,i)=>({...candidate,champion_id:i+1}));
 if(count)rows.push({...rows[0]});
 const selected=ctx.candidates({champion_id:24},context,rows);
 assert.equal(selected.length,Math.min(count,3));
 assert.ok(selected.every(row=>row.kind==='statistical'&&row.context.queue===420&&row.evidence.source.authorized));
}
for(const patch of [{role:'MID'},{mode:'ARAM'},{patch:'26.21'},{result:'unknown'},{win_rate:NaN},{win_rate:101},{sample_games:0},{source:''},{source_url:'http://example.invalid/'}])assert.equal(ctx.candidates({champion_id:24},context,[{...candidate,...patch}]).length,0);
assert.equal(ctx.candidates({champion_id:24,provisional:true},context,[candidate]).length,0);
assert.equal(ctx.candidates({champion_id:24},{...context,role:null},[candidate]).length,0);
const demo={demo:true,role:'TOP',mode:'RIFT',patch:'26.22'},camille={champion_id:164};
assert.equal(ctx.candidates(camille,demo,[])[0].kind,'editorial');
for(const change of [{role:null},{role:'MID'},{patch:'26.21'},{mode:'ARAM'}])assert.equal(ctx.candidates(camille,{...demo,...change},[]).length,0);
assert.equal(ctx.candidates({...camille,provisional:true},demo,[]).length,0);
assert.equal(ctx.candidates(camille,context,[]).length,0,'illustrative picks do not escape Demo');
vm.runInContext('globalThis.personal=loadDraftPersonal;',ctx);
(async()=>{
 const account={id:'a',riot_id:'ContaA#BR',region:'BR1',has_puuid:true};
 const perf=element('div'),mastery=element('div'),role=element('p','','Função indisponível');
 const old=new AbortController();ctx.personal(58,account,perf,mastery,role,old.signal);
 const first=pending.shift();assert.match(first.path,/champion_id=58&personal=1/);old.abort();
 const current=new AbortController();ctx.personal(24,account,perf,mastery,role,current.signal);
 const second=pending.shift();first.resolve({available:true,profile_id:'a',champion_id:58,mastery:{level:777,points:1}});
 second.resolve({available:true,profile_id:'a',champion_id:24,mastery:{level:10,points:40},history:{stored_count:0}});
 await new Promise(resolve=>setImmediate(resolve));
 const text=n=>[n.text,...n.children.map(text)].join(' ');
 assert.match(text(mastery),/Nível 10/);assert.doesNotMatch(text(mastery),/777/);
 assert.match(text(perf),/Histórico da conta ainda não recuperado/);
 ctx.personal(24,account,perf,mastery,role,new AbortController().signal);
 pending.shift().resolve({available:true,profile_id:'other',champion_id:24,mastery:{level:999,points:40}});
 await new Promise(resolve=>setImmediate(resolve));assert.doesNotMatch(text(mastery),/999/);
 console.log('PASS Draft RB/M08A updated D08.5.105: source/role/mode/patch gates, no provisional candidates, deduplication, demo isolation and aborted/wrong-account personal responses.');
})().catch(error=>{console.error(error);process.exitCode=1});
