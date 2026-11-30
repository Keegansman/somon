'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const src=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>r.abort());
  await page.setContent(html);await page.addStyleTag({content:css});
  await page.addScriptTag({content:`
   const $=id=>document.getElementById(id),setText=(id,t)=>{if($(id).textContent!==t)$(id).textContent=t};
   let connected=true,stopped=false,currentView='home',activeReading=false,draftDemoScene=null,draftBrowseOpen=false,draftManualChampion=null;
   let state={app:{mode:'live',connection:'waiting',match_session:'one'},client_session:{available:true,fresh:true,phase:'Lobby'}};
   const currentMatchPanel=()=>activeReading ? {fields:{time:120}} : null,playersCurrent=()=>activeReading,observedPlayers=()=>[],exactPlayerProfile=()=>null;
   const clientSessionView=()=>({heading:'Solo/Duo',elapsed:'0:42'});
   let homeScoreboard=null,matchupGuideRequest=null,matchupChampionEntry=null,homeChampionHistoryRequest=null;
   const quickBuildViews=new WeakMap();
   function clearMatchupStatistics(){}function clearPreparationPersonal(){}function closeEvolutionExplorer(){}function closeMasteryExplorer(){}
   function closeHomeChampionsExplorer(){}function renderOfficialHistory(){}function closeHomeTrendExplorer(){}function syncHomeMatches(){}
   function openPreparation(){}function openChampionMatchups(){}function loadMatchupCatalog(){}function loadRiotAccounts(){}function loadRiotConnection(){}
   function loadOfficialHistory(){}function stopPreparationPolling(){}function syncPlayerProfiles(){}function renderPlayers(){}
   function api(){return Promise.resolve({client:{available:false}})}
   function renderDraft(){renderMatchStage()}function renderSmartTab(){renderMatchStage()}
   ${cut('  function showView(', '  async function loadMatchupCatalog(')}
   ${cut('  let lastRealMatchReading =', '  const d07ExampleItems =')}
   ${cut('  $("match-ready-go").addEventListener', '  ["mode-demo", "mode-live"].forEach')}
   showView('home',{focus:true});
  `});
  assert.equal(await page.locator('#match-global-status').isVisible(),false);
  assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),false);
  await page.evaluate(()=>{state.client_session.phase='ReadyCheck';showView('matchups',{focus:true})});
  assert.equal(await page.evaluate(()=>currentView),'dashboard','removed route resolves to integrated match view');
  assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),false,'no outside-view popup after redirect');
  for(const view of ['home','history','builds','settings','riot-profile']){
   await page.evaluate(view=>{state.client_session.phase='Lobby';showView(view,{focus:true});state.client_session.phase='ReadyCheck';renderMatchStage()},view);
   assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),true,view);
   assert.equal(await page.locator('#match-ready-title').innerText(),'Partida encontrada!');
   assert.match(await page.locator('#match-ready-description').innerText(),/Confirme no cliente/);
   assert.equal(await page.locator('#match-ready-go').evaluate(n=>n===document.activeElement),true);
   assert.equal(await page.locator('#match-global-status').isVisible(),false);
   const box=await page.locator('#match-ready-popup').boundingBox();assert.ok(box.x>=0&&box.x+box.width<=width+1);
   await page.locator('#match-ready-close').click();
   assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),false);
   assert.equal(await page.evaluate(view=>document.activeElement.id===(view==='riot-profile'?'settings':view)+'-title',view),true,'focus restored to the canonical destination');
   await page.evaluate(()=>{renderMatchStage();renderMatchStage()});assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),false,'dismissed once per ReadyCheck');
   await page.evaluate(()=>{state.client_session.phase='Matchmaking';renderMatchStage();state.client_session.phase='ReadyCheck';renderMatchStage()});
   await page.locator('#match-ready-go').click();
   assert.equal(await page.evaluate(()=>currentView),'dashboard');assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),false);
   assert.equal(await page.locator('#dashboard-title').evaluate(n=>n===document.activeElement),true);
  }
  await page.evaluate(()=>{state.client_session.phase='Lobby';showView('home',{focus:true});state.client_session.phase='ReadyCheck';renderMatchStage()});
  assert.equal(await page.locator('#match-ready-popup').evaluate(n=>getComputedStyle(n).animationName),'match-ready-halo');
  await page.emulateMedia({reducedMotion:'reduce'});assert.equal(await page.locator('#match-ready-popup').evaluate(n=>getComputedStyle(n).animationName),'none');await page.emulateMedia({reducedMotion:'no-preference'});
  await page.keyboard.press('Escape');assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),false);await page.evaluate(()=>renderMatchStage());assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),false);
  await page.evaluate(()=>{state.client_session.phase='Lobby';renderMatchStage();state.client_session.phase='ReadyCheck';renderMatchStage();state.client_session.phase='ChampSelect';renderMatchStage()});
  assert.equal(await page.locator('#match-ready-popup').getAttribute('data-state'),'accepted');
  await page.waitForFunction(()=>currentView==='dashboard');
  assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),false,'confirmation closes and navigates');
  await page.evaluate(()=>showView('home',{focus:true}));
  assert.equal(await page.locator('#match-global-status').isVisible(),true);assert.match(await page.locator('#match-global-label').innerText(),/Seleção/);
  await page.locator('#match-global-go').click();assert.equal(await page.evaluate(()=>currentView),'dashboard');assert.equal(await page.locator('#match-global-status').isVisible(),false);
  assert.equal(await page.locator('#match-stage-bar').evaluate(n=>getComputedStyle(n).marginTop),'14px');
  await page.evaluate(()=>{state.client_session.phase='InProgress';activeReading=true;state.snapshot={map_number:11,game_time:120};showView('history',{focus:true})});
  assert.equal(await page.locator('#match-global-status').isVisible(),true);assert.equal(await page.locator('#match-global-label').innerText(),'Partida em andamento');
  await page.evaluate(()=>{state.app.session_complete=true;state.client_session.phase='EndOfGame';renderMatchStage()});
  assert.equal(await page.locator('#view-dashboard').getAttribute('data-final-reading'),'true');assert.equal(await page.locator('#match-global-status').isVisible(),false,'retained final is not live');
  await page.evaluate(()=>{state.app.mode='demo';state.client_session.phase='ReadyCheck';renderMatchStage()});assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),false);assert.equal(await page.locator('#match-global-status').isVisible(),false);
  await page.evaluate(()=>{state.app.mode='live';state.app.session_complete=false;state.client_session.phase='ReadyCheck';renderMatchStage()});
  await page.evaluate(()=>{state.client_session.fresh=false;renderMatchStage()});assert.equal(await page.locator('#match-ready-popup').evaluate(n=>n.open),false,'stale client closes popup');
  await page.evaluate(()=>{activeReading=false;state.client_session.phase='Lobby';state.client_session.fresh=true;renderMatchStage()});
  assert.equal(await page.locator('#match-global-status').isVisible(),false);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,'page width '+width);
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.81: all outside views, ReadyCheck/dismiss/new cycle/ESC/focus/auto-close/navigation, Draft/live/final/Demo/stale, reduced motion, 14px and 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
