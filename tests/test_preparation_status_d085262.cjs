'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/app.js', 'utf8');
const nodes = new Map(), requests = [];
const $ = id => {
  if (!nodes.has(id)) nodes.set(id, {hidden:true, dataset:{}, attrs:{}, textContent:'',
    setAttribute(key, value) { this.attrs[key]=value; }});
  return nodes.get(id);
};
const selected = {champion_id:64, role:'JUNGLE', mode:'RIFT'};
const ctx = vm.createContext({
  $, AbortController, connected:true, stopped:false, preparationApplying:false, preparationSearching:false,
  preparationCatalog:[{id:64}], preparationPreview:null, preparationSearchSerial:0, preparationClientRequest:0,
  preparationSearchController:null, preparationRuneDrafts:new Map(), preparationItemDrafts:new Map(),
  preparationApplied:new Set(), preparationApplyBlocked:false, preparationRuneIndex:0,
  preparationAlternativeAttempt:'', preparationMode:()=> 'RIFT', preparationSelection:()=>selected,
  refreshPreparationControls(){}, renderPreparationContext(){},
  invalidatePreparationPreview() { ctx.preparationSearchSerial++; ctx.preparationPreview=null; },
  renderPreparationPreview() { $('preparation-preview').hidden=false; },
  setText:(id,text)=>{$(id).textContent=text;},
  api:(url, options)=>new Promise((resolve,reject)=>requests.push({url,options,resolve,reject})),
  acceptPreparationClient(){}, acceptPreparationCache(){}, acceptPreparationRoles(){},
  preparationAlternativeRevision:()=>'', preparationRankedRunes:()=>[],
});
const start=source.indexOf('  async function searchPreparation(');
const end=source.indexOf('  async function applyPreparation(',start);
vm.runInContext(source.slice(start,end),ctx);
const settle = () => new Promise(resolve=>setImmediate(resolve));
const preview = {id:'fixture', champion:{id:64}, role:'JUNGLE', mode:'RIFT'};
(async () => {
  const search=ctx.searchPreparation();
  requests.at(-1).resolve({preview});
  await search;
  assert.equal($('preparation-search-status').textContent,'','Sucesso não deixa aviso na barra');
  const count=requests.length;
  const event={preventDefault(){}};
  ctx.togglePreparationAdvanced(event);
  assert.equal($('preparation-preview').hidden,true);
  assert.equal($('preparation-search').attrs['aria-expanded'],'false');
  ctx.togglePreparationAdvanced(event);
  assert.equal($('preparation-preview').hidden,false);
  assert.equal($('preparation-search').attrs['aria-expanded'],'true');
  assert.equal(requests.length,count,'Abrir e fechar preservam a consulta carregada');
  assert.equal(ctx.preparationPreview,preview);
  assert.equal($('preparation-search-status').textContent,'');

  const unavailable=ctx.searchPreparation();
  requests.at(-1).resolve({preview:{...preview,editorial_message:'Sem curadoria editorial local para esta função.'}});
  await unavailable;
  assert.match($('preparation-search-status').textContent,/Sem curadoria/);
  const failed=ctx.searchPreparation();
  requests.at(-1).reject(new Error('Falha de consulta'));
  await failed;
  assert.match($('preparation-search-status').textContent,/Falha de consulta/);
  const invalid=ctx.searchPreparation();
  requests.at(-1).resolve({preview:{...preview,champion:{id:24}}});
  await invalid;
  assert.match($('preparation-search-status').textContent,/prévia incompatível/);

  ctx.togglePreparationAdvanced(event);
  assert.equal(requests.at(-1).url,'/api/preparation/search');
  requests.at(-1).resolve({preview});
  await settle();
  assert.equal($('preparation-search-status').textContent,'');
  console.log('PASS D08.5.26.2: sucesso silencioso, falhas preservadas e abrir/fechar sem alterar a prévia.');
})().catch(error=>{console.error(error);process.exitCode=1;});
