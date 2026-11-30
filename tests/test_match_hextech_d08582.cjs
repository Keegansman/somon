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
  await page.clock.install({time:new Date('2026-11-21T12:00:00Z')});await page.clock.pauseAt(new Date('2026-11-21T12:01:00Z'));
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
   const roleRequests=[];function api(path,options){return new Promise(resolve=>roleRequests.push({path,options,resolve}))}
   function renderDraft(){renderMatchStage()}function renderSmartTab(){renderMatchStage()}
   ${cut('  function showView(', '  async function loadMatchupCatalog(')}
   ${cut('  let lastRealMatchReading =', '  const d07ExampleItems =')}
   ${cut('  $("match-ready-go").addEventListener', '  ["mode-demo", "mode-live"].forEach')}
   showView('home',{focus:true});
  `});

  const popup=page.locator('#match-ready-popup');
  async function ready(queue=420){await page.evaluate(queue=>{activeReading=false;state.app.mode='live';state.app.session_complete=false;state.client_session={available:true,fresh:true,phase:'Lobby',queue_id:queue};showView('home',{focus:true});state.client_session.phase='ReadyCheck';renderMatchStage()},queue)}
  async function accept(role){await page.evaluate(role=>{state.client_session.phase='ChampSelect';state.client_session.draft={allies:[{self:true,assignedPosition:role,champion_id:0}],enemies:[]};renderMatchStage()},role)}
  await page.evaluate(()=>{state.client_session.phase='Matchmaking';state.client_session.search_state='found';renderMatchStage()});
  await page.clock.runFor(3000);assert.equal(await page.locator('#match-ready-count').innerText(),'9');
  await page.evaluate(()=>{state.client_session.phase='ReadyCheck';renderMatchStage()});assert.equal(await page.locator('#match-ready-count').innerText(),'12','first ReadyCheck anchors local estimate after found');
  await ready();assert.equal(await page.locator('#match-ready-count').innerText(),'12');
  assert.match(await page.locator('#match-ready-source').innerText(),/local estimada/);
  assert.equal(Number(await page.locator('#match-ready-arc').getAttribute('stroke-dashoffset')),0);
  const ring=await page.locator('.match-ready-ring').boundingBox();assert.ok(Math.abs(ring.width-ring.height)<.1,'circular, not distorted');
  await page.clock.runFor(3000);assert.equal(await page.locator('#match-ready-count').innerText(),'9');
  assert.ok(Math.abs(Number(await page.locator('#match-ready-arc').getAttribute('stroke-dashoffset'))-25)<1);
  await page.evaluate(()=>renderMatchStage());assert.equal(await page.locator('#match-ready-count').innerText(),'9','poll does not restart local countdown');
  await page.evaluate(()=>{state.client_session.ready_check={remaining_seconds:6,duration_seconds:12};renderMatchStage()});
  assert.equal(await page.locator('#match-ready-count').innerText(),'6');assert.match(await page.locator('#match-ready-source').innerText(),/informado pelo cliente/);
  await page.clock.runFor(2000);await page.evaluate(()=>renderMatchStage());assert.equal(await page.locator('#match-ready-count').innerText(),'4','repeated remaining does not reset timer');
  await page.evaluate(()=>{state.client_session.ready_check.remaining_seconds=0;renderMatchStage()});assert.equal(await page.locator('#match-ready-count').innerText(),'0');
  await page.clock.runFor(2000);assert.equal(await popup.evaluate(n=>n.open),true,'zero is not acceptance or timeout proof');assert.equal(await page.evaluate(()=>currentView),'home');
  await page.evaluate(()=>{state.client_session.phase='Matchmaking';renderMatchStage()});assert.equal(await popup.evaluate(n=>n.open),false);await page.clock.runFor(2000);assert.equal(await page.evaluate(()=>currentView),'home');
  await ready();await accept('top');assert.equal(await popup.getAttribute('data-state'),'accepted');
  assert.equal(await page.locator('#match-ready-title').innerText(),'✓ Partida aceita!');assert.equal(await page.locator('#match-ready-role').innerText(),'Sua rota: Topo');
  assert.equal(await page.evaluate(()=>roleRequests.length),0,'known route needs no additional query');
  await page.clock.runFor(1499);assert.equal(await page.evaluate(()=>currentView),'home');await page.clock.runFor(1);assert.equal(await page.evaluate(()=>currentView),'dashboard');
  assert.equal(await popup.evaluate(n=>n.open),false);assert.equal(await page.locator('#draft-panel').isVisible(),true);assert.equal(await page.locator('#dashboard-title').evaluate(n=>n===document.activeElement),true);
  await page.evaluate(()=>{state.client_session.phase='Lobby';showView('history',{focus:true});state.client_session.phase='ChampSelect';renderMatchStage()});await page.clock.runFor(2000);
  assert.equal(await page.evaluate(()=>currentView),'history','no ReadyCheck observed, no inferred acceptance');assert.equal(await page.locator('#match-global-status').isVisible(),true);
  for(const [raw,label] of [['JUNGLE','Selva'],['middle','Meio'],['bottom','Atirador'],['utility','Suporte']])assert.equal(await page.evaluate(raw=>matchReadyRole({draft:{allies:[{self:true,role:raw}]}}),raw),'Sua rota: '+label);
  assert.equal(await page.evaluate(()=>matchReadyRole({draft:{allies:[{self:true,role:'AUTO',assignedPosition:'utility'}]}})),'Sua rota: Suporte');
  for(const queue of [450,2400]){await ready(queue);await accept('');assert.equal(await page.locator('#match-ready-role').innerText(),'Modo: ARAM');await page.clock.runFor(1500);assert.equal(await page.evaluate(()=>currentView),'dashboard')}
  await ready();await accept('');assert.match(await page.locator('#match-ready-role').innerText(),/ainda não informada/);
  assert.equal(await page.evaluate(()=>roleRequests.length),1);assert.equal(await page.evaluate(()=>roleRequests[0].path),'/api/preparation?mode=RIFT');
  await page.evaluate(()=>roleRequests[0].resolve({client:{available:true,phase:'ChampSelect',client_mode:'RIFT',role:'JUNGLE'}}));
  assert.equal(await page.locator('#match-ready-role').innerText(),'Sua rota: Selva');await page.clock.runFor(1500);assert.equal(await page.evaluate(()=>currentView),'dashboard');
  await ready();await accept('');await page.evaluate(()=>{state.client_session.phase='Matchmaking';renderMatchStage()});
  assert.equal(await popup.evaluate(n=>n.open),false);assert.equal(await page.evaluate(()=>roleRequests[1].options.signal.aborted),true);
  await page.evaluate(()=>roleRequests[1].resolve({client:{available:true,phase:'ChampSelect',client_mode:'RIFT',role:'TOP'}}));await page.clock.runFor(2000);
  assert.equal(await page.evaluate(()=>currentView),'home','cancelled response cannot redirect');assert.equal(await popup.evaluate(n=>n.open),false);
  await ready();await accept('top');await page.locator('#match-ready-close').click();await page.clock.runFor(2000);assert.equal(await page.evaluate(()=>currentView),'home','explicit close cancels delayed navigation');
  await page.evaluate(()=>renderMatchStage());assert.equal(await popup.evaluate(n=>n.open),false);
  await ready();await accept('top');await page.evaluate(()=>{state.app.mode='demo';renderMatchStage()});await page.clock.runFor(2000);assert.equal(await page.evaluate(()=>currentView),'home');assert.equal(await popup.evaluate(n=>n.open),false);
  await ready();await accept('top');await ready();await page.clock.runFor(2000);assert.equal(await page.evaluate(()=>currentView),'home','old acceptance cannot hijack new ReadyCheck');assert.equal(await popup.getAttribute('data-state'),'ready');
  await page.emulateMedia({reducedMotion:'reduce'});
  assert.equal(await popup.evaluate(n=>getComputedStyle(n).animationName),'none');assert.equal(await popup.evaluate(n=>getComputedStyle(n,'::before').animationName),'none');assert.equal(await page.locator('#match-ready-arc').evaluate(n=>getComputedStyle(n).transitionDuration),'0s');
  await accept('top');assert.equal(await popup.evaluate(n=>getComputedStyle(n).animationName),'none');await page.clock.runFor(1500);assert.equal(await page.evaluate(()=>currentView),'dashboard');
  await ready();await page.evaluate(()=>{state.client_session.ready_check={remaining_seconds:-3};state.client_session.elapsed_seconds=99;renderMatchStage()});assert.equal(await page.locator('#match-ready-count').innerText(),'12','invalid and queue elapsed ignored');
  await page.clock.runFor(13000);assert.equal(await page.locator('#match-ready-count').innerText(),'0');assert.equal(await page.evaluate(()=>currentView),'home');
  const box=await popup.boundingBox();assert.ok(box.x>=0&&box.x+box.width<=width+1);assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.82: deterministic local/client countdown, no reset/zero inference, exact 1500ms transition, assigned roles/ARAM, read-only role fallback/cancellation/late response, no stale redirect, reduced motion and 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
