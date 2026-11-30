'use strict';
// Isolated headless DOM fixture; all external requests blocked; no Companion/server.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const helpers=source.slice(source.indexOf('  function riotApiFailureMessage('),source.indexOf('  function homeMatchKda('));
const markup=['home','official'].map(id=>html.match(new RegExp('<div id="'+id+'-riot-progress".*?</small></div>'))[0]).join('');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  for(const width of [1440,800,480]) {
   const page=await browser.newPage({viewport:{width,height:900}});await page.route('**/*',r=>r.abort());
   await page.setContent('<main style="padding:12px">'+markup+'<button id="official-sync"></button><p id="home-match-status"></p><p id="home-current-sync-detail"></p><p id="official-history-status"></p></main>');await page.addStyleTag({content:css});
   await page.addScriptTag({content:`
    const $=id=>document.getElementById(id),setText=(id,text)=>$(id).textContent=text;
    let selected='fixture',riotAccounts={},currentView='history',riotSyncPollTimer=null,riotSyncPollSerial=0,riotSyncPollProfile=null,riotSyncPollBusy=false;
    let homeMatchData=null,officialHistory=null,homeFullHistory=null,homeFullHistoryAt=0;
    let timers=[],requests=[],reloads=0,response=null,pending=null;
    const setTimeout=(fn,delay)=>{timers.push({fn,delay});return timers.length},clearTimeout=()=>{};
    const selectedRiotProfile=()=>({id:selected});
    function api(url){requests.push(url);return pending||Promise.resolve(response)}
    const loadOfficialHistory=()=>{reloads++},syncHomeMatches=()=>{reloads++};
    ${helpers}
    function sample(sync={}){return {profile_id:'fixture',sync:{profile_id:'fixture',running:true,current_page:2,processed:25,examined:25,page_total:20,page_processed:5,...sync}}}
    function paint(data){officialHistory=data;homeMatchData=data;renderRiotSyncProgress(data);updateOfficialSyncButton(data)}
   `});
   await page.evaluate(()=>paint(sample()));
   for(const prefix of ['home','official']) {
    assert.equal(await page.locator('#'+prefix+'-riot-progress').isVisible(),true);
    assert.equal(await page.locator('#'+prefix+'-riot-progress [role=progressbar]').getAttribute('aria-valuenow'),'25');
   }
   assert.equal(await page.locator('#official-sync').innerText(),'Cancelar sincronização');
   assert.match(await page.locator('.riot-sync-hint').first().innerText(),/lote atual.*desconhecido/);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   await page.evaluate(()=>paint(sample({page_total:0,page_processed:0})));
   assert.equal(await page.locator('#official-riot-progress [role=progressbar]').getAttribute('aria-valuenow'),null);
   assert.equal(await page.evaluate(()=>timers.length),1);
   await page.emulateMedia({reducedMotion:'reduce'});
   assert.equal(await page.locator('.riot-sync-fill').first().evaluate(n=>getComputedStyle(n).animationName),'none');
   await page.evaluate(async()=>{response=sample({processed:45,page_processed:10});await pollRiotSyncProgress()});
   assert.deepEqual(await page.evaluate(()=>requests),['/api/riot/sync']);
   assert.match(await page.locator('#official-history-status').innerText(),/45 partidas baixadas.*Página 2/);
   await page.evaluate(async()=>{response=sample({running:false,state:'complete',stored_count:65});await pollRiotSyncProgress()});
   assert.equal(await page.locator('#official-riot-progress [role=progressbar]').getAttribute('aria-valuenow'),'100');
   assert.equal(await page.evaluate(()=>reloads),1);
   assert.match(await page.locator('#official-history-status').innerText(),/concluída! 65 partidas armazenadas/);
   await page.evaluate(()=>paint(sample({running:false,state:'cancelled',stored_count:25})));
   assert.equal(await page.locator('#official-riot-progress [role=progressbar]').getAttribute('aria-valuenow'),null);
   await page.evaluate(async()=>{
    paint(sample());let resolve;pending=new Promise(r=>resolve=r);const task=pollRiotSyncProgress();
    selected='other';stopRiotSyncPolling();resolve(sample({processed:999}));await task;pending=null;
   });
   assert.doesNotMatch(await page.locator('#official-history-status').innerText(),/999/);
   assert.equal(await page.locator('#official-riot-progress').isVisible(),false);
   await page.evaluate(async()=>{
    selected='fixture';currentView='home';paint(sample());response=sample({processed:50});await pollRiotSyncProgress();
   });
   assert.match(await page.locator('#home-current-sync-detail').innerText(),/50 partidas baixadas/);
   await page.evaluate(async()=>{response=sample({running:false,state:'complete',stored_count:65});await pollRiotSyncProgress()});
   assert.equal(await page.evaluate(()=>reloads),2);
   await page.evaluate(()=>paint(sample({waiting:true,phase:'cancelling'})));
   assert.equal(await page.locator('#official-sync').isDisabled(),true);
   assert.equal(await page.locator('#home-riot-progress').getAttribute('data-state'),'waiting');
   await page.close();
  }
  console.log('PASS D08.5.42: Dashboard/Histórico em 1440/800/480px, lote real/indeterminado, conclusão, cancelamento, polling leve, conta anterior descartada e movimento reduzido.');
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
