'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const src=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1100}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>/\/assets\/game\/(rank-emblem\/(GOLD|EMERALD|PLATINUM)|champion\/\d+|item\/\d+)\.png/.test(r.request().url()) ? r.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jxO8AAAAASUVORK5CYII=','base64')}) : r.abort());
  await page.setContent(html);const defs=await page.locator('svg.icon-definitions').evaluate(n=>n.outerHTML);const globalMarkup=await page.locator('#match-global-status').evaluate(n=>n.outerHTML)+await page.locator('#match-ready-popup').evaluate(n=>n.outerHTML);const markup=await page.locator('#view-dashboard').innerHTML();await page.setContent('<base href="http://fixture.invalid/">'+defs+globalMarkup+'<main class="workspace" style="padding:12px;width:100%;box-sizing:border-box"><p id="last-read-status" class="last-read stale">Última leitura bem-sucedida · informação antiga</p><section id="view-dashboard">'+markup+'</section></main><button id="nav-draft-intelligent" hidden></button><button id="open-draft-demo" hidden></button>');await page.addStyleTag({content:css});
  await page.addScriptTag({content:`
   const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
   function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
   ${cut('  function icon(', '  function setText(')}
   const formatNumber=new Intl.NumberFormat('pt-BR'),formatDecimal=new Intl.NumberFormat('pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1});
   const roleNames={TOP:'Topo',JUNGLE:'Caçador',MID:'Meio',ADC:'Atirador',SUPPORT:'Suporte'},d07RoleLabels=roleNames;
   let connected=true,stopped=false,currentView='dashboard',fresh=false,playerProfiles=null,d07DemoPlanScene='matchup',draftDemoScene=null,draftBrowseOpen=false,preparationPlanning=false;
   const actions=[],requests=[];let tabPanel=null;
   const state={server_time:100,settings:{health_threshold:30},app:{mode:'live',connection:'waiting',match_session:'one',last_read_at:100},snapshot:null,client_session:null,purchase_guide:null,draft_plan_catalog:{plans:[{scene:'matchup',mode:'RIFT',role:'TOP',ownId:58,opponentId:24,ownName:'Renekton',opponentName:'Jax',buildOptions:[{coreIds:[6692,3071],core:['Eclipse','Cutelo Negro']}]}]}};
   const roles=['TOP','JUNGLE','MID','ADC','SUPPORT'];
   const players={ally:roles.map((role,i)=>({role,observed_role:role,champion:i?'Aliado '+i:'Renekton',champion_id:58+i,self:i===0,level:8,cs:80,kills:2,deaths:1,assists:3,items_available:true,items:[{id:1001,name:'Botas',slot:0,count:1}]})),enemy:roles.map((role,i)=>({role,champion:i?'Inimigo '+i:'Jax',champion_id:24+i,level:7,cs:71,kills:1,deaths:2,assists:3,items_available:true,items:[]}))};
   const currentMatchPanel=()=>tabPanel,playersCurrent=()=>fresh,observedPlayers=team=>players[team];
   const championCatalogEntry=(player,catalog)=>catalog?.find(row=>row.id===player.champion_id)||null,playerChampion=p=>p.champion;
   let testTier='GOLD';const exactPlayerProfile=()=>testTier ? ({ranked:{available:true,tier:testTier,division:'IV'}}) : null,rosterNumber=v=>v==null?'—':String(v);
   function gameIcon(url,name){const n=element('span','game-icon'),img=element('img');img.src=url;img.alt=name||'';n.title=name||'';n.append(img);return n}
   function championPortrait(p,cls=''){const n=element('span','champion-portrait '+cls),img=element('img');img.src='/assets/game/champion/'+p.champion_id+'.png';img.alt=p.champion;n.append(img);return n}
   const d07Art=()=>element('img'),d07OpenPreparation=()=>element('button','','Abrir Preparação'),d07Briefing=()=>element('p','','Plano revisado'),d07PlanLoadout=()=>element('p','','Runas e build'),draftPlanSection=(label,...content)=>{const n=element('details');n.append(element('summary','',label),...content);return n};
   function refreshPreparationFavorite(){}function togglePreparationFavorite(){}function renderDraft(){}function renderOwnChampionPortrait(){}function renderChart(){}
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
  await page.evaluate(()=>{
   state.client_session={available:true,fresh:true,phase:'InProgress',queue_id:420,ranked_confirmed:true};activate();
   const row=(p,mode='RIFT')=>({champion_id:p.champion_id,mode,role:mode==='ARAM'?'ARAM':p.role,id:'first-'+p.champion_id+'-'+mode,name:'Principal — Teste',primary:8000,secondary:8400,runes:[],items:{boots:[1001],core:[3071,6692],starter:[],complement:[],situational:[]}});
   globalThis.catalogFixture={revision:'instant-fixture',patch:'26.22',item_names:{1001:'Botas',3071:'Cutelo Negro',6692:'Eclipse',3031:'Gume do Infinito',3083:'Armadura de Warmog'},rune_names:{},builds:[...players.ally.map(p=>row({...p,role:p.self?p.observed_role:p.role})),...players.enemy.map(p=>row(p))]};
   catalogFixture.builds.push({...row(players.enemy[2]),id:'second',name:'Situacional',items:{boots:[1001],core:[3031]}});
   catalogFixture.builds.push({...row(players.enemy[2],'ARAM'),items:{boots:[1001],core:[3083]}});
   quickBuildCatalog={...catalogFixture,byChampion:indexQuickBuilds(catalogFixture.builds)};renderSmartTab();
  });
  await page.waitForFunction(()=>[...document.querySelectorAll('#tab-rosters .d07-rank img')].every(n=>n.naturalWidth>0));
  assert.equal(await page.locator('#tab-rosters .d07-rank img').count(),10);
  assert.equal(await page.locator('#tab-rosters .d07-rank img').first().getAttribute('src'),'/assets/game/rank-emblem/GOLD.png');
  const rankWidth=await page.locator('#tab-rosters .d07-rank img').first().evaluate(n=>n.getBoundingClientRect().width);assert.ok(rankWidth===30);
  assert.equal(await page.locator('#tab-rosters .d07-tab-role').count(),10);assert.ok(await page.locator('#tab-rosters .d07-tab-role').first().locator('path').count()>=2);
  assert.equal(await page.locator('.live-action-column #live-purchase-components').count(),0);
  assert.equal(await page.locator('#live-purchase-components').isVisible(),false);assert.equal(await page.locator('#coach-context-title').isVisible(),false);
  assert.doesNotMatch(await page.locator('#tab-own-purchase').innerText(),/Inventário observado|Sobre o guia|Inventário, habilidades/);
  assert.equal(await page.locator('#tab-build .d07-item-slots[data-inventory]').count(),0,'observed inventory only in TAB');
  const before=await page.evaluate(()=>JSON.stringify(state.purchase_guide));
  await page.locator('#tab-rosters .d07-team-ally .d07-tab-player').nth(1).click();
  assert.equal(await page.locator('#tab-instant-build').isVisible(),true);assert.match(await page.locator('#tab-instant-build').innerText(),/Build recomendada.*Aliado 1.*Caçador/s);
  assert.equal(await page.locator('#tab-instant-build .game-icon').count(),3);assert.equal(await page.locator('#tab-instant-build .game-icon').nth(1).getAttribute('title'),'Cutelo Negro');
  assert.equal(await page.locator('#tab-quick-build-details').isVisible(),false);
  await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').nth(2).click();
  assert.match(await page.locator('#tab-instant-build').innerText(),/Inimigo 2.*Meio/s);assert.deepEqual(await page.locator('#tab-instant-build .game-icon').evaluateAll(ns=>ns.map(n=>n.title)),['Botas','Cutelo Negro','Eclipse']);
  assert.equal(await page.evaluate(()=>tabPreparationSubject().id),26);
  assert.equal(await page.evaluate(()=>JSON.stringify(state.purchase_guide)),before,'consultation does not change own guide');
  assert.equal(await page.locator('#tab-instant-build select,#tab-instant-build input').count(),0);assert.equal(await page.locator('#tab-instant-build button:not(.tab-instant-variant)').count(),0,'only catalog variant consultation buttons');
  assert.equal(await page.locator('#view-dashboard select:visible').count(),0,'no manual editor exposed');
  await page.locator('#tab-rosters .d07-team-ally .d07-tab-player').nth(1).focus();await page.keyboard.press('Enter');assert.match(await page.locator('#tab-instant-build').innerText(),/Aliado 1/);
  await page.locator('#tab-rosters .d07-tab-player.is-self').click();assert.equal(await page.locator('#tab-instant-build').isVisible(),false);assert.equal(await page.locator('#tab-own-purchase').evaluate(n=>n===document.activeElement),true);
  await page.evaluate(()=>{players.enemy[2].role='AUTO';renderSmartTab()});await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').nth(2).click();
  assert.match(await page.locator('#tab-instant-build').innerText(),/Função não informada/);assert.equal(await page.locator('#tab-instant-build .game-icon').count(),0,'no borrowed role');
  await page.evaluate(()=>{state.snapshot.map_number=12;state.snapshot.game_mode='KIWI';renderSmartTab()});
  assert.match(await page.locator('#tab-instant-build').innerText(),/ARAM/);assert.deepEqual(await page.locator('#tab-instant-build .game-icon').evaluateAll(ns=>ns.map(n=>n.title)),['Botas','Armadura de Warmog']);assert.equal(await page.locator('#tab-rosters .d07-tab-role').count(),0,'no fixed lane icon in ARAM');
  await page.evaluate(()=>{state.client_session.phase='EndOfGame';fresh=false;tick()});assert.equal(await page.locator('#match-final-notice').isVisible(),true);assert.equal(await page.locator('#tab-instant-build .game-icon').count(),2);
  await page.evaluate(()=>{state.client_session.phase='ReadyCheck';tick()});assert.equal(await page.locator('#tab-instant-build').isVisible(),false);
  await page.evaluate(()=>{state.client_session.phase='InProgress';activate();state.app.match_session='two';testTier=null;quickBuildCatalog=null;renderSmartTab()});
  assert.equal(await page.locator('#tab-rosters .d07-rank img').count(),0);assert.match(await page.locator('#tab-rosters .d07-rank').first().innerText(),/Elo —/);
  await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').first().click();assert.match(await page.locator('#tab-instant-build').innerText(),/indisponível/);
  await page.evaluate(()=>{quickBuildCatalog=undefined;renderSmartTab()});assert.match(await page.locator('#tab-instant-build').innerText(),/Carregando/);
  await page.evaluate(()=>{quickBuildCatalog={...catalogFixture,byChampion:indexQuickBuilds(catalogFixture.builds)};renderSmartTab()});assert.equal(await page.locator('#tab-instant-build .game-icon').count(),3,'catalog callback refreshes selected view');
  await page.evaluate(()=>{testTier='SILVER';renderSmartTab()});await page.waitForFunction(()=>[...document.querySelectorAll('#tab-rosters .d07-rank img')].every(n=>n.hidden));assert.match(await page.locator('#tab-rosters .d07-rank').first().innerText(),/P4/);
  await page.evaluate(()=>{state.app.mode='demo';state.client_session.phase='ChampSelect';tick()});await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').first().click();assert.equal(await page.locator('#tab-instant-build').isVisible(),true);assert.match(await page.locator('#tab-instant-build').innerText(),/Jax/);
  for(const n of await page.locator('#view-dashboard,#tab-rosters,#tab-own-purchase,#tab-instant-build').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,'page width '+width);
  assert.equal(await page.locator('.coach-panel').evaluate(n=>getComputedStyle(n).minHeight),'0px');const instant=await page.locator('#tab-instant-build').boundingBox(),consultation=await page.locator('.live-build-consultation').boundingBox(),ownBuild=await page.locator('#tab-build').boundingBox();assert.ok(instant.width>=consultation.width-2,'D92 consulted build uses full width');assert.ok(instant.y>=ownBuild.y+ownBuild.height,'D92 consultation is below own trail');
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.84: uppercase rank/fallback/current scale, role icons, compact single own inventory, ally/enemy instant first build, mode/role isolation/cache/final/Demo, no editing and 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
