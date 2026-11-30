'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8');
const css=fs.readFileSync('web/style.css','utf8');
assert.match(css,/grid-template-columns:minmax\(0,33%\) minmax\(0,1fr\)/);
assert.match(css,/object-fit:cover;object-position:50% 16%/);
assert.match(css,/@media\(max-width:1000px\).*dv-mastery-grid/);
assert.match(css,/@media\(max-width:650px\).*dv-mastery-grid/);
assert.match(css,/@media\(prefers-reduced-motion:reduce\).*dv-mastery-card\{transition:none\}/);
const start=src.indexOf('  function selectedRiotProfile(accounts)'),end=src.indexOf('  function renderHomeDashboard()',start);assert(start>=0&&end>start);
const nodes=new Map(),pending=[];
function node(id){if(!nodes.has(id))nodes.set(id,{children:[],textContent:'',replaceChildren(...x){this.children=x},append(...x){this.children.push(...x)}});return nodes.get(id)}
function element(tag,cls='',text=''){return {tag,cls,text,attrs:{},children:[],append(...x){this.children.push(...x)},setAttribute(k,v){this.attrs[k]=v},addEventListener(){}}}
const context=vm.createContext({$:node,element,setText:(id,v)=>{node(id).textContent=v},api:()=>new Promise((resolve,reject)=>pending.push({resolve,reject})),setTimeout:()=>1,clearTimeout(){},Date,Number,Array});
vm.runInContext(`let riotAccounts=null,homeMasterySerial=0,homeMasteryTimer=null,homeMasteryProfile=null,homeMasteryData=null;
function championCatalogEntry(p){return {id:p.champion_id,name:'Campeão '+p.champion_id}} function homeMatchDate(){return 'data'}
${src.slice(start,end)}
globalThis.h={loadHomeMastery,select(id){riotAccounts={selected_id:id,profiles:[{id}]}},state(){return homeMasteryData}};`,context);
const {h}=context;
(async()=>{
 h.select('a');h.loadHomeMastery();const old=pending.shift();h.select('b');h.loadHomeMastery();const current=pending.shift();
 current.resolve({profile_id:'b',state:'ready',has_cache:true,entries:[{champion_id:1,level:8,points:1000,points_to_next:null,last_played:null}]});await new Promise(setImmediate);
 assert.equal(node('home-mastery-cards').children.length,1);assert.match(node('home-mastery-status').textContent,/Riot oficial/);
 const card=node('home-mastery-cards').children[0],art=card.children[0],metrics=card.children[3];
 assert.equal(art.cls,'dv-mastery-art');assert.match(art.children[0].src,/champion-portrait\/1\.jpg$/);
 assert.equal(card.attrs['data-mastery-position'],'1');assert.equal(card.children[1].text,'#1');
 assert.equal(metrics.children[0].text,'Campeão 1');assert.equal(card.children[2].attrs['aria-label'],'Nível de maestria 8');
 assert.equal(card.children[2].children[0].children[0].text,'NV');assert.equal(card.children[2].children[0].children[1].text,'8');
 assert.match(metrics.children[1].text,/1[.\s]000 pontos/);assert.equal(metrics.children.length,4);
 assert.equal(metrics.children[2].children[1].children[0].text,'Progresso indisponível');
 assert.equal(metrics.children[3].text,'Última partida indisponível');
 old.resolve({profile_id:'a',state:'ready',has_cache:true,entries:[{champion_id:99,level:9,points:9999}]});await new Promise(setImmediate);
 assert.equal(h.state().entries[0].champion_id,1);
 h.loadHomeMastery();pending.shift().resolve({profile_id:'b',state:'ready',has_cache:true,entries:[{champion_id:2,level:45,points:9000,points_to_next:500,last_played:1700000000000}]});await new Promise(setImmediate);
 const full=node('home-mastery-cards').children[0].children[3];assert.equal(node('home-mastery-cards').children[0].children[2].attrs['aria-label'],'Nível de maestria 45');
 assert.equal(full.children[2].children[1].children[0].text,'Faltam 500 pts');assert.equal(full.children[2].children[1].children[1].text,'Nv. 46');
 assert.equal(full.children[2].children[0].attrs['aria-hidden'],'true');assert.match(full.children[3].text,/Última partida/);
 h.loadHomeMastery();pending.shift().reject(Error('offline'));await new Promise(setImmediate);
 assert.equal(h.state().entries[0].champion_id,2);assert.match(node('home-mastery-status').textContent,/Riot indisponível/);
 console.log('PASS maestria: cache offline e rejeição de resposta antiga');
})().catch(error=>{console.error(error);process.exitCode=1});
