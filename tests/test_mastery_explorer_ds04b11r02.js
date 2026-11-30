'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8');
const start=src.indexOf('  function packMasteries('),end=src.indexOf('  function closeMasteryExplorer()',start);assert(start>=0&&end>start);
const ctx=vm.createContext({Math,Map});vm.runInContext(`${src.slice(start,end)} globalThis.pack=packMasteries;`,ctx);
for(const n of [0,1,3,180,500]){
 const rows=Array.from({length:n},(_,i)=>({champion_id:i+1,points:i===0?10000000:Math.max(0,1000000-i*5000)}));
 const startTime=Date.now(),packed=ctx.pack(rows);assert.equal(packed.length,n);assert(Date.now()-startTime<5000,'empacotamento deve ser limitado');
 for(let i=0;i<packed.length;i++)for(let j=0;j<i;j++){
  const a=packed[i],b=packed[j],dist=Math.hypot(a.x-b.x,a.y-b.y);assert(dist+1e-6>=a.r+b.r+2,'bolhas não podem se sobrepor');
 }
 if(n>1)assert(packed[0].r>packed[1].r);
}
const html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
assert(html.includes('role="tablist"'));assert(html.includes('mastery-search'));assert(css.includes('@media(max-width:700px)'));
const from=src.indexOf('  function masteryName('),to=src.indexOf('  function selectMasteryTab(',from);assert(from>=0&&to>from);
const nodes=new Map(),requests=[];
function node(id){if(!nodes.has(id))nodes.set(id,{children:[],value:id==='mastery-sort'?'points':'',textContent:'',replaceChildren(...v){this.children=v},append(...v){this.children.push(...v)}});return nodes.get(id)}
function element(tag,cls='',text=''){return {tag,cls,text,textContent:text,style:{},attrs:{},children:[],handlers:{},append(...v){this.children.push(...v)},replaceChildren(...v){this.children=v},setAttribute(k,v){this.attrs[k]=v},getAttribute(k){return this.attrs[k]||null},addEventListener(k,v){this.handlers[k]=v}}}
const ui=vm.createContext({$:node,element,Image:class{set src(v){}},api:path=>new Promise(resolve=>requests.push({path,resolve})),championPortrait:()=>element('img'),championNameKey:name=>name.toLowerCase().replace(/[^a-z0-9]/g,''),championCatalogEntry:p=>({name:({1:'Ahri',2:'Jinx',3:'Yasuo'})[p.champion_id],id:p.champion_id}),homeMatchDate:()=>'',Date,Number,String,Array,Map,Promise});
vm.runInContext(`let masteryExplorerRows=[{champion_id:1,points:100,level:8},{champion_id:2,points:500,level:2},{champion_id:3,points:200,level:9}],masteryExplorerProfile='a',masteryDetailSerial=0,riotAccounts={selected_id:'a'};const masteryDetailAssets=new Map(),masteryDetailLocalCache=new Map(),masteryDetailRequests=new Map();
function selectedRiotProfile(a){return {id:a.selected_id}}
${src.slice(from,to)}
globalThis.h={renderMasteryList,masterySelect,masteryCrestTier,masteryPointsProgress,renderMasteryLocal,selectProfile(id){masteryExplorerProfile=id;riotAccounts.selected_id=id}};`,ui);
for(let level=1;level<=10;level++)assert.equal(ui.h.masteryCrestTier(level),level);
assert.equal(ui.h.masteryCrestTier(0),0);assert.equal(ui.h.masteryCrestTier(45),10);
assert.equal(ui.h.masteryPointsProgress({points_since:50,points_to_next:50}),50);assert.equal(ui.h.masteryPointsProgress({points_to_next:50}),null);
const visual=element('div');ui.h.renderMasteryLocal(visual,{available:true,count:10,wins:6,losses:4,deaths:10,kda:2.5});assert.equal(visual._masteryLocal.rate.textContent,'60%');
ui.h.renderMasteryLocal(visual,{available:true,count:0});assert.match(visual._masteryLocal.message.textContent,/Nenhuma partida/);
ui.h.renderMasteryList();assert.equal(node('mastery-list').children[0].children[1].text,'Jinx');
node('mastery-sort').value='level';ui.h.renderMasteryList();assert.equal(node('mastery-list').children[0].children[1].text,'Yasuo');
node('mastery-sort').value='name';node('mastery-search').value='ah';ui.h.renderMasteryList();assert.equal(node('mastery-list').children.length,1);assert.equal(node('mastery-list').children[0].children[1].text,'Ahri');
node('mastery-list').children[0].handlers.click();assert.match(requests[0].path,/champion_id=1/);
const local=node('mastery-detail').children.at(-1);ui.h.selectProfile('b');requests[0].resolve({profile_id:'a',available:true,count:100,wins:60,losses:40,kda:3,deaths:10});
setImmediate(()=>{assert.notEqual(local.textContent,'Histórico local: 100 partidas válidas · 60V / 40D · KDA 3,00. Não é o total da carreira.');console.log('PASS mapa: tamanhos, busca, ordenação e resposta antiga');});
