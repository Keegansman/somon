'use strict';
// Integração isolada: catálogo real; nenhuma chamada ao servidor/dados pessoais.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const {execFileSync} = require('node:child_process');
const source = fs.readFileSync('web/app.js','utf8');
const fixtures = JSON.parse(execFileSync('runtime/python.exe',['-c',
  "import json;from offmeta_builds import catalog;from aram_fun_builds import catalog as fun;from aram_builds_catalog import editorial;rows=catalog();print(json.dumps({'offmeta':rows+fun(rows),'main':editorial()}))"],
  {encoding:'utf8',env:{...process.env,PYTHONIOENCODING:'utf-8'}}));
const fn = name => {
  const start = source.search(new RegExp(`^  (?:async )?function ${name}\\(`,'m'));
  assert(start >= 0,name);
  const tail = source.slice(start + 1);
  const end = tail.search(/^  (?:async )?function /m);
  return source.slice(start,end < 0 ? source.length : start + 1 + end);
};

class Node {
  constructor(tag='div',className='',text='') {
    Object.assign(this,{tag,className,textContent:text,children:[],dataset:{},attributes:{},events:{},hidden:false,disabled:false,value:''});
  }
  append(...nodes) {
    for (const n of nodes) {
      if (n.parent) n.parent.children = n.parent.children.filter(x => x !== n);
      n.parent = this; this.children.push(n);
    }
  }
  replaceChildren(...nodes) { for(const n of this.children)n.parent=null;this.children=[];this.append(...nodes); }
  setAttribute(key,value) {this.attributes[key]=value;}
  getAttribute(key) {return this.attributes[key];}
  addEventListener(key,handler) {this.events[key]=handler;}
  focus() {this.focused=true;}
  scrollIntoView() {}
  querySelectorAll(selector) {
    const match = (node,part) => part.startsWith('#') ? node.id === part.slice(1) :
      part.startsWith('.') ? node.className.split(' ').includes(part.slice(1)) : node.tag === part;
    const parts=selector.split('>').map(s=>s.trim()),result=[];
    const walk=node=>{for(const child of node.children){if(match(child,parts.at(-1)) && (parts.length===1 || match(node,parts[0])))result.push(child);walk(child);}};
    walk(this);return result;
  }
  querySelector(selector) {return this.querySelectorAll(selector)[0] || null;}
}
const element=(...args)=>new Node(...args),panel=element('section'),body=element('div');
panel.append(body);
const fields={};
for (const id of ['preparation-quick-build','preparation-champion','preparation-role','preparation-preview','preparation-search-status']) {
  fields[id]=id==='preparation-quick-build' ? panel : element();
}
const tools=element();
for(const id of ['offmeta-copy','offmeta-import-toggle','offmeta-import-box','offmeta-json','offmeta-import','offmeta-status']) {
  const node=element(id==='offmeta-status' ? 'p' : 'button');node.id=id;tools.append(node);
}
tools.querySelector('#offmeta-import-box').hidden=true;
const calls=[];
let respond = async path => path==='/api/offmeta-builds' ? {builds:fixtures.offmeta} :
  path==='/api/offmeta-builds/runes' ? {preview:{id:'preview-safe',rune_pages:[]}} : {message:'Ativada',builds:[]};
const context=vm.createContext({assert,fixtures,element,fields,panel,body,tools,calls,console,
  $:id=>fields[id],api:async(path,request)=>{calls.push({path,request});return respond(path,request);},
  gameIcon:()=>element('span','game-icon'),quickItemName:id=>`Item ${id}`,
  window:{confirm:()=>true,prompt:()=>{}},navigator:{clipboard:{writeText:async()=>{}}},
  toast:()=>{},refreshState:async()=>{},refreshPreparationControls:()=>{},renderAramBench:()=>{},
  setText:(id,value)=>{fields[id].textContent=value;},setPreparationFollowing:()=>{},renderPreparationPreview:()=>{},loadRuneEditor:async()=>{},
});
const functions = ['indexQuickBuilds','quickBuildOptions','quickBuildContext','quickBuildEditKey','quickEquipmentButton',
  'loadLocalBuildRunes','selectEditorialPurchasePlan','createChampionLoadoutActions','paintChampionLoadoutActions'];
const block=source.slice(source.indexOf('  let offmetaRows = []'),source.indexOf('  function preparationSessionRole('));
vm.runInContext(`
let connected=true,stopped=false,preparationApplying=false,preparationPlanning=false,currentView='builds';
let state={app:{mode:'live',paused:false}},mode='ARAM',chaos='NORMAL';
let preparationPreview,preparationRuneIndex,preparationApplyBlocked,editorialView;
const preparationRuneDrafts=new Map(),preparationItemDrafts=new Map(),preparationApplied=new Set();
const preparationBuildVariants=new Map(),preparationBuildPreferences=new Map(),preparationBuildEdits=new Map(),publishedPreparationBuilds=new Map();
const quickBuildViews=new WeakMap(),d07TabRoles=['TOP','JUNGLE','MID','ADC','SUPPORT'];
const d07RoleLabels={TOP:'Topo',JUNGLE:'Selva',MID:'Meio',ADC:'Atirador',SUPPORT:'Suporte',ARAM:'ARAM'};
const quickBuildCatalog={byChampion:new Map(),rune_names:{}};
const currentAramVariant=()=>chaos,publishedPreparationBuild=()=>null;
const preparationMode=()=>mode,setPreparationMode=value=>{mode=value;};
const preparationCatalog=[{id:498,name:'Xayah'}];
const preparationSelection=()=>({champion_id:498,role:'ARAM'});
${functions.map(fn).join('\n')}
${block}
const view={subject:{id:498,mode:'ARAM',role:'ARAM',self:true,preparation:true,demo:false},actions:{},allyEdits:new Map(),shell:{offmetaTools:tools,loadoutHost:element('div')}};
quickBuildViews.set(panel,view);
function renderQuickBuild(panel,subject,actions){
  const choices=quickBuildOptions(subject,view);
  view.selected=choices.build;
  body.replaceChildren();renderPreparationBuildChoices(panel,body,view,choices);
}
function seed(){
  const builds=fixtures.main;
  quickBuildCatalog.byChampion=indexQuickBuilds(builds);
  offmetaRows=[];offmetaLoaded=false;offmetaError='';offmetaMessage='';
}
bindOffmetaControls(tools);
`,context);

(async()=>{
  vm.runInContext('seed()',context);
  // Late response enriches the selector without discarding the selected main variant.
  vm.runInContext(`preparationBuildVariants.set(quickBuildContext(498,'ARAM','ARAM',false),'aram-main-498-2')`,context);
  await vm.runInContext('loadOffmeta()',context);
  assert.equal(vm.runInContext('view.selected.id',context),'aram-main-498-2');
  const extras=fixtures.offmeta.filter(row=>row.champion_id===498&&row.mode==='ARAM');
  assert.equal(body.querySelectorAll('.preparation-variant-options > button').length,3+extras.length);
  assert.equal(new Set(body.querySelectorAll('.preparation-variant-options > button').map(n=>n.dataset.buildId)).size,3+extras.length);
  const pick=body.querySelectorAll('button').find(n=>n.dataset.buildId===extras[0].id);
  await pick.events.click();
  assert.equal(vm.runInContext('view.selected.offmeta_id',context),extras[0].id);
  assert.deepEqual(JSON.parse(vm.runInContext('JSON.stringify(view.selected.items.core)',context)),extras[0].build.core_ids);
  // Every existing catalog row can enter the rich renderer without altering source data.
  assert.equal(vm.runInContext(`fixtures.offmeta.every(row=>{
    const clone=JSON.stringify(row),build=offmetaQuickBuild(row);
    return JSON.stringify(row)===clone && build===offmetaQuickBuild(row) && build.runes.length===9 &&
      JSON.stringify(build.items.core)===JSON.stringify(row.build.core_ids);
  })`,context),true);
  calls.length=0;
  await vm.runInContext('selectEditorialPurchasePlan(view.selected,element("button"))',context);
  assert.equal(calls[0].path,'/api/preparation/plan');
  assert.deepEqual(JSON.parse(JSON.stringify(calls[0].request.body)),{offmeta_build_id:extras[0].id});
  calls.length=0;
  await vm.runInContext('loadLocalBuildRunes(view.selected,element("button"))',context);
  assert.deepEqual(calls.map(c=>c.path),['/api/offmeta-builds/runes'],'only preview, never automatic client application');
  calls.length=0;
  vm.runInContext("chaos='CAOS'",context);
  await vm.runInContext('loadLocalBuildRunes(view.selected,element("button"))',context);
  assert.equal(calls.length,0,'ARAM Caos blocks rune loading');
  const imported={...extras[0],id:'imported-test',source:'imported',runes:null,name:'Importada sem runas'};
  context.imported=imported;
  respond=async(path,request)=> path.endsWith('/import') ? {builds:[imported]} : {message:'ok'};
  tools.querySelector('#offmeta-json').value='{}';
  await tools.querySelector('#offmeta-import').events.click();
  assert.equal(vm.runInContext('view.selected.id',context),'imported-test');
  vm.runInContext('createChampionLoadoutActions(panel,body,view,view.selected);paintChampionLoadoutActions(view)',context);
  assert.equal(vm.runInContext('view.loadoutActions.runes.hidden',context),true);
  vm.runInContext("chaos='NORMAL';paintChampionLoadoutActions(view)",context);
  assert.equal(vm.runInContext('view.loadoutActions.runes.disabled',context),true);
  assert.equal(vm.runInContext('view.selected.runes.length',context),0);
  await vm.runInContext('deleteOffmetaBuild(view.selected)',context);
  assert.equal(vm.runInContext('offmetaRows.some(r=>r.id==="imported-test")',context),false);
  assert.notEqual(vm.runInContext('view.selected.id',context),'imported-test');
  // An alternative Rift role is included without mixing champions or modes.
  vm.runInContext(`view.subject={...view.subject,id:64,mode:'RIFT',role:'JUNGLE'};mode='RIFT'`,context);
  const rift=vm.runInContext("offmetaBuildOptions(64,'RIFT')",context);
  assert(rift.length>0);
  assert(rift.every(r=>r.champion_id===64&&r.mode==='RIFT'));
  calls.length=0;
  await vm.runInContext("loadLocalBuildRunes(offmetaBuildOptions(64,'RIFT')[0],element('button'))",context);
  assert.deepEqual(calls.map(c=>c.path),['/api/offmeta-builds/runes'],'cached Caos setting must not block Rift runes');
  assert(!source.includes('["offmeta", "Off-Meta", [offmeta]]'),'no separate Off-Meta tab');
  console.log(`OK: ${fixtures.offmeta.length} existing Off-Meta rows; unified choices; late load; selection; activation; safe rune preview; Caos; import/delete; rune-less imports; mode/champion isolation.`);
})().catch(error=>{console.error(error);process.exitCode=1;});
