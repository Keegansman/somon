'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8');
const start=src.indexOf('  function openMasteryExplorer()'),end=src.indexOf('  function renderHomeMastery()',start);assert(start>=0&&end>start);
const nodes=new Map(),pending=[];
function node(id){if(!nodes.has(id))nodes.set(id,{open:false,textContent:'',children:[],showModal(){this.open=true},close(){this.open=false},focus(){this.focused=true},replaceChildren(...x){this.children=x}});return nodes.get(id)}
const ctx=vm.createContext({$:node,element:(tag,cls,text)=>({tag,cls,text}),setText:(id,text)=>node(id).textContent=text,api:path=>new Promise((resolve,reject)=>pending.push({path,resolve,reject})),setTimeout:()=>1,clearTimeout(){}});
vm.runInContext(`let currentView='home',riotAccounts={selected_id:'a'},masteryExplorerSerial=0,masteryExplorerProfile=null,masteryExplorerRows=[],masteryExplorerTimer=null,homeMasteryData=null,homeMasteryProfile=null,mapCalls=0,listCalls=0;
function selectedRiotProfile(a){return a.selected_id?{id:a.selected_id}:null} function closeMasteryExplorer(){masteryExplorerSerial++;masteryExplorerProfile=null;if($('mastery-explorer').open)$('mastery-explorer').close()} function selectMasteryTab(){} function renderMasteryMap(){mapCalls++} function renderMasteryList(){listCalls++} function renderHomeMastery(){}
${src.slice(start,end)}
globalThis.h={openMasteryExplorer,closeMasteryExplorer,view(v){currentView=v},select(id){riotAccounts.selected_id=id;masteryExplorerSerial++},state(){return {masteryExplorerRows,mapCalls,listCalls}}};`,ctx);
const {h}=ctx;
(async()=>{
 h.openMasteryExplorer();assert(node('mastery-explorer').open);assert.equal(pending[0].path,'/api/riot/mastery?all=1');
 h.openMasteryExplorer();assert.equal(pending.length,1,'um modal aberto não inicia outra consulta');
 pending.shift().resolve({profile_id:'a',complete:true,state:'ready',entries:[{champion_id:1}]});await new Promise(setImmediate);
 assert.equal(h.state().mapCalls,1);assert.equal(h.state().listCalls,1);h.closeMasteryExplorer();assert(!node('mastery-explorer').open);
 h.view('riot-profile');h.openMasteryExplorer();assert(node('mastery-explorer').open);assert.equal(pending[0].path,'/api/riot/mastery?all=1');
 const old=pending.shift();h.select('b');h.closeMasteryExplorer();old.resolve({profile_id:'a',complete:true,state:'ready',entries:[{champion_id:99}]});await new Promise(setImmediate);
 assert.equal(h.state().mapCalls,1,'resposta da conta anterior é descartada');
 h.select(null);h.openMasteryExplorer();assert.equal(node('riot-mastery-status').textContent,'Selecione um perfil Riot.');
 assert(src.includes('$("home-mastery-open").addEventListener("click",openMasteryExplorer)'));
 assert(src.includes('$("riot-mastery-open").addEventListener("click",openMasteryExplorer)'));
 console.log('PASS dois acessos, modal compartilhado, retorno e troca de perfil');
})().catch(error=>{console.error(error);process.exitCode=1});
