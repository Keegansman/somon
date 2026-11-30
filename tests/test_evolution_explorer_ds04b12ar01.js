'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),start=source.indexOf('  function closeEvolutionExplorer()'),end=source.indexOf('  function renderHomeEvolution()',start);assert(start>=0&&end>start);
const nodes=new Map(),pending=[];
function element(tag,cls='',text=''){return {tag,cls,text,textContent:text,style:{},attrs:{},children:[],handlers:{},hidden:false,open:false,value:'',append(...x){this.children.push(...x)},replaceChildren(...x){this.children=x},setAttribute(k,v){this.attrs[k]=v},addEventListener(k,v){this.handlers[k]=v},showModal(){this.open=true},close(){this.open=false},focus(){}}}
function $(id){if(!nodes.has(id))nodes.set(id,element('div'));return nodes.get(id)}
const ctx=vm.createContext({$,element,document:{createElementNS:(_ns,tag)=>element(tag)},setText:(id,v)=>$(id).textContent=v,api:path=>new Promise((resolve,reject)=>pending.push({path,resolve,reject})),selectedRiotProfile:()=>({id:'a'}),homeMatchDate:s=>s.slice(0,10),homeMatchQueue:()=> 'Fila',championPortrait:()=>element('img'),roleNames:{MIDDLE:'Meio'},URLSearchParams,Date,Number,String,Array,Object,Math});
vm.runInContext(`let evoExplorerSerial=0,evoResultSerial=0,evoExplorerProfile=null,evoExplorerData=null,evoExplorerTab='overview',evoChartLimit=50,riotAccounts={},evolutionQueue='solo',evolutionPeriod=20;${source.slice(start,end)} globalThis.h={openEvolutionExplorer,closeEvolutionExplorer,evolutionExplorerTab,loadEvolutionExplorer};`,ctx);
const summary={count:5,wins:3,losses:2,win_rate:60,kda_available:true,deaths:5,kda:3};
const data={profile_id:'a',current:summary,previous:null,current_breakdown:{champions:[{name:'Ahri',...summary}],roles:{MIDDLE:5}},previous_breakdown:null,streak:{current:{count:1,result:'win'},longest:{count:3,result:'win'}},charts:[{date:'2026-01-01',result:'win',champion:'Ahri',queue_id:420,kda:3,zero_deaths:false,moving:60,window_wins:3}],charts_truncated:false,undated_excluded:0,oldest:'2026-01-01',latest:'2026-01-01'};
(async()=>{
 ctx.h.openEvolutionExplorer();assert(nodeOpen());assert.match(pending[0].path,/queue=solo&sample=20/);
 const first=pending.shift();ctx.h.loadEvolutionExplorer();const second=pending.shift();second.resolve(data);await new Promise(setImmediate);
 assert.equal($('evo-overview').children.length>0,true);assert.equal($('evo-charts').children.length,3);const retained=$('evo-overview').children[0];
 ctx.h.evolutionExplorerTab('charts');assert.equal($('evo-overview').hidden,true);assert.equal($('evo-charts').hidden,false);assert.equal($('evo-overview').children[0],retained);
 first.resolve({...data,current:{...summary,wins:0}});await new Promise(setImmediate);assert.equal($('evo-overview').children[0],retained);
 ctx.h.closeEvolutionExplorer();assert.equal(nodeOpen(),false);console.log('PASS explorador: abertura, filtros, guias montadas e respostas atrasadas');
})().catch(e=>{console.error(e);process.exitCode=1});
function nodeOpen(){return $('evolution-explorer').open}

