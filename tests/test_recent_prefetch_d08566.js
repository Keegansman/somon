'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const board={participants:[{selected:true,team:100,kills:1,deaths:1,assists:2}]};
function fixture(mode='success',size=10){
 const requests=[],timers=[],updates=[],cache={},rows=Array.from({length:size},(_,i)=>({match_id:'BR1_'+(i+1),profile_id:'p',official_schema:2,item_slots:[1,2,3,4,5,6]}));
 let active=null,posts=0,ctx;
 const buttons=rows.map(row=>({getAttribute:()=>row.match_id,matches:()=>false,replaceWith(value){updates.push(value)}}));
 const node={children:buttons};
 ctx=vm.createContext({console,Set,Date,selectedRiotProfile:()=>({id:vm.runInContext('selected',ctx)}),riotAccounts:{},$(){return node},homeMatchRows:()=>rows,
  renderFrequentTeammates(){},renderHomeMatchButton(row){return {id:row.match_id,ready:vm.runInContext(`homeHasScoreboard(homeDetails['${row.match_id}'])`,ctx)}},
  setTimeout(fn,delay){timers.push({fn,delay});return timers.length},
  api(url,options){requests.push({url,options});
   if(options){posts++;if(['forbidden','local_unavailable'].includes(mode)&&options.body.match_ids[0]==='BR1_1')return Promise.resolve({profile_id:'p',state:'error',error:mode,match_errors:{BR1_1:{category:mode,http_status:mode==='forbidden'?403:null}}});if(mode==='429'&&posts===1)return Promise.resolve({profile_id:'p',state:'error',error:'rate_limit',retry_after_seconds:7});if(mode==='busy')return Promise.resolve({profile_id:'p',state:'busy'});active=options.body.match_ids[0];return Promise.resolve({profile_id:'p',state:mode==='empty'?'ready':'loading'});}
   if(mode==='missing_key')return Promise.resolve({profile_id:'p',state:'unavailable',error:'missing_key',details:{}});
   if(active&&mode!=='empty'){cache[active]={scoreboard:board,item_slots:[1,2,3,4,5,6]};active=null;}
   const ids=[...url.matchAll(/match_id=([^&]+)/g)].map(m=>decodeURIComponent(m[1]));
   if(mode==='batch_failed'&&ids.includes('BR1_1'))return Promise.reject(new Error('isolated GET failure'));
   const details=Object.fromEntries(Object.entries(cache).filter(([id])=>ids.includes(id)));
   return Promise.resolve({profile_id:mode==='foreign'?'other':'p',state:mode==='cached_forbidden'&&ids.includes('BR1_1')?'error':'ready',error:mode==='cached_forbidden'&&ids.includes('BR1_1')?'forbidden':'',details});
  }});
 vm.runInContext(`let selected='p',homeDetailsSerial=0,homeMatchProfile='p',homeDetails={},homeDetailsState='',homeDetailsRequested='',homeDetailsTimer=null,homeMatchData=null;
 ${cut('  function homeHasScoreboard(', '  function loadHomeScoreboard(')}
 ${cut('  function refreshHomeDetails(', '  function renderHomeMatches(')}
 globalThis.begin=rows=>refreshHomeDetails('p',rows,true);globalThis.read=rows=>refreshHomeDetails('p',rows,false);`,ctx);
 return {ctx,requests,timers,updates,rows,cache,setMode(value){mode=value},async settle(){await new Promise(setImmediate)},async drain(){for(let n=0;n<600;n++){await this.settle();if(!timers.length){await this.settle();if(!timers.length)return;}timers.shift().fn();}throw Error('unbounded queue')}};
}
(async()=>{
 let f=fixture();f.cache.BR1_2={scoreboard:board};f.ctx.begin(f.rows);await f.drain();
 let posts=f.requests.filter(r=>r.options);assert.deepEqual(posts.map(r=>Array.from(r.options.body.match_ids)),[['BR1_1'],['BR1_3'],['BR1_4'],['BR1_5'],['BR1_6'],['BR1_7'],['BR1_8'],['BR1_9'],['BR1_10']]);assert.ok(posts.every(r=>r.options.body.full===true));
 for(const id of ['BR1_1','BR1_3','BR1_4','BR1_5'])assert.ok(f.updates.some(r=>r.id===id&&r.ready));
 assert.equal(vm.runInContext('refreshHomeDetails.task.pending.size',f.ctx),0);f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,9,'não repete POST');
 f=fixture('success',1);f.ctx.begin(f.rows);await f.settle();const before=f.requests.length;vm.runInContext("selected='other';homeDetailsSerial++;refreshHomeDetails.task=null",f.ctx);await f.drain();assert.equal(f.requests.length,before,'cancelamento impede polling na conta anterior');assert.equal(vm.runInContext('Object.keys(homeDetails).length',f.ctx),0);
 f=fixture('429');f.ctx.begin(f.rows);await f.settle();assert.equal(f.requests.filter(r=>r.options).length,1);assert.equal(f.timers[0].delay,7000);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,11);assert.equal(vm.runInContext('homeHasScoreboard(homeDetails.BR1_1)',f.ctx),true);
 for(const mode of ['missing_key','foreign']){f=fixture(mode);f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,0);}
 f=fixture('empty');f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,10);f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,10,'ready sem placar não inicia loop');
 f=fixture('429');f.ctx.begin(f.rows);await f.settle();assert.equal(f.timers[0].delay,7000);
 f.rows.splice(0,5);f.ctx.begin(f.rows);f.ctx.begin(f.rows);await f.drain();
 assert.deepEqual(f.requests.filter(r=>r.options?.body.full).map(r=>r.options.body.match_ids[0]),['BR1_1','BR1_6','BR1_7','BR1_8','BR1_9','BR1_10'],'troca rápida preserva espera 429 e prepara somente o recorte novo, sem POST duplicado');
 f=fixture('busy',1);f.ctx.begin(f.rows);await f.drain();assert.ok(f.requests.length<30);assert.equal(vm.runInContext('refreshHomeDetails.task.running',f.ctx),false);
 // Summaries can arrive after a complete board, without downgrading its cached data.
 f=fixture('empty',1);vm.runInContext(`homeDetails.BR1_1={scoreboard:${JSON.stringify(board)}}`,f.ctx);f.cache.BR1_1={gold:123};f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,0);assert.equal(vm.runInContext('homeHasScoreboard(homeDetails.BR1_1)',f.ctx),true);
 f=fixture();f.ctx.begin(f.rows);await f.settle();f.rows.splice(0,5);await f.drain();assert.equal(f.requests.filter(r=>r.options?.body.full).length,6,'somente a requisição antiga em voo termina; as demais cedem lugar ao recorte atual');
 assert.deepEqual(f.requests.filter(r=>r.options?.body.full).map(r=>r.options.body.match_ids[0]),['BR1_1','BR1_6','BR1_7','BR1_8','BR1_9','BR1_10']);
 assert.equal(vm.runInContext("refreshHomeDetails.task.attempted.has('true:BR1_2')",f.ctx),false,'trabalho descartado não consome tentativa');
 const again=[{match_id:'BR1_2',profile_id:'p',official_schema:2,item_slots:[1,2,3,4,5,6]}];f.rows.splice(0,f.rows.length,...again);f.ctx.begin(f.rows);await f.drain();
 assert.equal(f.requests.filter(r=>r.options?.body.full).at(-1).options.body.match_ids[0],'BR1_2','retornar ao filtro permite carregar trabalho descartado');
 const afterReturn=f.requests.filter(r=>r.options).length;f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,afterReturn,'cache impede repetição ao alternar');
 f=fixture();f.rows[7].official_schema=1;delete f.rows[7].item_slots;f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options?.body.full).length,10);assert.ok(f.requests.some(r=>r.options?.body.full&&r.options.body.match_ids.includes('BR1_8')),'placar completo também repara a partida legada visível');
 f=fixture('success');vm.runInContext("homeMatchData={sync:{profile_id:'p',running:true},matches:[]}",f.ctx);f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,0,'sincronização ativa não consome tentativas de download');assert.equal(f.requests.length,2,'cache local é lido durante sincronização');vm.runInContext('homeMatchData.sync.running=false',f.ctx);f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,10);
 f=fixture('busy',1);f.ctx.begin(f.rows);await f.drain();assert.equal(vm.runInContext("refreshHomeDetails.task.attempted.has('true:BR1_1')",f.ctx),false,'busy não é falha definitiva');f.setMode('success');vm.runInContext('refreshHomeDetails.task.retryAt=0',f.ctx);f.ctx.begin(f.rows);await f.drain();assert.equal(vm.runInContext('homeHasScoreboard(homeDetails.BR1_1)',f.ctx),true);
 // D08.5.72: both cache batches are accepted despite earlier errors or a download cooldown.
 f=fixture('cached_forbidden',12);for(const id of ['BR1_8','BR1_9','BR1_10'])f.cache[id]={scoreboard:board};f.ctx.read(f.rows);await f.drain();
 assert.deepEqual(f.requests.map(r=>[...r.url.matchAll(/match_id=([^&]+)/g)].map(m=>m[1])),[['BR1_1','BR1_2','BR1_3','BR1_4','BR1_5','BR1_6','BR1_7'],['BR1_8','BR1_9','BR1_10']]);
 assert.equal(vm.runInContext('homeHasScoreboard(homeDetails.BR1_10)',f.ctx),true,'403 no primeiro lote não bloqueia o segundo cache');
 assert.ok(f.updates.some(r=>r.id==='BR1_10'&&r.ready),'cache atualiza a linha sem POST');
 f=fixture('batch_failed');f.cache.BR1_10={scoreboard:board};f.ctx.read(f.rows);await f.drain();assert.equal(vm.runInContext('homeHasScoreboard(homeDetails.BR1_10)',f.ctx),true,'GET com falha não impede os outros lotes');
 for(const error of ['forbidden','local_unavailable']){
  f=fixture(error);f.ctx.begin(f.rows);await f.drain();
  assert.equal(f.requests.filter(r=>r.options).length,10,'falha individual não interrompe as outras nove');
  assert.equal(vm.runInContext("refreshHomeDetails.task.issues.get('BR1_1')",f.ctx),error);
  assert.equal(vm.runInContext('homeHasScoreboard(homeDetails.BR1_10)',f.ctx),true);
  const count=f.requests.filter(r=>r.options).length;f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,count,'falha não é repetida nesta sessão');
 }
 f=fixture();f.ctx.begin(f.rows);await f.settle();assert.equal(vm.runInContext('refreshHomeDetails.task.running',f.ctx),true);
 f.rows.splice(0,f.rows.length,{match_id:'BR1_99',profile_id:'p',official_schema:2,item_slots:[1,2,3,4,5,6]});f.cache.BR1_99={scoreboard:board};f.ctx.begin(f.rows);await f.settle();
 assert.equal(vm.runInContext('homeHasScoreboard(homeDetails.BR1_99)',f.ctx),true,'cache do novo filtro é aceito sem esperar o download anterior terminar');
 assert.equal(f.requests.filter(r=>r.options).length,1);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,1);
 f=fixture('busy',1);f.ctx.begin(f.rows);await f.drain();const count=f.requests.filter(r=>r.options).length;
 f.rows.splice(0,1,{match_id:'BR1_99',profile_id:'p',official_schema:2,item_slots:[1,2,3,4,5,6]});f.cache.BR1_99={scoreboard:board};f.ctx.begin(f.rows);await f.drain();
 assert.equal(f.requests.filter(r=>r.options).length,count,'cooldown ainda impede download');
 assert.equal(vm.runInContext('homeHasScoreboard(homeDetails.BR1_99)',f.ctx),true,'trocar fila durante cooldown ainda lê SQLite');
 f=fixture();f.cache.BR1_10={scoreboard:board};f.ctx.begin(f.rows);await f.drain();assert.equal(f.requests.filter(r=>r.options).length,9,'cache no décimo slot evita download');
 assert.equal(f.requests.filter(r=>r.options).some(r=>r.options.body.match_ids.includes('BR1_10')),false);
 // Shared metrics preserve absent values and derive farm only when both inputs exist.
 const metricsContext=vm.createContext({});vm.runInContext(cut('  function homeMatchGradeInput(', '  function frequentTeammates(')+cut('  function homeRecentMetrics(', '  function renderHomeMatchButton('),metricsContext);
 const m=metricsContext.homeRecentMetrics({duration:1800,cs_per_min:6,queue_id:420},null);assert.equal(m.cs,180);assert.equal(m.csPerMin,6);assert.equal(m.damage,null);assert.equal(m.kp,null);
 assert.equal(metricsContext.homeRecentMetrics({duration:0,cs_per_min:6},null).cs,null);
 assert.equal(metricsContext.homeRecentMetrics({duration:1800},null).cs,null);
 assert.equal(metricsContext.homeRecentMetrics({queue_id:2400},null).aram,true);
 console.log('PASS D08.5.72: dez recentes schema 2, cache em lotes 7+3 independente de falhas/cooldown, 403 isolado, fila full unitária, cache, atualização por linha, sem duplicação/loops, busy limitado, 429, conta divergente e cancelamento.');
})().catch(e=>{console.error(e);process.exitCode=1});
