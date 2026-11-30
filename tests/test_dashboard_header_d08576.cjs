'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1100},timezoneId:'UTC'}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>r.abort());
  await page.setContent(html);const home=await page.locator('#view-home').innerHTML();await page.setContent('<main class="home-view" style="padding:12px;width:100%;box-sizing:border-box">'+home+'</main>');await page.addStyleTag({content:css});
  await page.addScriptTag({content:`
   const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
   let riotAccounts={selected_id:'p',profiles:[{id:'p',riot_id:'Nome do jogador#TAG',region:'BR1',profile_icon:{state:'ready',summoner_level:958}}]},riotAccountsRequest=0,dashboardAccountState='ready',dashboardPreview=false;
   let homeMatchProfile='p',homeMatchSerial=0,homeMatchLoading=false,homeMatchData={profile_id:'p',matches:[],stored:{last_success:'2026-11-20T12:34:00Z'}};
   let homeFullHistory=null,homeFullHistoryAt=0,homeBackfill=null,homeRankProfile=null,homeRankData=null,homeRankNextCheck=0;
   let homeRefreshSerial=0,homeRefreshBusy=false,homeRefreshPending=null;const homeRefreshLastSuccess=new Map();
   let hold=false,releaseProfile=null,fail=false;const requests=[];
   function selectedRiotProfile(a){return a.profiles.find(p=>p.id===a.selected_id)||null}
   function refreshHomeProfileRole(){}function renderHomeMatches(){}function publishNativeHeaderIdentity(){}function refreshHomeExtended(){}function syncHomeMatches(){}
   function homeMatchRows(rows,id){return (rows||[]).filter(r=>r.profile_id===id)}function riotAccountChanged(a,b){return a.selected_id!==b.selected_id}function applyRiotAccounts(a){riotAccounts=a}
   function api(url,opts){requests.push({url,opts});if(url==='/api/riot-profiles'){if(fail)return Promise.reject(Error('Sem conexão com a Riot.'));if(hold)return new Promise(resolve=>releaseProfile=()=>resolve(riotAccounts));return Promise.resolve(riotAccounts)}
    const results={'/api/riot/history':{profile_id:'p',matches:[],history_available:true,sync:{},stored:{last_success:new Date().toISOString()}},'/api/riot/dashboard-history':{profile_id:'p',stored_count:545,groups:{all:{count:545}}},'/api/riot/rank':{profile_id:'p',state:'ready',entries:{}},'/api/riot/history-backfill':{profile_id:'p',state:'idle'},'/api/riot/connection':{configured:true,available:true}};return Promise.resolve(results[url])}
   ${cut('  function riotApiFailureMessage(', '  function homeMatchKda(')}
   ${cut('  function refreshHomeFeedback(', '  function closeEvolutionExplorer(')}
   ${cut('  function renderHomeDashboard(', '  function cancelRiotAccountReads(')}
   $('home-refresh').addEventListener('click',updateHomeDashboard);
   ${cut('  $("home-preview-toggle").addEventListener', '  $("home-trend-more").addEventListener')}
   $('home-year-tabs').append(Object.assign(document.createElement('button'),{textContent:'Geralzão (Tudo)'}),Object.assign(document.createElement('button'),{textContent:'2026'}));
   renderHomeDashboard();
  `});
  assert.equal(await page.locator('#home-title').innerText(),'Visão geral');assert.equal(await page.locator('#home-subtitle').innerText(),'Seu desempenho no League of Legends');
  assert.equal(await page.locator('#home-title').evaluate(n=>getComputedStyle(n).fontSize),'24px');assert.equal(await page.locator('#home-title').evaluate(n=>getComputedStyle(n).color),'rgb(245, 247, 250)');
  assert.equal(await page.locator('#home-subtitle').evaluate(n=>getComputedStyle(n).fontSize),'12.5px');
  assert.equal(await page.locator('#home-profile-name').innerText(),'Nome do jogador');assert.equal(await page.locator('#home-profile-level').innerText(),'958');
  assert.equal(await page.locator('.dv-heading #home-mode-label,.dv-heading #home-preview-toggle').count(),0);
  assert.equal(await page.locator('#home-preview-toggle').isVisible(),false);assert.equal(await page.locator('#home-mode-label').isVisible(),false);
  assert.equal(await page.locator('#home-sync-label').innerText(),'● Dados sincronizados');assert.equal(await page.locator('#home-refresh-status').innerText(),'Última atualização: 20/11 às 12:34');
  assert.equal(await page.locator('#home-sync-label').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
  assert.equal(await page.locator('.home-sync-cluster').evaluate(n=>getComputedStyle(n).borderRadius),'10px');assert.equal(await page.locator('#home-refresh').evaluate(n=>getComputedStyle(n).borderRadius),'8px');
  assert.match(await page.locator('#home-refresh').evaluate(n=>getComputedStyle(n).backgroundImage),/linear-gradient/);
  const filters=await page.locator('.home-global-filters').innerText();assert.match(filters,/Geral \(Tudo\).*Solo\/Duo.*Flex.*Normal.*ARAM/s);assert.match(filters,/Geralzão.*2026/s);
  const heading=await page.locator('.dv-heading').boundingBox(),filterBox=await page.locator('.home-global-filters').boundingBox();assert.ok(filterBox.y>=heading.y+heading.height);
  await page.evaluate(()=>hold=true);await page.locator('#home-refresh').focus();await page.keyboard.press('Enter');await page.waitForFunction(()=>releaseProfile!==null);
  assert.equal(await page.locator('#home-refresh').isDisabled(),true);assert.equal(await page.locator('#home-refresh-label').innerText(),'Atualizando…');assert.equal(await page.locator('#home-sync-label').innerText(),'● Atualizando dados…');
  await page.locator('#home-refresh').dispatchEvent('click');assert.equal(await page.evaluate(()=>requests.filter(r=>r.url==='/api/riot-profiles').length),1);
  await page.evaluate(()=>{hold=false;releaseProfile()});await page.waitForFunction(()=>!homeRefreshBusy);
  assert.equal(await page.locator('#home-refresh').isEnabled(),true);assert.equal(await page.locator('#home-sync-label').innerText(),'● Dados sincronizados');assert.match(await page.locator('#home-refresh-status').innerText(),/Última atualização: \d{2}\/\d{2} às \d{2}:\d{2}/);
  assert.equal(await page.locator('#home-title').innerText(),'Visão geral');
  await page.locator('#home-sync-label').click();assert.match(await page.locator('#home-refresh-detail').innerText(),/545 registros locais.*atualização concluída/);await page.locator('#home-sync-label').click();
  await page.evaluate(()=>{homeMatchData.sync={profile_id:'p',running:true,processed:12};renderRiotSyncProgress(homeMatchData);renderHomeDashboard()});
  assert.equal(await page.locator('#home-sync-label').innerText(),'● Atualizando dados…','consulta em background não perde seu estado ao renderizar perfil');
  assert.equal(await page.locator('#home-refresh').isEnabled(),true,'não altera o bloqueio do fluxo manual');
  await page.evaluate(()=>renderRiotSyncProgress({profile_id:'other',sync:{profile_id:'other',state:'complete',stored_count:999}}));
  assert.equal(await page.locator('#home-sync-label').innerText(),'● Atualizando dados…');
  await page.evaluate(()=>{homeMatchData.sync={profile_id:'p',state:'complete',running:false,stored_count:545};renderRiotSyncProgress(homeMatchData)});
  assert.equal(await page.locator('#home-sync-label').innerText(),'● Dados sincronizados');
  await page.evaluate(()=>fail=true);await page.locator('#home-refresh').click();await page.waitForFunction(()=>!homeRefreshBusy);
  assert.equal(await page.locator('#home-sync-label').innerText(),'● Atualização incompleta');assert.equal(await page.locator('#home-sync-label').evaluate(n=>getComputedStyle(n).color),'rgb(250, 140, 150)');
  await page.locator('#home-sync-label').focus();await page.keyboard.press('Enter');assert.match(await page.locator('#home-refresh-detail').innerText(),/Sem conexão.*Dados anteriores preservados/);
  for(const n of await page.locator('.dv-heading,.home-sync-cluster,.home-global-filters').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await page.locator('#home-sync-label').click(); // Close the requested details before using the preview controls below.
  await page.evaluate(()=>{dashboardPreview=true;renderHomeDashboard()});assert.equal(await page.locator('#home-preview-toggle').isVisible(),true);assert.match(await page.locator('#home-mode-label').innerText(),/PRÉVIA VISUAL/);
  await page.locator('#home-preview-toggle').click();assert.equal(await page.locator('#home-real').isVisible(),true);assert.equal(await page.locator('#home-title').innerText(),'Visão geral');
  assert.equal(await page.locator('.home-global-filters').innerText(),filters,'filtros preservados');assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.76: título fixo/perfil, status/data/detalhes, clique e loading sem duplicação, erro/teclado, prévia isolada, filtros e 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
