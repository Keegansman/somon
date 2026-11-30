'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const s=fs.readFileSync('web/app.js','utf8'), a=s.indexOf('  function aggregateHomeMatches('),b=s.indexOf('  function clearHomeMatches()',a); assert(a>=0&&b>a);
const nodes=new Map();function make(tag='',cls='',text=''){return {tag,cls,text,children:[],style:{},attrs:{},options:Array.from({length:6},()=>({hidden:false})),getAttribute(k){return this.attrs[k]??null},classList:{toggle(){}},append(...v){this.children.push(...v)},replaceChildren(...v){this.children=v},setAttribute(k,v){this.attrs[k]=v},removeAttribute(k){delete this.attrs[k]},addEventListener(){}};}
function $(id){if(!nodes.has(id)){const n=make();n.dataset=id.startsWith('home-tab-')?{homeQueue:id.slice(9)}:{};n.querySelectorAll=()=>['solo','flex','aram','normal','all','other'].map(v=>$('home-tab-'+v));nodes.set(id,n)}return nodes.get(id)}
const ctx=vm.createContext({document:{createElementNS:(_ns,tag)=>make(tag)},$,element:make,setText:(id,v)=>$(id).text=v,championNameKey:x=>x.toLowerCase(),
 championPortrait:p=>make('portrait','',p.champion),championCatalogEntry:p=>p.champion==='Ahri'?{id:103}:null,Number,String,Array,Map});
vm.runInContext(`let riotAccounts={selected_id:'p',profiles:[{id:'p'}]},homeMatchProfile='p',homeMatchData=null;
let homeMatchLoading=false;
let homeQueueSelection="all"; let homeRankProfile=null,homeRankData=null,homeRankLoading=false;
function homeMatchQueue(){return 'Fila não informada'}
function homeMatchDate(){return 'data'}
function selectedRiotProfile(a){return a?.profiles.find(p=>p.id===a.selected_id)||null}
${s.slice(a,b)}
globalThis.update=rows=>{homeMatchData={matches:rows};renderHomeAggregates()};`,ctx);
const rows=Array.from({length:3},(_,i)=>({profile_id:'p',completed:true,champion:'Ahri',result:i?'win':'loss',kills:4,deaths:2,assists:2}));
ctx.update(rows);assert.equal($('home-total').text,'3');assert.equal($('home-win-rate').text,'67%');assert.equal($('home-kda').text,'3,00');
assert.equal($('home-favorites').children.length,1);let cards=$('home-champions').children;assert.equal(cards.length,3);
let art=cards[0].children[0];let img=art.children.find(x=>x.tag==='img');assert.equal(img.src,'/assets/game/champion-portrait/103.jpg');
assert.equal(cards[1].children[0].children[0].children[0].text,'Campeão');
ctx.update([]);assert.equal($('home-total').text,'—');assert.equal($('home-favorites').children.length,0);
console.log('PASS renderização dos indicadores e retrato vertical');
