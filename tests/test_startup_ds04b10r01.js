'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8');
function setup(connection, failDashboard=false){
 const nodes=new Map(), requests=[], warnings=[];
 function node(id){
  if(!nodes.has(id)) nodes.set(id,{id,hidden:false,value:'',textContent:'',dataset:{},style:{},children:[],attrs:{},handlers:{},
   classList:{add(){},remove(){},toggle(){},contains(){return false}},
   setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]??null},removeAttribute(k){delete this.attrs[k]},
   addEventListener(k,fn){(this.handlers[k]??=[]).push(fn)},querySelectorAll(){return []},querySelector(selector){return id==='evolution-record-bar' && selector==='i' ? node(id+'-fill') : null},
   replaceChildren(...x){this.children=x},append(...x){this.children.push(...x)},remove(){},focus(){},hasAttribute(k){return k in this.attrs}});
  return nodes.get(id);
 }
 const document={getElementById:node,querySelectorAll(){return []},querySelector(){return null},addEventListener(){},createElement:tag=>node('created-'+tag),
  createElementNS:(_ns,tag)=>node('created-'+tag),documentElement:node('html'),body:node('body')};
 if(failDashboard){const target=node('home-current-sync-body'),original=target.setAttribute;let first=true;target.setAttribute=function(k,v){if(first){first=false;throw Error('synthetic');}original.call(this,k,v);};}
 const window={location:{hash:'#token=synthetic'},setTimeout(){return 1},clearTimeout(){},addEventListener(){}};
 const fetch=(path,options)=>{
  requests.push({path,method:options.method});
  if(path==='/api/riot/connection' && connection==='offline')return Promise.reject(new TypeError('offline'));
  const data=path==='/api/riot/connection' ? {ok:true,configured:connection==='valid',available:connection==='valid'} :
    path==='/api/riot-profiles' ? {ok:true,selected_id:'a',profiles:[{id:'a',riot_id:'Teste#BR1',region:'BR1'}]} :
    path==='/api/riot/history' ? {ok:true,profile_id:'a',matches:[],sync:{},stored:{}} :
    path==='/api/riot/history-backfill' ? {ok:true,profile_id:'a',state:'idle'} :
    path==='/api/riot/dashboard-history' ? {ok:true,profile_id:'a'} : {ok:true};
  return Promise.resolve({ok:true,json:async()=>data});
 };
 const ctx=vm.createContext({window,document,fetch,URLSearchParams,AbortController,MutationObserver:class{observe(){}},console:{warn:x=>warnings.push(x)},setTimeout:window.setTimeout,clearTimeout:window.clearTimeout,Intl,Date,Map,Set,Promise,Number,String,Array,Object,Math});
 vm.runInContext(source,ctx,{timeout:3000});
 return {nodes,node,requests,warnings};
}
(async()=>{
 for(const status of ['valid','expired','offline']){
  const app=setup(status); await new Promise(setImmediate); await new Promise(setImmediate);
  assert(app.requests.some(r=>r.path==='/api/riot/connection'));
  assert(app.requests.some(r=>r.path==='/api/riot-profiles'));
  assert(app.node('riot-key-form').handlers.submit?.length, 'formulário de chave registrado');
  assert(app.node('retry-connection').handlers.click?.length, 'controles registrados');
  assert.equal(app.node('home-profile-name').textContent,'Teste');
  assert(!app.requests.some(r=>r.path==='/api/riot/history-backfill' && r.method==='POST'));
  assert(!app.warnings.length,'montagem do Dashboard deve concluir');
  app.node('riot-key-input').value='synthetic-key';
  await app.node('riot-key-form').handlers.submit[0]({preventDefault(){}});
  assert(app.requests.some(r=>r.path==='/api/riot/key' && r.method==='POST'));
  assert.equal(app.node('riot-key-input').value,'');
 }
 const recovered=setup('valid',true);await new Promise(setImmediate);await new Promise(setImmediate);
 assert(recovered.warnings.some(x=>x.includes('indicadores do Dashboard')));
 assert(recovered.node('riot-key-form').handlers.submit?.length);
 assert(recovered.requests.some(r=>r.path==='/api/riot-profiles'));
 console.log('PASS inicialização: perfil local, controles, Riot indisponível e recuperação inativa');
})().catch(e=>{console.error(e);process.exitCode=1});
