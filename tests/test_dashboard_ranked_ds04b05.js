'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8'),a=src.indexOf('  function aggregateHomeMatches('),b=src.indexOf('  function renderHomeAggregates()',a),q=src.indexOf('  function homeMatchQueue('),qe=src.indexOf('  function homeMatchKda(',q);
const nodes=new Map(),requests=[];
const tabValues=['solo','flex','aram','normal','all','other'];
function node(id){if(!nodes.has(id))nodes.set(id,{text:'',children:[],attrs:{},dataset:id.startsWith('home-tab-')?{homeQueue:id.slice(9)}:{},hidden:false,querySelectorAll(){return tabValues.map(v=>node('home-tab-'+v))},getAttribute(k){return this.attrs[k]??null},setAttribute(k,v){this.attrs[k]=v},removeAttribute(k){delete this.attrs[k]},replaceChildren(...v){this.children=v},append(...v){this.children.push(...v)},set src(v){this.attrs.src=v},get src(){return this.attrs.src}});return nodes.get(id)}
function element(tag,cls='',text=''){return {tag,cls,text,style:{},children:[],append(...v){this.children.push(...v)}}}
const ctx=vm.createContext({$:node,element,setText:(id,v)=>node(id).text=v,document:{createElementNS:(_n,tag)=>({tag,attrs:{},children:[],setAttribute(k,v){this.attrs[k]=v},append(...v){this.children.push(...v)}})},championNameKey:x=>x.toLowerCase(),homeMatchDate:x=>x.slice(0,10),setTimeout:()=>1,clearTimeout:()=>{},api:()=>new Promise((resolve,reject)=>requests.push({resolve,reject})),Date,Number,String,Array,Map});
vm.runInContext(`let homeMatchProfile='a',homeMatchLoading=false,homeMatchData=null,riotAccounts={selected_id:'a',profiles:[{id:'a',riot_id:'A#BR1'}]};
let homeQueueSelection="solo";let homeRankProfile=null,homeRankData=null,homeRankSerial=0,homeRankTimer=null,homeRankLoading=false,homeRankNextCheck=0;
function selectedRiotProfile(a){return a?.profiles.find(p=>p.id===a.selected_id)||null}
${src.slice(q,qe)}\n${src.slice(a,b)}
${src.slice(src.indexOf("  function renderHomeProfileRank("),src.indexOf("  function clearHomeMatches("))}
globalThis.h={aggregateHomeMatches,homeQueueCategory,homeFilteredSample,renderHomeSituation,loadHomeRank,clearHomeRank,setQueue(q){homeQueueSelection=q},queue(){return homeQueueSelection},setRank(r){homeRankProfile='a';homeRankData=r},switchTo(id){homeMatchProfile=id;riotAccounts={selected_id:id,profiles:[{id,riot_id:'B#BR1'}]}},rank(){return homeRankData}};`,ctx);
const h=ctx.h,row=(queue,result='win')=>({profile_id:'a',completed:true,champion:'Ahri',result,kills:4,deaths:2,assists:2,queue_id:queue,created_at:'2026-10-01T00:00:00Z'});
assert.equal(h.queue(),'solo');h.setQueue('flex');h.switchTo('b');assert.equal(h.queue(),'flex');h.switchTo('a');
const rows=[row(420),row(420,'loss'),row(440),row(400),row(430),row(490),row(450),row(480),row(1700)];const data=h.aggregateHomeMatches(rows,'a');
for(const [id,cat] of [[420,'solo'],[440,'flex'],[400,'normal'],[430,'normal'],[490,'normal'],[450,'aram'],[480,'other'],[1700,'other']]) assert.equal(h.homeQueueCategory({queue_id:id}),cat);
for(const [cat,n] of [['all',9],['solo',2],['flex',1],['normal',3],['aram',1],['other',2]])assert.equal(h.homeFilteredSample(data,'a',cat).count,n);
assert.equal(h.homeFilteredSample(data,'a','solo').wins,1);assert.equal(h.homeFilteredSample(data,'a','solo').kda,3);
h.setQueue('solo');h.setRank({state:'ready',has_cache:true,updated_at:'2026-10-31T00:00:00Z',entries:{RANKED_SOLO_5x5:{tier:'GOLD',division:'II',lp:32,wins:12,losses:8},RANKED_FLEX_SR:{tier:'SILVER',division:'IV',lp:5,wins:3,losses:4}}});
h.renderHomeSituation(data,{id:'a',riot_id:'A#BR1'},{matches:rows});assert.equal(node('home-current-trend').children.filter(x=>x.tag==='circle').length,1);assert(node('home-current-queues').children.length<=4);assert.equal(node('home-profile-rank-label').text,'Ouro II · 32 PDL');
h.setQueue('flex');h.renderHomeSituation(data,{id:'a',riot_id:'A#BR1'},{matches:rows});assert.equal(node('home-profile-rank-label').text,'Prata IV · 5 PDL');assert.equal(node('home-tab-flex').attrs['aria-selected'],'true');assert.equal(node('home-tab-solo').attrs['aria-selected'],'false');
h.setQueue('aram');h.renderHomeSituation(data,{id:'a',riot_id:'A#BR1'},{matches:rows});assert.equal(node('home-profile-rank-label').text,'Ouro II · 32 PDL');
h.setQueue('flex');const emptyQueue=h.aggregateHomeMatches([row(420)],'a');h.renderHomeSituation(emptyQueue,{id:'a',riot_id:'A#BR1'},{matches:[row(420)]});assert.equal(h.queue(),'flex');
h.setQueue('solo');h.setRank({state:'ready',has_cache:true,entries:{}});h.renderHomeSituation(data,{id:'a',riot_id:'A#BR1'},{matches:rows});assert.equal(node('home-profile-rank-label').text,'Não ranqueado');assert.equal(node('home-profile-rank-image').hidden,true);
h.setRank({state:'cached',error:'offline',has_cache:true,updated_at:'2026-10-31T00:00:00Z',entries:{}});h.renderHomeSituation(data,{id:'a',riot_id:'A#BR1'},{matches:rows});assert.equal(node('home-profile-rank-label').text,'Elo indisponível');
h.setRank({state:'error',error:'invalid_key',has_cache:false});h.renderHomeSituation(data,{id:'a',riot_id:'A#BR1'},{matches:rows});assert.equal(node('home-profile-rank-label').text,'Elo indisponível');
(async()=>{h.clearHomeRank();h.loadHomeRank();const old=requests.shift();assert(old);h.clearHomeRank();h.switchTo('b');old.resolve({profile_id:'a',state:'ready',has_cache:true,entries:{}});await new Promise(setImmediate);assert.equal(h.rank(),null);console.log('PASS filtros, ranking oficial e resposta atrasada');})().catch(e=>{console.error(e);process.exitCode=1});
