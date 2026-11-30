'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8');
const a=src.indexOf('  function aggregateHomeMatches('), b=src.indexOf('  function renderHomeAggregates()',a);
const q=src.indexOf('  function homeMatchQueue('), qe=src.indexOf('  function homeMatchKda(',q);
assert(a>=0 && b>a && q>=0 && qe>q);
const tabValues=["solo","flex","aram","normal","all","other"];
const nodes=new Map();function node(id){if(!nodes.has(id))nodes.set(id,{text:'',children:[],dataset:id.startsWith('home-tab-')?{homeQueue:id.slice(9)}:{},hidden:false,querySelectorAll(){return tabValues.map(v=>node('home-tab-'+v))},attrs:id==='home-current-trend'?{hidden:''}:{},getAttribute(k){return this.attrs[k]??null},replaceChildren(...v){this.children=v},append(...v){this.children.push(...v)},setAttribute(k,v){this.attrs[k]=v},removeAttribute(k){delete this.attrs[k]}});return nodes.get(id)}
function element(tag,cls='',text=''){return {tag,cls,text,style:{},children:[],append(...v){this.children.push(...v)}}}
const ctx=vm.createContext({document:{createElementNS:(_ns,tag)=>({tag,attrs:{},children:[],setAttribute(k,v){this.attrs[k]=v},append(...v){this.children.push(...v)}})},$:node,element,setText:(id,v)=>node(id).text=v,
 championNameKey:x=>x.toLowerCase(),homeMatchDate:v=>v.slice(0,10),Date,Number,String,Array,Map});
vm.runInContext(`let homeMatchProfile='a',homeMatchLoading=false;
let homeQueueSelection="all"; let homeRankProfile=null,homeRankData=null,homeRankLoading=false;
let homeFullHistory=null,homeBackfill=null;
${src.slice(q,qe)}
${src.slice(a,b)}
globalThis.h={aggregateHomeMatches,homeSituation,reliableHomeTimestamp,renderHomeSituation,select(id){homeMatchProfile=id},loading(v){homeMatchLoading=v}};`,ctx);
const h=ctx.h, row=(date,queue,result='win')=>({profile_id:'a',completed:true,champion:'Ahri',kills:3,deaths:2,assists:4,result,queue_id:queue,created_at:date});
h.select(null);
assert.doesNotThrow(()=>h.renderHomeSituation(h.aggregateHomeMatches([],undefined),null,null), 'a montagem inicial deve funcionar com estados locais vazios');
h.select('a');
const rows=[row('2026-10-03T10:00:00Z',420,'loss'),row('2026-10-01T10:00:00Z',450),row('2026-10-02T10:00:00Z',420),row('2026-02-30T00:00:00Z',999),{...row('2026-10-04T00:00:00Z',420),kills:null},{...row('2026-11-01T00:00:00Z',420),profile_id:'b'}];
const data=h.aggregateHomeMatches(rows,'a'), situation=h.homeSituation(data,rows,'a');
assert.equal(data.count,4);assert.equal(data.wins,3);assert.equal(data.winRate,75);
assert.deepEqual(Array.from(situation.queues,x=>[x.label,x.count,x.percent]),[['Solo/Duo',2,50],['ARAM',1,25],['Fila 999',1,25]]);
assert.equal(situation.trend.length,3);assert.deepEqual(Array.from(situation.trend,x=>Math.round(x.percent)),[100,100,67]);
assert.equal(h.reliableHomeTimestamp('2026-02-30T00:00:00Z'),null);assert.equal(h.reliableHomeTimestamp('2026-10-01'),null);
h.renderHomeSituation(data,{id:'a',riot_id:'Conta#BR1'},{matches:rows,stored:{last_success:'2026-10-05T12:00:00Z'}});
assert.equal(node('home-current-sync').text,'Sincronização concluída');assert.equal(node('home-current-sync-body').attrs['data-state'],'success');assert.equal(node('home-current-sync-icon').attrs.href,'#i-check');assert.equal('hidden' in node('home-current-trend').attrs,false);assert.equal(node('home-current-trend').children.filter(x=>x.tag==='circle').length,1);assert(node('home-current-queues').children.every(row=>row.children[0].tag==='svg'));assert.equal(node('home-current-trend').children.filter(x=>x.tag==='path').length,4);
assert.equal(node('home-current-last').text,new Date('2026-10-04T00:00:00Z').toLocaleDateString('pt-BR'));
h.renderHomeSituation(data,{id:'a',riot_id:'Conta#BR1'},{matches:rows,stored:{last_error:'offline'}});
assert.equal(node('home-current-sync').text,'Sincronização com erro');assert.equal(node('home-current-sync-body').attrs['data-state'],'error');assert.match(node('home-current-sync-detail').text,/Riot indisponível/);assert.equal(node('home-current-queues').children.length,3);
h.renderHomeSituation(data,{id:'a',riot_id:'Conta#BR1'},{matches:rows});assert.equal(node('home-current-sync-body').attrs['data-state'],'cached');assert.equal(node('home-current-sync').text,'Dados locais disponíveis');
h.renderHomeSituation(data,{id:'a',riot_id:'Conta#BR1'},{matches:rows,sync:{running:true,profile_id:'a'}});assert.equal(node('home-current-sync').text,'Sincronização em andamento');assert.equal(node('home-current-sync-body').attrs['data-state'],'running');
const many=[420,420,450,430,440,999,998].map((queue,i)=>row(`2026-10-0${i+1}T10:00:00Z`,queue));
const manyData=h.aggregateHomeMatches(many,'a'), grouped=h.homeSituation(manyData,many,'a');
assert.equal(grouped.queues.length,4);assert.equal(grouped.queues[3].label,'Outros');assert.equal(grouped.queues.reduce((sum,x)=>sum+x.count,0),7);
assert(Math.abs(grouped.queues.reduce((sum,x)=>sum+x.percent,0)-100)<1e-9);
const one=[row('2026-10-01T10:00:00Z',420)];h.renderHomeSituation(h.aggregateHomeMatches(one,'a'),{id:'a',riot_id:'Conta#BR1'},{matches:one});
assert.equal('hidden' in node('home-current-trend').attrs,true);assert.equal(node('home-current-trend').children.filter(x=>x.tag==='circle').length,0);
const empty=h.aggregateHomeMatches([],'a');h.select(null);h.renderHomeSituation(empty,null,null);assert.equal(node('home-current-riot').text,'—');assert.equal('hidden' in node('home-current-trend').attrs,true);assert.equal(node('home-current-trend').children.filter(x=>x.tag==='circle').length,0);assert.equal(node('home-current-sync').text,'Sem dados disponíveis');assert.equal(node('home-current-sync-body').attrs['data-state'],'empty');
console.log('PASS situação atual: filas, tendência, sincronização, offline e troca');
