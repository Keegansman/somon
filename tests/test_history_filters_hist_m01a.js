'use strict';
// Dados inteiramente simulados para testar os filtros sem abrir a interface.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),start=source.indexOf('  function renderOfficialHistory()'),end=source.indexOf('  async function loadOfficialHistory()',start);
assert(start>=0 && end>start);
const nodes=new Map();
function node(tag='div',text='') {return {tag,text,value:'',dataset:{},children:[],hidden:false,disabled:false,handlers:{},
 setAttribute(name,value){this[name]=value},scrollIntoView(){},
 get firstChild(){return this.children[0]},get options(){return this.children},
 replaceChildren(...v){this.children=[];this.append(...v)},append(...v){for(const child of v){child.parent=this;this.children.push(child)}},
 addEventListener(name,fn){this.handlers[name]=fn},remove(){if(this.parent)this.parent.children=this.parent.children.filter(c=>c!==this)}}}
function $(id){if(!nodes.has(id))nodes.set(id,node());return nodes.get(id)}
function element(tag,cls='',text=''){return node(tag,text)}
function setText(id,value){$(id).text=value}
for(const [id,value] of [['official-limit','20'],['official-mode','all'],['official-year',''],['official-season',''],['official-champion','']]) $(id).value=value;
const rows=Array.from({length:25},(_,i)=>({champion:i%2?'Annie':'Garen',game_mode:i%2?'ARAM':'RIFT',result:i%2?'win':'loss',
 created_at:`2026-08-${String(i+1).padStart(2,'0')}T15:00:00Z`,season:'2026.3',kills:3,deaths:2,assists:5,source:'lcu',match_id:`BR1_${i+1}`,
 item_slots:i===24?[1001,0,null,null,null,null]:null})).reverse();
let detailRequests=0;
const refreshOfficialHistoryCache=()=>{};
const ctx=vm.createContext({$,element,setText,Date,Number,String,Array,Object,JSON,Map,Set,
 window:{matchMedia:()=>({matches:true})},animateOfficialHistoryCard(){},refreshOfficialHistoryCache,createOfficialMatchKit(){let read=false;return {open(){if(!read){read=true;detailRequests++}},close(){},refresh(){}}},loadHomeItemNames(){},officialHistoryMatchHeader(header){header.append(element('span'))},
 selectedRiotProfile:()=>({id:"teste"}),riotAccounts:{},
 championCatalogEntry:({champion})=>champion?{id:1,name:champion}:null,
 homeMatchQueue:r=>r.game_mode,homeMatchDate:r=>r||'Data indisponível',homeMatchKda:()=> '4 KDA',homeMatchDuration:()=> '30:00',
 api:()=>{detailRequests++;return Promise.resolve({profile_id:'teste',details:{}})},
 officialHistory:{profile_id:'teste',matches:rows,sync:{},lcu_sync:{message:'Simulado'}}});
const progressStart=source.indexOf('  function officialSyncMessage('),progressEnd=source.indexOf('  function homeMatchKda(',progressStart);
vm.runInContext(source.slice(progressStart,progressEnd)+source.slice(start,end)+'\nglobalThis.render=renderOfficialHistory;',ctx);
ctx.render();assert.equal($('official-history-list').children.length,20);assert.match($('official-history-summary').text,/20 partidas/);
assert.equal(detailRequests,0);const firstCard=$('official-history-list').children[0];
firstCard.open=true;firstCard.handlers.toggle();firstCard.handlers.toggle();assert.equal(detailRequests,1);
$('official-limit').value='all';ctx.render();assert.equal($('official-history-list').children.length,21);
const first=$('official-history-list').children[0];$('official-history-list').children[20].handlers.click();
assert.equal($('official-history-list').children.length,25);assert.equal($('official-history-list').children[0],first);
ctx.render();assert.equal($('official-history-list').children[0],first);
$('official-limit').value='all';$('official-mode').value='ARAM';ctx.render();assert.equal($('official-history-list').children.length,12);
$('official-champion').value='Garen';ctx.render();assert.equal($('official-history-list').children.length,1);assert.match($('official-history-summary').text,/0 partidas/);
$('official-champion').value='Annie';$('official-season').value='unknown';ctx.render();assert.match($('official-history-summary').text,/0 partidas/);
$('official-season').value='2026.3';ctx.render();assert.match($('official-history-summary').text,/12 partidas/);
const large=Array.from({length:1000},(_,i)=>({...rows[0],match_id:`BR1_${i+100}`,champion:'Teste'}));
ctx.officialHistory.matches=large;$('official-mode').value='all';$('official-champion').value='';$('official-season').value='';$('official-limit').value='all';
const before=process.hrtime.bigint();ctx.render();const elapsed=Number(process.hrtime.bigint()-before)/1e6;
assert.equal($('official-history-list').children.length,21);console.log(`Medição simulada: 1000 registros, 20 cartões iniciais em ${elapsed.toFixed(2)} ms`);
ctx.officialHistory.sync={profile_id:'teste',running:true,examined:205,current_year:2024};ctx.render();
assert.equal($('official-history-status').textContent,'Sincronizando com a Riot API: 205 partidas analisadas (ano 2024)…');
ctx.officialHistory.sync={profile_id:'teste',running:false,state:'complete',stored_count:1000};ctx.render();
assert.equal($('official-history-status').textContent,'Sincronização concluída: 1000 partidas armazenadas localmente.');
console.log('PASS filtros de histórico: 20, todas, modo, campeão, temporada e métricas simuladas');
