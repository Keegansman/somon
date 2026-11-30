'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const src=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1100}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>r.abort());
  await page.setContent(html);const globalMarkup=await page.locator('#match-global-status').evaluate(n=>n.outerHTML)+await page.locator('#match-ready-popup').evaluate(n=>n.outerHTML);const markup=await page.locator('#view-dashboard').innerHTML();await page.setContent(globalMarkup+'<main class="workspace" style="padding:12px;width:100%;box-sizing:border-box"><p id="last-read-status" class="last-read stale">Última leitura bem-sucedida · informação antiga</p><section id="view-dashboard">'+markup+'</section></main><button id="nav-draft-intelligent" hidden></button><button id="open-draft-demo" hidden></button>');await page.addStyleTag({content:css});
  await page.addScriptTag({content:`
   const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
   function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
   const formatNumber=new Intl.NumberFormat('pt-BR'),formatDecimal=new Intl.NumberFormat('pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1});
   const roleNames={TOP:'Topo',JUNGLE:'Caçador',MID:'Meio',ADC:'Atirador',SUPPORT:'Suporte'},d07RoleLabels=roleNames;
   let connected=true,stopped=false,currentView='dashboard',fresh=false,playerProfiles=null,d07DemoPlanScene='matchup',draftDemoScene=null,draftBrowseOpen=false,preparationPlanning=false;
   const actions=[],requests=[];let tabPanel=null;
   const state={server_time:100,settings:{health_threshold:30},app:{mode:'live',connection:'waiting',match_session:'one',last_read_at:100},snapshot:null,client_session:null,purchase_guide:null,draft_plan_catalog:{plans:[{scene:'matchup',mode:'RIFT',role:'TOP',ownId:58,opponentId:24,ownName:'Renekton',opponentName:'Jax',buildOptions:[{coreIds:[6692,3071],core:['Eclipse','Cutelo Negro']}]}]}};
   const roles=['TOP','JUNGLE','MID','ADC','SUPPORT'];
   const players={ally:roles.map((role,i)=>({role,observed_role:role,champion:i?'Aliado '+i:'Renekton',champion_id:58+i,self:i===0,level:8,cs:80,kills:2,deaths:1,assists:3,items_available:true,items:[{id:1001,name:'Botas',slot:0,count:1}]})),enemy:roles.map((role,i)=>({role,champion:i?'Inimigo '+i:'Jax',champion_id:24+i,level:7,cs:71,kills:1,deaths:2,assists:3,items_available:true,items:[]}))};
   const currentMatchPanel=()=>tabPanel,playersCurrent=()=>fresh,observedPlayers=team=>players[team];
   const championCatalogEntry=(player,catalog)=>catalog?.find(row=>row.id===player.champion_id)||null,playerChampion=p=>p.champion;
   const exactPlayerProfile=()=>({ranked:{available:true,tier:'GOLD',division:'IV'}}),rosterNumber=v=>v==null?'—':String(v);
   function gameIcon(url,name){const n=element('span','game-icon'),img=element('img');img.src=url;img.alt=name||'';n.title=name||'';n.append(img);return n}
   function championPortrait(p,cls=''){const n=element('span','champion-portrait '+cls),img=element('img');img.src='/assets/game/champion/'+p.champion_id+'.png';img.alt=p.champion;n.append(img);return n}
   const d07Art=()=>element('img'),icon=()=>element('svg'),d07OpenPreparation=()=>element('button','','Abrir Preparação'),d07Briefing=()=>element('p','','Plano revisado'),d07PlanLoadout=()=>element('p','','Runas e build'),draftPlanSection=(label,...content)=>{const n=element('details');n.append(element('summary','',label),...content);return n};
   function refreshPreparationFavorite(){}function togglePreparationFavorite(){}function renderDraft(){}function renderDraftQuickPreparation(){}function renderDraftComposition(){}function renderOwnChampionPortrait(){}function renderChart(){}
   function showView(name){actions.push(name)}function api(url){requests.push(url);return new Promise(()=>{})}
   ${cut('  function numeric(', '  function itemIcon(').includes('function numeric') ? cut('  function numeric(', '  function createdDate(') : ''}
   ${cut('  function championNameKey(', '  function championCatalogEntry(')}
   ${cut('  function gameAsset(', '  function gameIcon(')}
   ${cut('  function finalBuildEntries(', '  function editorialItemName(')}
   ${cut('  function d07Rank(', '  const draftDemoScenes')}
   ${cut('  let quickBuildCatalog,', '  let coachContextKey')}
   ${cut('  function clientSessionView(', '  const lastDraftRender')}
   ${cut('  function renderClientSession(', '  function clientSessionConnectionLabel(')}
   ${cut('  function renderSnapshot(', '  function canShowComparison(')}
   let objectivesSignature='',alertsSignature='',knownAlertIds=new Set();const alertKinds=['health','gold','vision','objectives','milestones'],kindIcons={};
   ${cut('  function renderAlerts(', '  function renderNotifications(')}
   quickBuildCatalog=null;
   function renderPurchaseOverlayControls(){}function purchasePlanSource(){return 'Plano do guia existente'}
   ${cut('  function renderPurchaseGuide(', '  function preparationEligibility(')}
   $('mode-demo').disabled=false;$('mode-live').disabled=false;
   $('mode-demo').addEventListener('click',()=>{state.app.mode='demo';state.app.connection='demo';activate()});
   ${cut('  $("live-demo-shortcut").addEventListener', '  ["mode-demo", "mode-live"].forEach')}
   $('purchase-choose-build').disabled=false;$('purchase-choose-build').addEventListener('click',()=>showView('builds'));
   document.querySelectorAll('[data-go]').forEach(n=>n.addEventListener('click',()=>showView(n.dataset.go)));
   function activate(){fresh=true;state.snapshot={map_number:11,game_mode:'CLASSIC',game_time:240,team_kills:4,enemy_kills:3,player:{team:'CHAOS',champion:'Renekton',role:'TOP'},objective_totals:{'Dragão abatido':{CHAOS:1,ORDER:0},'Arauto abatido':{CHAOS:0,ORDER:0},'Torre destruída':{CHAOS:2,ORDER:1}}};tabPanel={fields:{gold:1800,kills:2,deaths:1,assists:3,cs:80,cs_per_min:6.5,time:240,level:8,health:80},tab:{equipment_prices:{1001:300},own_riot_id:'Self#TEST'}};state.app.connection=state.app.mode==='demo'?'demo':'connected';state.purchase_guide={available:true,champion:'Renekton',role:'TOP',gold:1800,editorial_core:[{id:6692,name:'Eclipse'}],target:{id:6692,name:'Eclipse',remaining_cost:1500,affordable:true},affordable:[{id:1036,name:'Espada Longa',cost:350}],inventory_full:false};tick()}
   function tick(){renderClientSession();renderSnapshot();renderSmartTab()}
   tick();
  `});
  assert.deepEqual(errors,[]);
  assert.equal(await page.locator('#waiting-guide').isVisible(),true);assert.match(await page.locator('#waiting-guide h2').innerText(),/Pronto para acompanhar/);
  assert.equal(await page.locator('#live-workspace').isVisible(),false);assert.equal(await page.locator('#tab-rosters').isVisible(),false);assert.equal(await page.locator('#client-session-panel').isVisible(),false);
  await page.evaluate(()=>{state.client_session={available:true,fresh:true,phase:'Lobby',queue_id:420,ranked_confirmed:true,queue_type:'ranked_solo_duo',party_size:2,party_status:'duo'};tick()});
  assert.equal(await page.locator('#client-session-panel').isVisible(),true);assert.match(await page.locator('#client-session-heading').innerText(),/dupla/);
  await page.locator('#live-demo-shortcut').click();assert.equal(await page.evaluate(()=>state.app.mode),'demo');
  assert.equal(await page.locator('#waiting-guide').isVisible(),false);assert.equal(await page.locator('#tab-rosters .d07-tab-player').count(),10);assert.equal(await page.locator('#tab-equipment').isVisible(),true);
  assert.equal(await page.locator('#tab-equipment .d07-lane').count(),5);assert.equal(await page.locator('#client-session-panel').isVisible(),false);
  await page.evaluate(()=>{state.app.mode='live';state.client_session.phase='InProgress';activate()});
  assert.equal(await page.locator('.live-purchase-state').innerText(),'✓ Já dá para comprar');
  assert.equal(await page.locator('#game-time').innerText(),'4:00');assert.equal(await page.locator('#stat-kda').innerText(),'2 / 1 / 3');
  assert.equal(await page.locator('#stat-cspm').innerText(),'6,5');assert.equal(await page.locator('#live-objectives').isVisible(),false);
  const equipment=await page.locator('#tab-equipment').boundingBox(),rosters=await page.locator('#tab-rosters').boundingBox(),purchase=await page.locator('.live-purchase-panel').boundingBox();
  assert.ok(equipment.y+equipment.height<=rosters.y+1);
  if(width>960){assert.ok(Math.abs(purchase.y-rosters.y)<2);assert.ok(rosters.height<=750,'dez jogadores compactos');assert.ok(purchase.y<500,'próxima compra visível no início da ficha');}
  await page.evaluate(()=>{state.alerts=Array.from({length:15},(_,i)=>({id:i,kind:'objectives',title:'Objetivo observado',text:'Evento confirmado na sessão',game_time:240+i}));renderAlerts()});
  assert.equal(await page.locator('#alert-feed .alert-item').count(),15);assert.equal(await page.locator('#alert-feed').isVisible(),true);
  assert.ok(await page.locator('#alert-feed').evaluate(n=>n.clientHeight<=230));
  await page.evaluate(()=>{state.purchase_guide.editorial_context_message='A função da partida ainda não foi confirmada.';renderSmartTab()});assert.equal(await page.locator('#live-next-content .live-next-item').count(),0);assert.match(await page.locator('#live-next-content').innerText(),/não foi confirmada/);
  await page.evaluate(()=>{delete state.purchase_guide.editorial_context_message;renderLiveMatchWorkspace(true,false,false,false,{planned:[],message:'O plano editado não tem ordem de compra validada.'},tabPanel)});assert.equal(await page.locator('#live-next-content .live-next-item').count(),0);assert.match(await page.locator('#live-next-content').innerText(),/não tem ordem/);
  await page.evaluate(()=>renderSmartTab());
  assert.equal(await page.locator('#stat-gold').innerText(),'1.800 g');assert.equal(await page.locator('#tab-rosters .is-self').count(),1);
  assert.equal(await page.locator('#tab-rosters .is-self').evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(11, 42, 54)');
  await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').nth(1).click();assert.match(await page.locator('#tab-comparison').innerText(),/Aliado 1.*Inimigo 1/s);
  assert.equal(await page.evaluate(()=>tabPreparationSubject().id),25);
  await page.locator('#tab-rosters .d07-tab-player.is-self').click();assert.equal(await page.evaluate(()=>document.activeElement.id),'tab-own-purchase');assert.equal(await page.locator('#live-purchase-components').isVisible(),false);assert.equal(await page.locator('#purchase-options').isVisible(),true);assert.match(await page.locator('#purchase-options').innerText(),/Espada Longa/);assert.equal(await page.locator('#tab-quick-build-details').evaluate(n=>n.open),false);assert.equal(await page.locator('.live-purchase-panel .d07-open-preparation').count(),0);assert.equal(await page.locator('.live-purchase-panel > [data-go=builds]').count(),0);

  assert.equal(await page.locator('#tab-layout').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),width>960?2:1);
  await page.evaluate(()=>{tabPanel.fields.gold=500;renderSmartTab()});assert.equal(await page.locator('.live-purchase-state').innerText(),'Faltam 1.000g');
  await page.evaluate(()=>{state.purchase_guide.inventory_full=true;renderSmartTab()});assert.equal(await page.locator('.live-purchase-state').innerText(),'Sem vaga no inventário');
  await page.locator('#purchase-choose-build').click();assert.equal(await page.evaluate(()=>actions.at(-1)),'builds');
  await page.evaluate(()=>{state.purchase_guide.inventory_full=false;tabPanel.fields.gold=null;state.purchase_guide.gold=1800;renderSmartTab()});assert.equal(await page.locator('.live-purchase-state').innerText(),'Saldo ou custo indisponível');
  await page.evaluate(()=>{state.snapshot.map_number=12;state.snapshot.game_mode='KIWI';state.client_session.queue_id=2400;renderSmartTab()});
  assert.equal(await page.locator('#tab-rosters .d07-tab-player').count(),10);assert.equal(await page.locator('#tab-equipment .d07-lane').count(),5);
  assert.ok((await page.locator('#tab-equipment .d07-lane .d07-delta').allTextContents()).every(value=>value==='—'),'ARAM não inventa pareamento por função');
  await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').first().click();assert.equal(await page.evaluate(()=>tabPreparationSubject().mode),'ARAM');assert.equal(await page.evaluate(()=>tabPreparationSubject().id),24);

  assert.equal(await page.locator('#coach-resource-usage').count(),0,'diagnóstico saiu desta aba');
  for(const id of ['players-panel','opponents-panel','lane-reading-content'])assert.equal(await page.locator('#'+id).isVisible(),false,'legado fora da visão principal');
  for(const n of await page.locator('#view-dashboard,#tab-layout,#tab-equipment,#tab-rosters,.live-action-column').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await page.evaluate(()=>{state.client_session.phase='EndOfGame';tick()});assert.equal(await page.locator('#live-workspace').isVisible(),true);assert.equal(await page.locator('#match-final-notice').isVisible(),true);
  const finalRows=await page.locator('#tab-rosters').innerText(),finalKda=await page.locator('#stat-kda').innerText();
  await page.evaluate(()=>{globalThis.restoreFinalFixture=JSON.parse(JSON.stringify({snapshot:state.snapshot,panel:tabPanel,guide:state.purchase_guide,alerts:state.alerts}));state.snapshot=null;tabPanel=null;state.purchase_guide=null;state.alerts=[];state.app.session_complete=true;fresh=false;tick();renderPurchaseGuide();renderAlerts();renderObjectives()});
  assert.equal(await page.locator('#tab-rosters').innerText(),finalRows);assert.equal(await page.locator('#stat-kda').innerText(),finalKda);
  assert.equal(await page.locator('#tab-rosters .d07-tab-player').count(),10);assert.equal(await page.locator('#tab-equipment .d07-lane').count(),5);
  assert.match(await page.locator('#tab-score').getAttribute('title'),/encerrada.*leitura final/);assert.match(await page.locator('#purchase-options').innerText(),/Espada Longa/);
  assert.equal(await page.locator('#alert-feed .alert-item').count(),15);
  assert.equal(await page.locator('#last-read-status').isVisible(),false);
  await page.locator('#match-final-clear').click();assert.equal(await page.locator('#live-workspace').isVisible(),false);assert.equal(await page.locator('#waiting-guide').isVisible(),true);assert.equal(await page.locator('#match-final-notice').isVisible(),false);
  await page.evaluate(()=>{tick()});assert.equal(await page.locator('#live-workspace').isVisible(),false,'clear persists on next ended poll');
  await page.evaluate(()=>{state.snapshot=restoreFinalFixture.snapshot;tabPanel=restoreFinalFixture.panel;state.purchase_guide=restoreFinalFixture.guide;state.alerts=restoreFinalFixture.alerts;state.app.session_complete=false;state.client_session.phase='InProgress';fresh=true;tick()});

  await page.evaluate(()=>{fresh=false;state.client_session.phase='GameStart';state.app.connection='connected';tick()});assert.match(await page.locator('#live-waiting-title').innerText(),/carregando/);
  await page.evaluate(()=>{fresh=false;state.app.connection='disconnected';tick()});assert.equal(await page.locator('#live-workspace').isVisible(),false);assert.equal(await page.locator('#waiting-guide').isVisible(),true);
  // D08.5.79: real outer Draft renderer + real TAB renderer, isolated inner profile fixtures.
  await page.addScriptTag({content:`
   let preparationClient=null,preparationClientUpdatedAt=0,draftProfilePick=null,draftProfileKey='',draftPersonalRequest=null,draftManualChampion=null;
   const lastDraftRender={allies:[],enemies:[]};
   function syncDraftPlanCatalog(){} function clearDraftDetail(){} function renderDraftChampionSelector(){} function markDraftProfilePick(){} function renderDraftCandidateDetail(){}
   function draftDemoSceneFor(key){return key ? {own:{champion_id:58,name:'Renekton'},opponent:{champion_id:24,name:'Jax'},role:'TOP',mode:'RIFT',status:'Dados simulados'} : null}
   function d07DemoDraftTeam(lead,side){return players[side==='allies'?'ally':'enemy'].map(p=>({...p,name:p.champion}))}
   function selectDraftCandidates(){return []}
   function renderDraftTeam(side,slots){const target=$('draft-'+side);target.replaceChildren(...slots.map(p=>{const n=element('button','draft-pick',p.champion||p.name);n.append(championPortrait(p));return n}))}
   function renderDraftProfile(){const target=$('draft-profile');if(!target.childElementCount)target.append(element('h3','','Meu desempenho'),element('p','','Maestria e Plano de Confronto'))}
   ${cut('  function renderDraft() {','  function markDraftProfilePick()')}
  `});
  async function expectStage(stage,visible){
   assert.equal(await page.locator('#view-dashboard').getAttribute('data-stage'),stage);
   assert.equal(await page.locator('#match-stages [aria-current="step"]').count(),1);
   assert.equal(await page.locator('#match-stages [aria-current="step"]').getAttribute('data-match-stage'),stage);
   for(const id of ['waiting-guide','draft-panel','live-workspace'])assert.equal(await page.locator('#'+id).isVisible(),id===visible,stage+': exclusive '+id);
   assert.equal(await page.locator('#mode-demo').isVisible(),true);
   assert.equal(await page.locator('#mode-live').isVisible(),true);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,stage+' page width '+width);
  }
  await page.evaluate(()=>{state.client_session.phase='Lobby';fresh=true;tick()});await expectStage('lobby','waiting-guide');
  assert.equal(await page.locator('#client-session-panel').isVisible(),true);
  await page.evaluate(()=>{state.client_session.phase='Matchmaking';state.client_session.search_state='searching';state.client_session.elapsed_seconds=42;tick()});await expectStage('queue','waiting-guide');
  assert.match(await page.locator('#live-waiting-title').innerText(),/Buscando/);assert.equal(await page.locator('#client-session-panel').isVisible(),false);
  assert.equal(await page.locator('.guide-icon').evaluate(n=>getComputedStyle(n,'::after').animationName),'match-search-spin');
  assert.equal(await page.locator('#match-stages [aria-current="step"]').evaluate(n=>getComputedStyle(n,'::after').animationName),'match-stage-glow');
  await page.emulateMedia({reducedMotion:'reduce'});
  assert.equal(await page.locator('.guide-icon').evaluate(n=>getComputedStyle(n,'::after').animationName),'none');
  await page.emulateMedia({reducedMotion:'no-preference'});

  await page.evaluate(()=>{state.client_session.search_state='found';tick()});await expectStage('ready','waiting-guide');
  await page.evaluate(()=>{state.client_session.phase='ReadyCheck';tick()});await expectStage('ready','waiting-guide');assert.match(await page.locator('#live-waiting-detail').innerText(),/Confirme no cliente/);
  assert.equal(await page.locator('#waiting-guide').evaluate(n=>getComputedStyle(n).animationName),'match-found-glow');
  await page.emulateMedia({reducedMotion:'reduce'});
  assert.equal(await page.locator('#waiting-guide').evaluate(n=>getComputedStyle(n).animationName),'none');
  assert.equal(await page.locator('#match-stages [aria-current="step"]').evaluate(n=>getComputedStyle(n,'::after').animationName),'none');
  await page.emulateMedia({reducedMotion:'no-preference'});

  await page.evaluate(()=>{state.client_session.phase='ChampSelect';state.client_session.draft={allies:players.ally,enemies:players.enemy};tick()});await expectStage('selection','draft-panel');
  assert.equal(await page.locator('#draft-allies .draft-pick').count(),5);assert.equal(await page.locator('#draft-enemies .draft-pick').count(),5);
  await page.evaluate(()=>{state.client_session.phase='GameStart';fresh=false;tick()});await expectStage('match','waiting-guide');
  await page.evaluate(()=>{state.client_session.phase='InProgress';activate()});await expectStage('match','live-workspace');
  assert.equal(await page.locator('#tab-rosters .d07-tab-player').count(),10);
  await page.evaluate(()=>{state.app.mode='demo';draftDemoScene='test';tick()});await expectStage('selection','draft-panel');
  await page.evaluate(()=>{draftDemoScene=null;tick()});await expectStage('match','live-workspace');
  await page.evaluate(()=>{state.app.mode='live';state.client_session.phase='EndOfGame';tick()});await expectStage('lobby','waiting-guide');
  await page.evaluate(()=>{state.client_session.phase='ChampSelect';state.client_session.fresh=false;fresh=false;tick()});await expectStage('lobby','waiting-guide');
  assert.equal(await page.locator('#draft-panel').evaluate(n=>n.parentElement.id),'view-dashboard');
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.77–80: final reading/clear, motion/reduced motion, espera/lobby/fila/encontrada/seleção/carregamento/real/Demo/fim/desatualizado, exclusividade, TAB, compra/contexto e 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
