'use strict';
// Real request/cancellation/transition functions; no network or application is started.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const nodes=new Map(),requests=[],history=[];
const profiles=[{id:'a',riot_id:'First#BR1',region:'BR1'},{id:'b',riot_id:'Second#BR1',region:'BR1'}];
function node(id){if(!nodes.has(id))nodes.set(id,{textContent:'',children:[],childElementCount:0,disabled:false,dataset:{},
  replaceChildren(...rows){this.children=rows},setAttribute(){},removeAttribute(){},querySelectorAll(){return []},addEventListener(){}});return nodes.get(id);}
const context=vm.createContext({$:node,AbortController,DOMException,console,
  window:{setTimeout:()=>1,clearTimeout(){}},setTimeout:()=>1,clearTimeout(){},
  fetch:(path,options)=>{
    const request={path,options};requests.push(request);
    if(path==='/api/riot-profiles' && options.method==='POST'){
      const body=JSON.parse(options.body);
      if(body.action==='edit')Object.assign(profiles.find(p=>p.id===body.id),{riot_id:body.riot_id,region:body.region});
      return Promise.resolve({ok:true,json:async()=>({selected_id:body.id,profiles:structuredClone(profiles)})});
    }
    return new Promise((resolve,reject)=>{
      request.resolve=data=>resolve({ok:true,json:async()=>data});history.push(request);
      request.headers=()=>resolve({ok:true,json:()=>new Promise(done=>request.body=done)});
      options.signal.addEventListener('abort',()=>reject(new DOMException('Cancelled','AbortError')),{once:true});
    });
  }});
vm.runInContext(`
  const token='fixture-session';let riotAccountReadsController=new AbortController();
  let riotAccounts={selected_id:'a',profiles:${JSON.stringify(profiles)}},riotAccountsRequest=0,riotAccountsMutation=false;
  let dashboardAccountState='ready',profileIconTimer=null,currentView='home';
  let homeMatchProfile='a',homeMatchSerial=0,homeMatchData={profile_id:'a',matches:[{profile_id:'a'}]},homeMatchLoading=false,homeMatchTimer=null;
  let homeFullHistory=null,homeBackfill=null,homeBackfillTimer=null,homeFullHistoryAt=0;
  let homeDetailsSerial=0,homeDetails={},homeDetailsState='',homeDetailsTimer=null,homeDetailsRequested='',homeExpandedMatch=null;
  let homeRefreshSerial=0,homeRefreshBusy=false,homeRefreshPending=null;
  function selectedRiotProfile(a){return a?.profiles.find(p=>p.id===a.selected_id)||null;}
  function setText(id,text){$(id).textContent=text;}
  function renderHomeAggregates(){$('count').textContent=String(homeMatchData?.matches?.length||0);}
  function renderHomeMatches(){renderHomeAggregates();}
  function renderHomeDashboard(){$('name').textContent=selectedRiotProfile(riotAccounts)?.riot_id||'';renderHomeAggregates();}
  function publishNativeHeaderIdentity(){}function refreshPreparationPersonal(){}
  function refreshHomeProfileRole(){}function closeHomeScoreboard(){}function clearHomeRank(){}function loadHomeRank(){}
  function refreshHomeExtended(){}function refreshHomeDetails(){}function finishHomeRefresh(){}
  function homeMatchRows(rows,id){return (rows||[]).filter(row=>row.profile_id===id);}
  ${cut('  async function api(', '  function showView(')}
  ${cut('  function clearHomeMatches(', '  function homePrimaryRole(')}
  ${cut('  function syncHomeMatches(', '  function refreshHomeExtended(')}
  ${cut('  function cancelRiotAccountReads(', '  function publishNativeHeaderIdentity(')}
  ${cut('  async function testRiotKeyConnection(', '  function renderOfficialHistory(')}
  globalThis.h={sync:()=>syncHomeMatches(true),change:(body)=>requestRiotAccounts({method:'POST',body}),
    keyTest:testRiotKeyConnection,snapshot:()=>({riotAccounts,homeMatchProfile,homeMatchData,homeMatchLoading})};
`,context);
const tick=()=>new Promise(setImmediate);
const payload=(id,count)=>({profile_id:id,matches:Array.from({length:count},()=>({profile_id:id})),sync:{}});
(async()=>{
  context.h.sync();await tick();const old=history[0];assert.equal(old.options.signal.aborted,false);
  const switching=context.h.change({action:'select',id:'b'});
  assert.equal(old.options.signal.aborted,true,'Requisição anterior abortada imediatamente');
  assert.equal(node('count').textContent,'0');await switching;await tick();
  assert.equal(context.h.snapshot().homeMatchProfile,'b');assert.equal(node('name').textContent,'Second#BR1');
  old.resolve(payload('a',999));history.at(-1).resolve(payload('b',7));await tick();await tick();
  assert.equal(node('count').textContent,'7');
  context.h.sync();await tick();const beforeEdit=history.at(-1);
  beforeEdit.headers();await tick();
  const editing=context.h.change({action:'edit',id:'b',riot_id:'Edited#BR1',region:'BR1'});
  assert.equal(beforeEdit.options.signal.aborted,true);assert.equal(node('count').textContent,'0');
  await editing;await tick();const current=history.at(-1);
  beforeEdit.body(payload('b',999));current.resolve(payload('b',3));await tick();await tick();
  assert.equal(node('name').textContent,'Edited#BR1');assert.equal(node('count').textContent,'3');
  assert.equal(context.h.snapshot().homeMatchData.matches.length,3);
  assert.equal(requests.filter(r=>r.path==='/api/riot-profiles' && r.options.method==='POST').length,2);
  const keyTest=context.h.keyTest();await tick();
  requests.at(-1).resolve({ok:true,profile_id:'b',puuid_updated:true,message:'OK'});await tick();
  assert.equal(node('count').textContent,'0','Renovação oficial também limpa caches da mesma conta');
  assert.equal(requests.at(-1).path,'/api/riot-profiles');
  requests.at(-1).resolve({selected_id:'b',profiles:structuredClone(profiles)});await tick();await keyTest;
  assert.equal(requests.at(-1).path,'/api/riot/history');requests.at(-1).resolve(payload('b',3));await tick();await tick();
  assert.equal(node('count').textContent,'3');assert.equal(node('riot-key-test').disabled,false);
  console.log('PASS D08.5.41: seleção/edição limpa contadores, aborta leituras antigas e descarta respostas de mesma conta anteriores à edição.');
})().catch(error=>{console.error(error);process.exitCode=1;});
