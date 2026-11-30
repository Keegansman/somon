'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8');
const start=src.indexOf('  function refreshHomeFeedback('),end=src.indexOf('  function changeHomeBackfill(',start);
const accountHelpers=src.slice(src.indexOf('  function cancelRiotAccountReads('),src.indexOf('  async function requestRiotAccounts('));
assert(start>=0 && end>start);
function environment(config={}){
 const nodes=new Map(),requests=[], deferred=[];
 function $(id){if(!nodes.has(id))nodes.set(id,{disabled:false,dataset:{},textContent:''});return nodes.get(id)}
 function image(path,width){return {attrs:{src:path},complete:true,naturalWidth:width,currentSrc:path,hidden:!width,loads:[],getAttribute(k){return this.attrs[k]},addEventListener(k,fn){if(k==='load')this.loads.push(fn)},set src(v){this.attrs.src=v;this.assigned=(this.assigned||0)+1}}}
 const healthy=image('/assets/game/item/1001.png',20),broken=image('/assets/game/champion/1.png',0);
 const document={querySelectorAll(){return config.images ? [healthy,broken] : []}};
 const now=new Date().toISOString();
 const responses={
  '/api/riot-profiles':{selected_id:'a',profiles:[{id:'a',riot_id:'Teste#BR1',profile_icon:{state:'ready'}}]},
  '/api/riot/history':{profile_id:'a',history_available:true,matches:[{profile_id:'a'}],sync:{running:false},stored:{last_success:now}},
  '/api/riot/dashboard-history':{profile_id:'a',stored_count:650,groups:{all:{count:600}}},
  '/api/riot/rank':{profile_id:'a',state:'ready',has_cache:true,entries:{}},
  '/api/riot/history-backfill':{profile_id:'a',state:config.backfill || 'idle'},
  '/api/riot/connection':{configured:true,available:true},'/api/riot/sync':{ok:true}
 };
 if(config.old)responses['/api/riot/history'].stored.last_success='2020-01-01T00:00:00Z';
 if(config.noKey)responses['/api/riot/connection']={configured:false,available:false};
 const api=(path,opts)=>{requests.push({path,opts});if(config.delayProfile && path==='/api/riot-profiles')return new Promise(resolve=>deferred.push(resolve));if(config.fail===path)return Promise.reject(Error('timeout'));return Promise.resolve(responses[path]);};
 const ctx=vm.createContext({$,document,api,setText:(id,v)=>$(id).textContent=v,Date,Number,String,Array,Map,Promise});
 vm.runInContext(`let riotAccounts={selected_id:'a',profiles:[{id:'a'}]},riotAccountsRequest=0,dashboardAccountState='ready';
 let homeMatchProfile='a',homeMatchData={matches:[{profile_id:'a',marker:'old'}]},homeMatchSerial=3,homeMatchLoading=false,homeFullHistory=null,homeFullHistoryAt=0,homeBackfill=null,homeRankProfile=null,homeRankData=null,homeRankNextCheck=0;
 let homeRefreshSerial=0,homeRefreshBusy=false,homeRefreshPending=null; const homeRefreshLastSuccess=new Map();let syncCalls=0;
 function selectedRiotProfile(a){return a.profiles.find(p=>p.id===a.selected_id)||null}
 function renderHomeDashboard(){} function renderHomeMatches(){} function publishNativeHeaderIdentity(){} function syncHomeMatches(){syncCalls++;homeMatchProfile=selectedRiotProfile(riotAccounts)?.id} function refreshHomeExtended(){} function homeMatchRows(rows,id){return (rows||[]).filter(r=>r.profile_id===id)}
 function clearHomeMatches(){homeRefreshSerial++;homeMatchSerial++;homeRefreshBusy=false;homeRefreshPending=null;homeMatchData=null;homeFullHistory=null;homeMatchProfile=null;}
 ${accountHelpers}${src.slice(start,end)}
 globalThis.h={updateHomeDashboard,finishHomeRefresh,select(id){applyRiotAccounts({selected_id:id,profiles:[{id}]},true)},state(){return {homeMatchData,homeFullHistory,homeRefreshBusy,homeRefreshPending,syncCalls}}};`,ctx);
 return {h:ctx.h,$,requests,deferred,responses,healthy,broken};
}
(async()=>{
 let e=environment({images:true});await e.h.updateHomeDashboard();
 assert.equal(e.h.state().homeFullHistory.stored_count,650);assert.equal(e.healthy.assigned,undefined);assert.equal(e.broken.assigned,1);
 assert.match(e.$('home-refresh-detail').textContent,/imagens em verificação/);assert.equal(e.$('home-refresh').dataset.state,'error');
 assert(!e.requests.some(r=>r.path==='/api/riot/sync'));
 e=environment();await e.h.updateHomeDashboard();assert.match(e.$('home-refresh-detail').textContent,/atualização concluída/);assert.equal(e.$('home-refresh').disabled,false);
 e=environment({old:true,backfill:'running'});await e.h.updateHomeDashboard();assert(!e.requests.some(r=>r.path==='/api/riot/sync'));assert.match(e.$('home-refresh-detail').textContent,/incremental pendente/);
 e=environment({noKey:true});await e.h.updateHomeDashboard();assert.match(e.$('home-refresh-detail').textContent,/chave Riot não configurada/);
 e=environment({fail:'/api/riot-profiles'});await e.h.updateHomeDashboard();assert.equal(e.$('home-refresh').disabled,false);assert.equal(e.h.state().homeMatchData.matches[0].marker,'old');assert.match(e.$('home-refresh-detail').textContent,/dados anteriores preservados/i);
 e=environment({old:true});e.responses['/api/riot/rank']={profile_id:'a',state:'error',error:'invalid_key'};await e.h.updateHomeDashboard();assert.match(e.$('home-refresh-detail').textContent,/chave Riot inválida/);assert(!e.requests.some(r=>r.path==='/api/riot/sync'));
 e=environment({old:true,fail:'/api/riot/history-backfill'});await e.h.updateHomeDashboard();assert(!e.requests.some(r=>r.path==='/api/riot/sync'));assert.match(e.$('home-refresh-detail').textContent,/recuperação indisponível/);
 e=environment({fail:'/api/riot/history'});await e.h.updateHomeDashboard();assert.equal(e.h.state().homeMatchData.matches[0].marker,'old');assert.match(e.$('home-refresh-detail').textContent,/histórico local indisponível/);
 e=environment({fail:'/api/riot/dashboard-history'});await e.h.updateHomeDashboard();assert.match(e.$('home-refresh-detail').textContent,/agregados locais indisponíveis/);assert.equal(e.h.state().homeMatchData.matches.length,1);
 e=environment({old:true});await e.h.updateHomeDashboard();assert(e.requests.some(r=>r.path==='/api/riot/sync'));assert.equal(e.$('home-refresh').disabled,true);
 e.h.finishHomeRefresh({profile_id:'a',sync:{running:false},stored:{last_attempt:new Date().toISOString(),last_error:'invalid_key'}});assert.equal(e.$('home-refresh').disabled,false);assert.match(e.$('home-refresh-detail').textContent,/chave Riot inválida/);
 e=environment({delayProfile:true});const first=e.h.updateHomeDashboard();await e.h.updateHomeDashboard();assert.equal(e.requests.length,1);e.h.select('b');e.deferred[0](e.responses['/api/riot-profiles']);await first;assert.equal(e.h.state().homeMatchData,null);
 e=environment();e.responses['/api/riot-profiles']={selected_id:'b',profiles:[{id:'b',riot_id:'New#BR1',region:'BR1'}]};
 await e.h.updateHomeDashboard();assert.equal(e.h.state().homeMatchData,null);assert.equal(e.h.state().syncCalls,1);
 assert.doesNotMatch(e.$('home-refresh-detail').textContent,/perfil selecionado mudou|Dados anteriores preservados/);
 console.log('PASS atualização: cache, imagens, falhas, clique repetido, recuperação ativa e troca de perfil');
})().catch(e=>{console.error(e);process.exitCode=1});
