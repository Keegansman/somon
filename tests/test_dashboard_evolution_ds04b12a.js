'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8'),start=src.indexOf('  function renderHomeEvolution()'),end=src.indexOf('  function changeHomeBackfill()',start);assert(start>=0&&end>start);
const nodes=new Map(),pending=[];
function node(id){if(!nodes.has(id))nodes.set(id,{children:[],textContent:'',attrs:{},style:{},querySelector(){return node(id+'-fill')},hidden:false,replaceChildren(...x){this.children=x},append(...x){this.children.push(...x)},setAttribute(k,v){this.attrs[k]=v}});return nodes.get(id)}
function element(tag,cls){return {tag,cls,attrs:{},setAttribute(k,v){this.attrs[k]=v}}}
const ctx=vm.createContext({$:node,element,setText:(id,v)=>node(id).textContent=v,homeMatchDate:v=>v.slice(0,10),api:path=>new Promise((resolve,reject)=>pending.push({path,resolve,reject})),Number,String,Array});
vm.runInContext(`let evolutionSerial=0,evolutionQueue='all',evolutionPeriod=10,evolutionData=null,evolutionProfile=null,evolutionKey='',evolutionLoading=false,homeMatchProfile='a',homeFullHistory={profile_id:'a',stored_count:5},riotAccounts={selected_id:'a'};function selectedRiotProfile(x){return {id:x.selected_id}} ${src.slice(start,end)} globalThis.h={loadHomeEvolution,filter(q,p){evolutionQueue=q;evolutionPeriod=p},select(id){riotAccounts.selected_id=id;homeMatchProfile=id;evolutionSerial++;evolutionData=null},data(){return evolutionData}};`,ctx);
const data={profile_id:'a',current:{count:2,wins:1,losses:1,win_rate:50,kda_available:true,deaths:1,kda:3},previous:null,trend:[100,50],results:[{result:'win',created_at:'2026-01-01'},{result:'loss',created_at:'2026-01-02'}],streak:{result:'loss',count:1},longest:{result:'win',count:3},analyzed_for_streak:2,undated_excluded:1};
(async()=>{
 ctx.h.loadHomeEvolution();const old=pending.shift();ctx.h.filter('solo',20);ctx.h.loadHomeEvolution(true);const latest=pending.shift();assert.match(latest.path,/queue=solo&period=20/);
 latest.resolve(data);await new Promise(setImmediate);assert.equal(node('evolution-win').textContent,'50%');assert.equal(node('evolution-kda').textContent,'3,00');assert.equal(node('evolution-segments').children.length,2);assert.match(node('evolution-status').title,/sem data/);
 old.resolve({...data,current:{...data.current,win_rate:100}});await new Promise(setImmediate);assert.equal(node('evolution-win').textContent,'50%');
 ctx.h.loadHomeEvolution(true);const delayed=pending.shift();ctx.h.select('b');delayed.resolve(data);await new Promise(setImmediate);assert.equal(ctx.h.data(),null);
 console.log('PASS evolução: filtros, estados e respostas atrasadas');
})().catch(e=>{console.error(e);process.exitCode=1});
