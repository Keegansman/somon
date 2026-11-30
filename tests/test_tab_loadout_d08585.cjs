'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const src=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1100}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>/\/assets\/game\/(rank-emblem\/(GOLD|EMERALD|PLATINUM)|champion\/\d+|item\/\d+|perk\/\d+|match-spell\/current\/(?:4|7|11|12))\.png/.test(r.request().url()) ? r.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jxO8AAAAASUVORK5CYII=','base64')}) : r.abort());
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
   ${cut('  function gameIcon(', '  function purchaseOverlayControls(')}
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
   players.ally[0].spells=[4,12];players.ally[0].rune=8010;
   players.ally[1].spells=[null,{id:7,name:'Heal'}];players.ally[1].keystone={id:8005,name:'Pressione o Ataque'};
   players.enemy[0].summonerSpells={summonerSpellOne:{id:11,displayName:'Smite'},summonerSpellTwo:{id:4,displayName:'Flash'}};
   players.enemy[0].runes={keystone:{id:8112,displayName:'Eletrocutar'}};
   const rows=[...players.ally.map(p=>({...p,role:p.self?p.observed_role:p.role})),...players.enemy].map(p=>({champion_id:p.champion_id,role:p.role,mode:'RIFT',id:'first-'+p.champion_id,name:'Principal',primary:8000,secondary:8400,runes:[8010],items:{boots:[1001],core:[3071],starter:[],complement:[],situational:[]}}));
   quickBuildCatalog={revision:'loadout-fixture',item_names:{1001:'Botas',3071:'Cutelo Negro'},rune_names:{8010:'Conquistador',8112:'Eletrocutar',8005:'Pressione o Ataque'},byChampion:indexQuickBuilds(rows)};
   globalThis.guideBefore=JSON.stringify(state.purchase_guide);renderSmartTab();
  });
  const own=page.locator('#tab-rosters .d07-tab-player.is-self'),enemy=page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').first();
  await page.waitForFunction(()=>[...document.querySelectorAll('.is-self .d07-tab-loadout img')].every(n=>n.naturalWidth>0));
  assert.equal(await own.locator('.d07-tab-face').evaluate(n=>getComputedStyle(n).width),'44px');assert.equal(await own.locator('.d07-tab-face').evaluate(n=>getComputedStyle(n).height),'44px');
  assert.equal(await own.locator('.d07-tab-portrait > b').evaluate(n=>getComputedStyle(n).width),'18px');assert.equal(await own.locator('.d07-tab-portrait > b').evaluate(n=>getComputedStyle(n).fontSize),'10px');
  assert.equal(await own.locator('.d07-tab-role .icon').evaluate(n=>getComputedStyle(n).width),'18px');
  assert.equal(await own.locator('.d07-rank img').evaluate(n=>getComputedStyle(n).width),'30px');
  assert.equal(await own.locator('.d07-item-slot').first().evaluate(n=>getComputedStyle(n).width),'30px');
  assert.equal(await own.locator('.d07-tab-spell').first().evaluate(n=>getComputedStyle(n).width),'24px');assert.equal(await own.locator('.d07-tab-keystone').evaluate(n=>getComputedStyle(n).width),'24px');
  assert.deepEqual(await own.locator('.d07-tab-spell').evaluateAll(ns=>ns.map(n=>n.title)),['Flash','Teleporte']);
  assert.equal(await own.locator('.d07-tab-keystone').getAttribute('title'),'Conquistador');
  assert.equal(await own.locator('.d07-tab-spell img').first().getAttribute('src'),'/assets/game/match-spell/current/4.png');
  assert.equal(await own.locator('.d07-tab-keystone img').getAttribute('src'),'/assets/game/perk/8010.png');
  assert.deepEqual(await enemy.locator('.d07-tab-spell').evaluateAll(ns=>ns.map(n=>n.title)),['Golpear','Flash']);assert.equal(await enemy.locator('.d07-tab-keystone').getAttribute('title'),'Eletrocutar');
  const partial=page.locator('#tab-rosters .d07-team-ally .d07-tab-player').nth(1);assert.equal(await partial.locator('.d07-tab-spell img').count(),1);assert.match(await partial.locator('.d07-tab-spell').first().getAttribute('title'),/indisponível/);
  const empty=page.locator('#tab-rosters .d07-team-ally .d07-tab-player').nth(2);assert.equal(await empty.locator('.d07-tab-loadout img').count(),0);assert.equal(await empty.locator('.d07-tab-loadout').innerText(),'—');
  assert.match(await empty.locator('.d07-tab-loadout').getAttribute('title'),/não informados/);await empty.click();assert.equal(await page.locator('#tab-instant-build .game-icon').count(),2);assert.equal(await empty.locator('.d07-tab-keystone').count(),0,'editorial rune is not an observed keystone');
  await enemy.focus();await page.keyboard.press('Enter');assert.equal(await page.locator('#tab-instant-build').isVisible(),true);assert.equal(await page.evaluate(()=>tabPreparationSubject().id),24);assert.equal(await page.evaluate(()=>JSON.stringify(state.purchase_guide)),await page.evaluate(()=>guideBefore));
  await page.evaluate(()=>{players.ally[0].spells=[11,7];players.ally[0].rune=8112;renderSmartTab()});assert.deepEqual(await own.locator('.d07-tab-spell').evaluateAll(ns=>ns.map(n=>n.title)),['Golpear','Curar']);assert.equal(await own.locator('.d07-tab-keystone').getAttribute('title'),'Eletrocutar','updates without item/gold changes');
  await page.evaluate(()=>{globalThis.savedOwnNode=document.querySelector('.d07-tab-player.is-self');players.ally[0].spellCooldown=32;state.snapshot.game_time=999;renderSmartTab()});assert.equal(await own.evaluate(n=>n===savedOwnNode),true,'no cooldown state or timer inferred');assert.doesNotMatch(await own.locator('.d07-tab-loadout').innerText(),/32|999|s$/);
  await page.evaluate(()=>{players.ally[0].spells=[32,4];renderSmartTab()});await page.waitForFunction(()=>document.querySelector('.is-self .d07-tab-spell img')?.hidden);assert.equal(await own.locator('.d07-tab-spell').first().getAttribute('title'),'Marca');assert.equal(await own.locator('.d07-tab-spell .game-icon-fallback').first().isVisible(),true,'individual image failure keeps neutral fallback');
  await page.evaluate(()=>{state.client_session.phase='EndOfGame';fresh=false;tick();players.ally[0].spells=null;players.ally[0].rune=null;tick()});assert.equal(await page.locator('#match-final-notice').isVisible(),true);assert.equal(await own.locator('.d07-tab-spell').first().getAttribute('title'),'Marca','final read keeps observed loadout');
  await page.evaluate(()=>{state.app.mode='demo';state.client_session.phase='ChampSelect';players.ally[0].spells=[4,11];players.ally[0].rune=8010;fresh=true;tick()});assert.equal(await own.locator('.d07-tab-keystone').getAttribute('title'),'Conquistador');assert.equal(await own.locator('.d07-tab-spell').first().getAttribute('title'),'Flash');
  await page.evaluate(()=>{delete players.ally[0].spells;delete players.ally[0].rune;tick()});assert.equal(await own.locator('.d07-tab-loadout img').count(),3,'D08.5.86 supplies an explicit synthetic scenario loadout');
  await page.evaluate(()=>{state.app.mode='live';state.client_session.phase='InProgress';activate();players.ally[0].spells=[{id:-4},{id:Infinity}];players.ally[0].keystone=0;renderSmartTab()});assert.equal(await own.locator('.d07-tab-loadout img').count(),0,'invalid IDs do not become requests');
  for(const node of await page.locator('#tab-rosters .d07-tab-player,#tab-rosters,#tab-own-purchase').all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'container width '+width);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,'page width '+width);assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.85: exact scale, PT-BR observed spells/keystone, local paths/load/failure, missing/partial/invalid inputs, roster refresh/no cooldown inference, consultation/final/Demo and 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
