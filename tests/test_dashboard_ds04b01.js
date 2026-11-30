'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/app.js', 'utf8');
const begin = source.indexOf('  function selectedRiotProfile(accounts) {');
const end = source.indexOf('  function publishNativeHeaderIdentity()', begin);
assert(begin >= 0 && end > begin);
const nodes = new Map();
function node(id) {
  if (!nodes.has(id)) nodes.set(id, {hidden:false, textContent:'', attrs:{}, getAttribute(k){return this.attrs[k]??null;}, setAttribute(k,v){this.attrs[k]=v;}, removeAttribute(k){delete this.attrs[k];}});
  return nodes.get(id);
}
const pending = [];
const context = vm.createContext({
  setTimeout:()=>1, clearTimeout:()=>{}, $:node, setText:(id, value)=>{node(id).textContent=value;},
  api:(path,options)=>new Promise((resolve,reject)=>pending.push({path,options,resolve,reject}))
});
vm.runInContext(`let riotAccounts=null, riotAccountsRequest=0, riotAccountsMutation=false;
let dashboardAccountState="loading", dashboardPreview=false, profileIconTimer=null;
function publishNativeHeaderIdentity() {}
function refreshPreparationPersonal() {}
function clearHomeMatches() {}
function syncHomeMatches() {}
function refreshHomeProfileRole() {}
${source.slice(begin,end)}
globalThis.hooks={renderHomeDashboard,requestRiotAccounts,
  setPreview(value){dashboardPreview=value;renderHomeDashboard();},
  state(){return {riotAccounts,dashboardAccountState};}};`,context);
const {hooks}=context;
const profile=(id,name,region)=>({selected_id:id,profiles:[{id,riot_id:name,region}]});
(async()=>{
  hooks.renderHomeDashboard();
  assert.equal(node('home-profile-name').textContent,'Carregando perfil');
  assert.equal(node('home-real').attrs['aria-busy'],'true');
  let first=hooks.requestRiotAccounts(); pending.shift().reject(Error('offline')); await assert.rejects(first);
  assert.equal(node('home-profile-name').textContent,'Perfil indisponível');
  assert.equal(node('home-profile-link').hidden,false);
  assert.equal(node('home-real').attrs['aria-busy'],'false');
  let req=hooks.requestRiotAccounts();
  assert.equal(pending[0].path,'/api/riot-profiles');
  pending.shift().resolve(profile('a','Conta A#BR1','BR1')); await req;
  assert.equal(node('home-profile-name').textContent,'Conta A');
  assert.equal(node('home-title').textContent,'Visão geral');
  assert.equal(node('home-subtitle').textContent,'Seu desempenho no League of Legends');
  assert.equal(node('home-profile-tag').textContent,'#BR1');
  assert.equal(node('home-account-region').textContent,'BR1');
  assert.equal(node('home-profile-level').hidden,true);
  assert.equal(node('home-profile-status').textContent,'');
  assert.equal(node('home-profile-status').hidden,true);
  assert.equal(node('home-preview').hidden,true);
  hooks.setPreview(true);
  assert.equal(node('home-real').hidden,true);
  assert.equal(node('home-preview').hidden,false);
  assert.match(node('home-mode-label').textContent,/PRÉVIA VISUAL/);
  assert(!node('home-title').textContent.includes('Conta A'));
  hooks.setPreview(false);
  req=hooks.requestRiotAccounts();
  const withLevel=profile('a','Conta A#BR1','BR1'); withLevel.profiles[0].profile_icon={summoner_level:321,state:'ready'};
  pending.shift().resolve(withLevel); await req;
  assert.equal(node('home-profile-level').textContent,'321');
  assert.equal(node('home-profile-level').hidden,false);
  assert.equal(node('home-profile-level').attrs['aria-label'],'Nível de invocador 321');
  req=hooks.requestRiotAccounts(); pending.shift().reject(Error('offline')); await assert.rejects(req);
  assert.equal(node('home-profile-name').textContent,'Conta A');
  assert.equal(node('home-profile-status').textContent,'Não foi possível atualizar o perfil.');
  assert.equal(node('home-profile-status').hidden,false);
  const old=hooks.requestRiotAccounts();
  const oldCall=pending.shift();
  const change=hooks.requestRiotAccounts({method:'POST',body:{action:'select',id:'b'}});
  const changeCall=pending.shift();
  assert.equal(node('home-profile-name').textContent,'Carregando perfil');
  assert.equal(node('home-account-region').textContent,'—');
  assert.equal(await hooks.requestRiotAccounts(),false);
  changeCall.resolve(profile('b','Conta B#NA1','NA1')); await change;
  oldCall.resolve(profile('a','Conta A#BR1','BR1')); await old;
  assert.equal(node('home-profile-name').textContent,'Conta B');
  assert.equal(node('home-profile-level').hidden,true);
  assert.equal(node('home-account-region').textContent,'NA1');
  req=hooks.requestRiotAccounts(); pending.shift().resolve({selected_id:null,profiles:[]}); await req;
  assert.equal(node('home-profile-name').textContent,'Nenhuma conta selecionada');
  assert.equal(node('home-profile-link').hidden,false);
  req=hooks.requestRiotAccounts(); pending.shift().reject(Error('offline')); await assert.rejects(req);
  assert.equal(hooks.state().dashboardAccountState,'cached');
  console.log('PASS dashboard: carregamento, seleção local, prévia separada, cache, troca e resposta atrasada, ausência de perfil');
})().catch(error=>{console.error(error);process.exitCode=1;});
