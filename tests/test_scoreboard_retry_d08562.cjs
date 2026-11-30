'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),helpers=source.slice(source.indexOf('  function scoreboardFailure('),source.indexOf('  function refreshHomeDetails('));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{
  for(const width of [1440,800,480]){
   const page=await browser.newPage({viewport:{width,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>r.abort());
   await page.setContent('<main style="padding:12px"><div id="panel"><p id="status"></p></div></main>');await page.addStyleTag({content:fs.readFileSync('web/style.css','utf8')});
   await page.addScriptTag({content:`
    function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
    let homeDetails={},replies=[],calls=[],timers=[],active=true,loaded=0;
    const setTimeout=(fn,delay)=>timers.push({fn,delay});
    function api(url,options){calls.push({url,options});const next=replies.shift();return next?.reject?Promise.reject(new Error(next.reject)):Promise.resolve(next)}
    function renderFrequentTeammates(){}
    const board={participants:[{selected:true,team:100,champion:'Kassadin'},{selected:false,team:200}]};
    ${helpers}
    window.begin=(responses,cache=false,cacheOnly=false)=>{homeDetails=cache?{BR1_1:{scoreboard:board}}:{};replies=responses;calls=[];timers=[];active=true;loaded=0;const status=document.getElementById('status');status.replaceChildren();status.textContent='Carregando…';loadHomeScoreboard({match_id:'BR1_1'},{profileId:'p',valid:()=>active,status,cacheOnly,display:()=>{loaded++;status.textContent='Carregado'}})};
    window.success=()=>({profile_id:'p',state:'ready',details:{BR1_1:{scoreboard:board}}});
   `});
   await page.evaluate(()=>begin([{profile_id:'p',state:'error',error:'offline'},{profile_id:'p',state:'ready'},success()]));
   await page.locator('.scoreboard-retry').waitFor();assert.match(await page.locator('#status').innerText(),/Falha de rede/);assert.doesNotMatch(await page.locator('#status').innerText(),/chave/i);
   assert.equal(await page.evaluate(()=>calls.length),1);await page.locator('.scoreboard-retry').click();await page.waitForFunction(()=>loaded===1);assert.equal(await page.evaluate(()=>calls.length),3);
   for(const [category,pattern,retry] of [['missing_key',/Chave Riot não configurada/,false],['forbidden',/Acesso.*recusado/,false],['client_blocked',/proteção de acesso/,false],['unsupported_mode',/formato.*compatível/,false],['not_found',/não disponibilizou/,false],['participants_unavailable',/participantes utilizáveis/,true],['storage',/cache local/,true]]){
    await page.evaluate(category=>begin([{profile_id:'p',state:'error',error:category,match_errors:{BR1_1:{category,http_status:category==='not_found'?404:null}}}]),category);
    await page.waitForFunction(()=>!document.getElementById('status').textContent.startsWith('Carregando'));
    assert.match(await page.locator('#status').innerText(),pattern);assert.equal(await page.locator('.scoreboard-retry').count(),Number(retry));
   }
   await page.evaluate(()=>begin([{profile_id:'p',state:'error',error:'rate_limit',retry_after_seconds:3},{profile_id:'p',state:'ready'},success()]));
   await page.locator('.scoreboard-retry').waitFor();assert.equal(await page.locator('.scoreboard-retry').isDisabled(),true);assert.match(await page.locator('#status').innerText(),/3s/);assert.equal(await page.evaluate(()=>timers[0].delay),3000);
   await page.evaluate(()=>timers.shift().fn());await page.locator('.scoreboard-retry').click();await page.waitForFunction(()=>loaded===1);
   await page.evaluate(()=>begin([{profile_id:'p',state:'ready'},{profile_id:'p',state:'ready',details:{}}]));await page.locator('.scoreboard-retry').waitFor();assert.match(await page.locator('#status').innerText(),/terminou sem disponibilizar/);
   await page.evaluate(()=>begin([{reject:'RGAPI-synthetic-secret-token'}]));await page.locator('.scoreboard-retry').waitFor();assert.doesNotMatch(await page.locator('#status').innerText(),/RGAPI|secret/);
   await page.evaluate(()=>begin([{reject:'Partida não pertence ao perfil selecionado.'}]));await page.waitForFunction(()=>!document.getElementById('status').textContent.startsWith('Carregando'));assert.match(await page.locator('#status').innerText(),/não está vinculada/);assert.equal(await page.locator('.scoreboard-retry').count(),0);
   await page.evaluate(()=>begin([],true));assert.equal(await page.evaluate(()=>loaded),1);assert.equal(await page.evaluate(()=>calls.length),0);
   await page.evaluate(()=>begin([{profile_id:'other',state:'ready',details:{}}]));await page.waitForFunction(()=>!document.getElementById('status').textContent.startsWith('Carregando'));assert.match(await page.locator('#status').innerText(),/conta selecionada/);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.62 DOM: erros reais, retry explícito, 429 sem 300s artificial, payload ausente, segurança/conta/cache e 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
