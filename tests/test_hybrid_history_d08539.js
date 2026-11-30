'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const requests=[];
const context=vm.createContext({setTimeout:()=>1,selectedRiotProfile:()=>({id:'fixture'}),riotAccounts:{},
  api:(path,options)=>{requests.push({path,options});return Promise.resolve({profile_id:'fixture',state:'ready',details:{}});},
  renderHomeMatches(){},renderFrequentTeammates(){},$(){return {children:[]}}});
vm.runInContext(`let homeDetailsSerial=0,homeMatchProfile='fixture',homeDetails={},homeDetailsState='',homeDetailsRequested='',homeDetailsTimer=null;
  ${cut('  function officialSyncMessage(', '  function homeMatchKda(')}
  ${cut('  function homeHasScoreboard(', '  function loadHomeScoreboard(')}
  ${cut('  function refreshHomeDetails(', '  function renderHomeMatches(')}
  globalThis.refresh=refreshHomeDetails;globalThis.message=officialSyncMessage;`,context);
(async()=>{
  context.refresh('fixture',[{match_id:'BR1_1',official_schema:2,item_slots:[1001,0,0,0,0,0]}],true);
  await new Promise(setImmediate);
  assert.equal(requests.filter(row=>row.options?.body.full===true).length,1,'Schema 2 sem placar agora prepara times');
  context.refresh('fixture',[{match_id:'BR1_1',official_schema:2,item_slots:[1001,0,0,0,0,0]}],true);await new Promise(setImmediate);assert.equal(requests.filter(row=>row.options?.method==='POST').length,1,'Não repete lote vazio');
  context.refresh('fixture',[{match_id:'BR1_2'}],true);
  await new Promise(setImmediate);
  assert.equal(requests.filter(row=>row.options?.method==='POST').length,2,'Resumo incompleto também recebe o placar completo');
  assert.equal(context.message({profile_id:'fixture',sync:{profile_id:'other',running:true,examined:999}}),'');
  assert.equal(context.message({profile_id:'fixture',sync:{profile_id:'fixture',running:true,examined:205,current_year:2024}}),
    'Sincronizando com a Riot API: 205 partidas analisadas (ano 2024)…');
  assert.equal(context.message({profile_id:'fixture',sync:{profile_id:'fixture',state:'complete',stored_count:205}}),
    'Sincronização concluída: 205 partidas armazenadas localmente.');
  console.log('PASS D08.5.39/D08.5.66: resumo completo sem placar prepara times uma vez, lacunas preservadas e progresso isolado por conta.');
})().catch(error=>{console.error(error);process.exitCode=1;});
