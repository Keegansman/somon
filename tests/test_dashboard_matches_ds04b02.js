'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8');
const start=source.indexOf('  function clearHomeMatches() {');
const end=source.indexOf('  function selectedRiotProfile(accounts)',start);
assert(start>=0 && end>start);
const nodes=new Map(), pending=[];
function node(id){if(!nodes.has(id))nodes.set(id,{children:[],dataset:{},textContent:'',replaceChildren(...x){this.children=x;},append(...x){this.children.push(...x);},setAttribute(){},removeAttribute(){}});return nodes.get(id);}
function element(tag,cls='',text=''){return {tag,cls,text,dataset:{},classList:{add(){}},children:[],append(...x){this.children.push(...x)},setAttribute(){},removeAttribute(){},addEventListener(){}};}
const ctx=vm.createContext({$:node,element,setText:(id,v)=>{node(id).textContent=v;},
 championPortrait:p=>element('portrait','',p.champion),gameIcon:(url)=>element('icon','',url),
 clearTimeout:()=>{},setTimeout:()=>1,api:(path)=>new Promise((resolve,reject)=>pending.push({path,resolve,reject})),
 roleNames:{MIDDLE:'Meio'},Date,Number,String,Array});
vm.runInContext(`let homeMatchProfile=null,homeMatchSerial=0,homeMatchData=null,homeMatchLoading=false,homeMatchTimer=null,currentView="home",riotAccounts=null;
let homeDetails={},homeDetailsState='',homeDetailsTimer=null,homeDetailsSerial=0,homeDetailsRequested='',homeExpandedMatch=null;
let homeScoreboard=null,homeScoreboardSerial=0;
let homeFullHistory=null,homeBackfill=null,homeBackfillTimer=null,homeFullHistoryAt=0;
function renderHomeAggregates() {}
let rankLoadCalls=0;
function clearHomeRank() {}
function loadHomeRank() { rankLoadCalls++; }
function selectedRiotProfile(accounts){return accounts?.profiles?.find(p=>p.id===accounts.selected_id)||null;}
${source.slice(start,end)}
globalThis.h={rankCalls(){return rankLoadCalls},homeMatchKda,homeMatchDuration,homeMatchQueue,homeMatchRows,syncHomeMatches,clearHomeMatches,select(id){riotAccounts={selected_id:id,profiles:id?[{id}]:[]}}};`,ctx);
const {h}=ctx;
const rows=Array.from({length:9},(_,i)=>({profile_id:'a',created_at:`2026-10-${String(i+1).padStart(2,'0')}T00:00:00Z`,result:i%2?'win':'loss',champion:'Ahri',kills:3,deaths:2,assists:4,duration:125,queue_id:420,role:'MIDDLE'}));
assert.deepEqual(Array.from(h.homeMatchRows([...rows,{profile_id:'b',created_at:'2027-01-01'}],'a'),r=>r.created_at.slice(0,10)),['2026-10-09','2026-10-08','2026-10-07','2026-10-06','2026-10-05','2026-10-04','2026-10-03','2026-10-02','2026-10-01']);
assert.equal(h.homeMatchKda(rows[0]),'3,5 KDA'); assert.equal(h.homeMatchKda({kills:1,deaths:0,assists:2}),'Sem mortes');
assert.equal(h.homeMatchKda({kills:null,deaths:2,assists:1}),'KDA indisponível'); assert.equal(h.homeMatchDuration(125),'2:05');
assert.equal(h.homeMatchDuration(null),'Duração indisponível'); assert.equal(h.homeMatchQueue({queue_id:450}),'ARAM');
(async()=>{
 h.select('a');h.syncHomeMatches(); assert.equal(h.rankCalls(),1);const old=pending.shift();assert.equal(old.path,'/api/riot/history');
 h.select('b');h.syncHomeMatches(); const current=pending.shift();
 current.resolve({profile_id:'b',matches:[],sync:{},stored:{last_success:null}});await new Promise(setImmediate);
 assert.match(node('home-match-status').textContent,/ainda não sincronizado/);
 old.resolve({profile_id:'a',matches:rows,sync:{}});await new Promise(setImmediate);
 assert.equal(node('home-match-list').children.length,1);assert.equal(node('home-match-list').children[0].cls,'dv-real-empty');
 pending.length=0;h.select('a');h.syncHomeMatches();pending.shift().resolve({profile_id:'a',matches:rows,sync:{},stored:{last_error:'offline'}});await new Promise(setImmediate);
 assert.equal(node('home-match-list').children.length,9);assert.match(node('home-match-status').textContent,/falhou/);
 const rendered=node('home-match-list').children;assert(rendered.some(x=>x.cls.includes('is-win')));assert(rendered.some(x=>x.cls.includes('is-loss')));
 pending.length=0;h.syncHomeMatches(true);pending.shift().reject(Error('offline'));await new Promise(setImmediate);
 assert.equal(node('home-match-list').children.length,9);assert.match(node('home-match-status').textContent,/indisponível/);
 pending.length=0;h.syncHomeMatches(true);pending.shift().resolve({profile_id:'a',matches:[rows[0]],sync:{running:false},stored:{last_success:'2026-10-31T12:00:00Z'}});await new Promise(setImmediate);
 assert.equal(node('home-match-list').children.length,1);assert.match(node('home-match-status').textContent,/sincronizados/);
 h.select(null);h.syncHomeMatches();assert.equal(node('home-match-list').children.length,0);
 console.log('PASS partidas: até dez, ordenação, KDA, offline e troca com resposta atrasada');
})().catch(error=>{console.error(error);process.exitCode=1});
