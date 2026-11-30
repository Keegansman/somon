'use strict';
// Real DOM, isolated headless fixture: no Companion, server, Riot or personal data.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const markup='<header class="topbar">'+html.match(/<span id="riot-key-connection".*?<\/span>/)[0]+'</header><aside class="sidebar"><nav class="navigation">'+html.match(/<button id="nav-history".*?<\/button>/)[0]+'</nav></aside>';
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  for(const width of [1440,800,480]) {
   const page=await browser.newPage({viewport:{width,height:900}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',r=>r.abort());
   await page.setContent('<div class="app-shell">'+markup+'<main id="main-content" class="workspace"></main></div><p id="riot-api-status"></p><p id="official-history-status"></p><p id="home-current-sync-detail"></p><p id="home-match-status"></p><button id="official-sync"></button>');
   await page.addStyleTag({content:css});
   await page.addScriptTag({content:`
    const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
    let selected='fixture',riotAccounts={},currentView='builds',riotSyncPollTimer=null,riotSyncPollSerial=0,riotSyncPollProfile=null,riotSyncPollBusy=false,riotSyncNoticeTimer=null;
    let homeMatchData=null,officialHistory=null,homeFullHistory={},homeFullHistoryAt=1;
    let timers=new Map(),timerId=0,requests=[],response=null,pending=null,fail=false,reloads=0,published=0;
    const setTimeout=(fn,delay)=>{timers.set(++timerId,{fn,delay});return timerId},clearTimeout=id=>timers.delete(id);
    const selectedRiotProfile=()=>({id:selected});
    function api(url){requests.push(url);if(url==='/api/riot/connection')return Promise.resolve({configured:true,available:true});if(fail)return Promise.reject(new Error('offline fixture'));return pending||Promise.resolve(response)}
    const loadOfficialHistory=()=>{reloads++},syncHomeMatches=()=>{reloads++},publishNativeHeaderIndicators=()=>{published++};
    ${cut('  function officialSyncMessage(', '  function homeMatchKda(')}
    ${cut('  async function loadRiotConnection()', '  $("riot-key-form").addEventListener')}
    const sample=(sync={})=>({profile_id:'fixture',sync:{profile_id:'fixture',running:true,state:'running',current_page:3,processed:40,examined:60,page_total:20,page_processed:5,...sync}});
    const pollTimers=()=>[...timers.values()].filter(t=>t.fn===pollRiotSyncProgress);
    async function tick(){const id=[...timers.keys()].find(id=>timers.get(id).fn===pollRiotSyncProgress);if(id){timers.delete(id);await pollRiotSyncProgress()}}
   `});
   await page.evaluate(()=>renderRiotSyncProgress(sample()));
   assert.equal(await page.locator('#nav-history').getAttribute('aria-label'),'Histórico · sincronizando partidas');
   assert.equal(await page.locator('#nav-history').evaluate(n=>n.classList.contains('is-syncing')),true);
   assert.equal(await page.locator('#nav-history .icon').evaluate(n=>getComputedStyle(n).animationName),'none');
   assert.equal(await page.locator('#nav-history .icon').evaluate(n=>getComputedStyle(n).transform),'none');
   const ring=await page.locator('#nav-history').evaluate(n=>{const s=getComputedStyle(n,'::after');return {animation:s.animationName,duration:s.animationDuration,width:s.width,height:s.height,radius:s.borderRadius,origin:s.transformOrigin}});
   assert.deepEqual(ring,{animation:'riot-sync-spin',duration:'1s',width:'14px',height:'14px',radius:'50%',origin:'7px 7px'});
   await page.locator('#history-count').evaluate(n=>{n.hidden=false;n.textContent='210'});
   assert.equal(await page.locator('#history-count').isVisible(),false);
   assert.match(await page.locator('#riot-key-connection').innerText(),/sincronizando partidas/);
   assert.equal(await page.evaluate(()=>pollTimers().length),1);
   await page.evaluate(()=>renderRiotSyncProgress(sample()));
   assert.equal(await page.evaluate(()=>pollTimers().length),1);
   for(const view of ['builds','matchups','dashboard','settings']) {
    await page.evaluate(async v=>{currentView=v;response=sample();await tick()},view);
    assert.equal(await page.evaluate(()=>pollTimers().length),1);
    assert.equal(await page.locator('#nav-history').evaluate(n=>n.classList.contains('is-syncing')),true);
   }
   await page.evaluate(()=>loadRiotConnection());
   assert.match(await page.locator('#riot-key-connection').innerText(),/sincronizando partidas/);
   assert.equal(await page.evaluate(()=>reloads),0);
   await page.evaluate(async()=>{fail=true;await tick();fail=false});
   assert.equal(await page.evaluate(()=>pollTimers().length),1);
   assert.equal(await page.locator('#nav-history').evaluate(n=>n.classList.contains('is-syncing')),true);
   await page.emulateMedia({reducedMotion:'reduce'});
   assert.equal(await page.locator('#nav-history .icon').evaluate(n=>getComputedStyle(n).animationName),'none');
   assert.equal(await page.locator('#nav-history').evaluate(n=>getComputedStyle(n,'::after').animationName),'none');
   assert.equal(await page.locator('#nav-history .icon').evaluate(n=>getComputedStyle(n).color),'rgb(41, 211, 255)');
   assert.equal(await page.locator('#riot-key-connection').evaluate(n=>getComputedStyle(n,'::before').animationName),'none');
   await page.emulateMedia({reducedMotion:'no-preference'});
   await page.evaluate(async()=>{response=sample({running:false,state:'complete',stored_count:210});await tick()});
   assert.equal(await page.locator('#nav-history').evaluate(n=>n.classList.contains('is-syncing')),false);
   assert.equal(await page.locator('#nav-history .icon').evaluate(n=>getComputedStyle(n).animationName),'none');
   assert.match(await page.locator('#riot-key-connection').innerText(),/sincronização concluída/);
   assert.equal(await page.locator('#nav-history').evaluate(n=>n.classList.contains('is-sync-complete')),true);
   assert.equal(await page.locator('#nav-history').evaluate(n=>getComputedStyle(n,'::after').content),'"✓"');
   assert.equal(await page.locator('#nav-history').evaluate(n=>getComputedStyle(n,'::after').color),'rgb(39, 174, 96)');
   assert.equal(await page.locator('#history-count').isVisible(),false);
   assert.equal(await page.evaluate(()=>pollTimers().length),0);
   await page.evaluate(()=>{const id=riotSyncNoticeTimer;const timer=timers.get(id);timers.delete(id);timer.fn()});
   assert.equal(await page.locator('#riot-key-connection').innerText(),'Riot API configurada');
   assert.equal(await page.locator('#nav-history').evaluate(n=>n.classList.contains('is-sync-complete')),false);
   assert.equal(await page.locator('#history-count').isVisible(),true);
   assert.equal(await page.locator('#history-count').innerText(),'210');
   for(const terminal of ['cancelled','interrupted']) {
    await page.evaluate(async state=>{renderRiotSyncProgress(sample());response=sample({running:false,state});await tick()},terminal);
    assert.equal(await page.locator('#nav-history').evaluate(n=>n.classList.contains('is-syncing')),false);
    assert.equal(await page.evaluate(()=>pollTimers().length),0);
    assert.doesNotMatch(await page.locator('#riot-key-connection').innerText(),/concluída/);
    assert.equal(await page.locator('#nav-history').evaluate(n=>n.classList.contains('is-sync-complete')),false);
   }
   await page.evaluate(async()=>{
    renderRiotSyncProgress(sample());let resolve;pending=new Promise(r=>resolve=r);const task=tick();
    selected='other';stopRiotSyncPolling();resolve(sample());await task;pending=null;
   });
   assert.equal(await page.locator('#nav-history').evaluate(n=>n.classList.contains('is-syncing')),false);
   assert.equal(await page.evaluate(()=>pollTimers().length),0);
   assert.equal(await page.evaluate(()=>requests.every(p=>p==='/api/riot/sync'||p==='/api/riot/connection')),true);
   assert.equal(await page.evaluate(()=>published>0),true);
   await page.evaluate(()=>{selected='fixture';document.documentElement.classList.add('native-window');renderRiotSyncProgress(sample())});
   assert.equal(await page.locator('#main-content > #riot-key-connection').isVisible(),true);
   assert.equal(await page.locator('#riot-key-connection').count(),1);
   assert.equal(await page.locator('.topbar').isVisible(),false);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,JSON.stringify(await page.evaluate(()=>[...document.querySelectorAll('body *')].filter(n=>n.getBoundingClientRect().right>innerWidth).map(n=>({id:n.id,cls:n.className,right:n.getBoundingClientRect().right})))));
   await page.evaluate(()=>renderRiotSyncProgress(sample({running:false,state:'complete',stored_count:210})));
   assert.equal(await page.locator('#main-content > #riot-key-connection').isVisible(),true);
   await page.evaluate(()=>{const id=riotSyncNoticeTimer;const timer=timers.get(id);timers.delete(id);timer.fn()});
   assert.equal(await page.locator('#main-content > #riot-key-connection').isVisible(),false);
   assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.45/D08.5.46: relógio estático, anel simétrico de 14px, check por 5s e contador preservado, topo, quatro abas em background, polling único, conclusão/erro/cancelamento, troca de conta, status da chave, movimento reduzido e 1440/800/480px.');
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
