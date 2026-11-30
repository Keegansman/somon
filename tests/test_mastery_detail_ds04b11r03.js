'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8');const start=source.indexOf('  function masteryName('),end=source.indexOf('  function renderMasteryMap()',start);assert(start>=0&&end>start);
function element(tag,cls='',text=''){return {tag,cls,text,textContent:text,style:{},attrs:{},hidden:false,children:[],replacements:0,append(...x){this.children.push(...x)},replaceChildren(...x){this.children=x;this.replacements++},setAttribute(k,v){this.attrs[k]=v},getAttribute(k){return this.attrs[k]??null},addEventListener(){},set src(v){this.attrs.src=v},get src(){return this.attrs.src}}}
const detail=element('aside'),pending=[],images=[];
class FakeImage {set src(v){this.path=v;images.push(this)} decode(){return Promise.resolve()}}
const ctx=vm.createContext({$:()=>detail,element,Image:FakeImage,api:()=>new Promise((resolve,reject)=>pending.push({resolve,reject})),championCatalogEntry:p=>({id:p.champion_id,name:`Campeão ${p.champion_id}`}),homeMatchDate:()=> 'data',Date,Number,String,Math,Map,Promise});
vm.runInContext(`let masteryDetailSerial=0,masteryExplorerProfile='a',riotAccounts={};const masteryDetailAssets=new Map(),masteryDetailLocalCache=new Map(),masteryDetailRequests=new Map();function selectedRiotProfile(){return {id:'a'}} ${source.slice(start,end)} globalThis.select=masterySelect;`,ctx);
const row=id=>({champion_id:id,level:id===1?12:6,points:1000,points_to_next:null,last_played:null});
(async()=>{
 ctx.select(row(1));const old=pending.shift(),original=detail.children.slice(),view=detail._masteryView;assert.equal(detail.replacements,1);
 for(let i=2;i<=10;i++)ctx.select(row(i));assert.equal(detail.replacements,1);assert.equal(detail.children[0],original[0]);assert.equal(view.title.textContent,'Campeão 10');assert.equal(view.image.hidden,true);
 const latest=pending.pop();latest.resolve({profile_id:'a',available:true,count:10,wins:6,losses:4,deaths:10,kda:2.5});await new Promise(setImmediate);assert.equal(view.local._masteryLocal.rate.textContent,'60%');
 old.resolve({profile_id:'a',available:true,count:100,wins:100,losses:0,deaths:0,kda:null});await new Promise(setImmediate);assert.equal(view.local._masteryLocal.rate.textContent,'60%');
 const oldArt=images.find(img=>img.path.includes('portrait/1.jpg'));oldArt.onload();await new Promise(setImmediate);assert.equal(view.image.hidden,true);
 const newArt=images.find(img=>img.path.includes('portrait/10.jpg'));newArt.onload();await new Promise(setImmediate);assert.equal(view.image.src,'/assets/game/champion-portrait/10.jpg');assert.equal(view.image.hidden,false);
 const missingCrest=images.find(img=>img.path==='/assets/game/mastery-crest/6.png');missingCrest.onerror();await new Promise(setImmediate);assert.equal(view.crestImage.hidden,true);assert.equal(view.fallback.hidden,false);
 const oldRequestCount=pending.length;ctx.select(row(10));await new Promise(setImmediate);assert.equal(pending.length,oldRequestCount);assert.equal(view.local._masteryLocal.rate.textContent,'60%');assert.equal(detail.replacements,1);
 console.log('PASS ficha: dez trocas, nós persistentes, imagens atrasadas e cache local');
})().catch(error=>{console.error(error);process.exitCode=1});
