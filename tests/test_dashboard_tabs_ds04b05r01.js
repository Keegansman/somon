'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const js=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const start=js.indexOf('  function activateHomeQueue('),end=js.indexOf('  $("home-preview-toggle").addEventListener',start);assert(start>=0&&end>start);
assert.match(js,/let homeQueueSelection\s*=\s*"all"/);assert(!html.includes('id="home-queue-filter"'));
for(const value of ['all','solo','flex','normal','aram'])assert(html.includes(`data-home-queue="${value}"`));
assert(html.includes('role="tablist"'));assert(html.includes('role="tabpanel"'));assert(css.includes('overflow-x:auto;overscroll-behavior-x:contain'));
assert(css.includes('width:132px;height:132px'));assert(css.includes('object-fit:contain;grid-area:1 / 1'));assert(css.includes('@media(min-width:1401px){.home-view .dv-current-real .dv-current-grid{grid-template-columns:minmax(0,2.15fr)'));assert(css.includes('@media(max-width:1180px)'));assert(css.includes('width:108px;height:108px'));assert(css.includes('width:96px;height:96px'));assert(css.includes('clip-path:none;border:0;background:transparent'));
function session(){
 const tabs=['all','solo','flex','normal','aram'].map(value=>({dataset:{homeQueue:value},hidden:value==='other',focused:false,focus(){this.focused=true}}));const handlers={};let calls=0;
 const list={addEventListener(name,fn){handlers[name]=fn},querySelectorAll(){return tabs},contains(tab){return tabs.includes(tab)}};
 const context=vm.createContext({$:id=>id==='home-queue-tabs'?list:tabs.find(t=>'home-tab-'+t.dataset.homeQueue===id),renderHomeMatches:()=>calls++,loadHomeRank:()=>{},selectedRiotProfile:()=>null,riotAccounts:{},homeMatchProfile:'fixture-none',Array});
 vm.runInContext(`let homeQueueSelection="all";\n${js.slice(start,end)}\nglobalThis.read=()=>homeQueueSelection;`,context);
 return {context,tabs,handlers,get calls(){return calls}};
}
let x=session();assert.equal(x.context.read(),'all');
let prevented=false;x.handlers.keydown({key:'ArrowRight',preventDefault(){prevented=true}});assert(prevented);assert.equal(x.context.read(),'solo');assert(x.tabs[1].focused);
x.handlers.keydown({key:'End',preventDefault(){}});assert.equal(x.context.read(),'aram');
x.handlers.keydown({key:'Home',preventDefault(){}});assert.equal(x.context.read(),'all');
x.handlers.keydown({key:'ArrowLeft',preventDefault(){}});assert.equal(x.context.read(),'aram');
x.handlers.click({target:{closest(){return x.tabs[2]}}});assert.equal(x.context.read(),'flex');
assert.equal(x.context.read(),'flex');assert.equal(session().context.read(),'all');
assert.equal(x.calls,5);
console.log('PASS seletor global: Geral por padrão, cinco modos, renderização local, sessão, reinício e teclado');
