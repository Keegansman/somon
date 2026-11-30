'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const src=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const {execFileSync}=require('node:child_process');
const backendSnapshot=JSON.parse(execFileSync(path.join(process.cwd(),'runtime','python.exe'),['-c',"import json; from demo import DemoSource; from engine import Engine,DEFAULT_SETTINGS; print(json.dumps(Engine(DEFAULT_SETTINGS).update(DemoSource(clock=lambda:0).next(),now=0)['snapshot']))"],{encoding:'utf8'}));
const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1100}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>/\/assets\/game\/(rank-emblem\/(GOLD|EMERALD|PLATINUM)|champion\/\d+|item\/\d+|perk\/\d+|match-spell\/current\/[1-9]\d{0,6})\.png/.test(r.request().url()) ? r.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jxO8AAAAASUVORK5CYII=','base64')}) : r.abort());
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
   const d07Art=()=>element('img'),d07OpenPreparation=()=>element('button','','Abrir Preparação'),d07PlanLoadout=()=>element('p','','Runas e build');;
   ${cut('  function draftPlanSection(', '  function d07PlanLoadout(')}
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
  await page.evaluate(snapshot=>{
   state.client_session={available:true,fresh:true,phase:'InProgress',queue_id:420,ranked_confirmed:true};activate();state.snapshot=snapshot;
   const ids={'Ahri':103,'Garen':86,'Vi':254,'Jinx':222,'Leona':89,'Lux':99,'Darius':122,'Lee Sin':64,'Caitlyn':51,'Nami':267};
   for(const [side,key] of [['ally','allies'],['enemy','enemies']])players[side].splice(0,players[side].length,...snapshot[key].map(p=>({...p,champion_id:ids[p.champion]})));
   const rows=[...players.ally,...players.enemy].map(p=>({champion_id:p.champion_id,role:p.self?p.observed_role:p.role,mode:'RIFT',id:'first-'+p.champion_id,name:'Principal',primary:8000,secondary:8400,runes:[8010],items:{boots:[1001],core:[3071],starter:[],complement:[],situational:[]}}));
   quickBuildCatalog={revision:'backend-bridge',item_names:{1001:'Botas',3071:'Cutelo Negro'},rune_names:{8010:'Conquistador',8112:'Eletrocutar',9923:'Chuva de Lâminas',8008:'Ritmo Fatal',8439:'Pós-Choque',8229:'Cometa Arcano',8021:'Agilidade nos Pés',8214:'Invocar Aery',8465:'Guardião'},byChampion:indexQuickBuilds(rows)};
   globalThis.beforeGuide=JSON.stringify(state.purchase_guide);globalThis.actualPlayers=JSON.parse(JSON.stringify(players));renderSmartTab();
  },backendSnapshot);
  const all=page.locator('#tab-rosters .d07-tab-player'),own=page.locator('#tab-rosters .is-self');assert.equal(await all.count(),10);
  await page.waitForFunction(()=>document.querySelectorAll('#tab-rosters .d07-tab-loadout img').length===30&&[...document.querySelectorAll('#tab-rosters .d07-tab-loadout img')].every(n=>n.naturalWidth>0));
  const expected=[...backendSnapshot.allies,...backendSnapshot.enemies];
  for(let index=0;index<10;index++){
   const row=all.nth(index);assert.deepEqual(await row.locator('.d07-tab-spell img').evaluateAll(ns=>ns.map(n=>Number(n.getAttribute('src').split('/').pop().replace('.png','')))),expected[index].spells);
   assert.equal(await row.locator('.d07-tab-keystone img').getAttribute('src'),'/assets/game/perk/'+expected[index].rune+'.png');
   assert.equal(await row.locator('.d07-tab-spell').first().evaluate(n=>getComputedStyle(n).width),'24px');
   assert.equal(await row.locator('.d07-tab-keystone').evaluate(n=>getComputedStyle(n).height),'24px');
   assert.equal(await row.locator('.d07-item-slot').first().evaluate(n=>getComputedStyle(n).width),'30px');
   assert.equal(await row.locator('.d07-rank img').evaluate(n=>getComputedStyle(n).width),'30px');
   assert.equal(await row.locator('.d07-rank').evaluate(n=>getComputedStyle(n).fontSize),'13px');
  }
  assert.equal(await own.locator('.d07-tab-identity > strong').evaluate(n=>getComputedStyle(n).fontSize),'14px');
  assert.equal(await own.locator('.d07-tab-metrics > strong').evaluate(n=>getComputedStyle(n).fontSize),'14px');
  assert.equal(await own.locator('.d07-tab-metrics > span').first().evaluate(n=>getComputedStyle(n).fontSize),'12px');
  assert.equal(await own.locator('.d07-item-value').evaluate(n=>getComputedStyle(n).color),'rgb(245, 179, 1)');
  assert.equal(await own.locator('.d07-tab-spell').first().getAttribute('title'),'Flash');assert.equal(await own.locator('.d07-tab-spell').nth(1).getAttribute('title'),'Incendiar');
  const vectors=await page.locator('#tab-rosters .d07-team-ally .d07-tab-role svg').evaluateAll(ns=>ns.map(n=>n.innerHTML));assert.equal(new Set(vectors).size,5,'five distinct static classic-style vectors');
  assert.equal(await page.locator('.d07-tab-role use').count(),0);assert.equal(await own.locator('.d07-tab-role svg').getAttribute('viewBox'),'0 0 24 24');assert.equal(await own.locator('.d07-tab-role svg').evaluate(n=>getComputedStyle(n).color),'rgb(159, 191, 206)');
  await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').first().click();assert.equal(await page.locator('#tab-instant-build').isVisible(),true);assert.equal(await page.evaluate(()=>tabPreparationSubject().id),99);assert.equal(await page.evaluate(()=>JSON.stringify(state.purchase_guide)),await page.evaluate(()=>beforeGuide));
  await page.evaluate(()=>{
   state.snapshot.player.team='CHAOS';tabPanel.tab.equipment_prices={1001:300,3071:3000};
   state.snapshot.objective_totals={'Dragão abatido':{ORDER:1,CHAOS:2,unknown:0},'Vastilarva abatida':{ORDER:2,CHAOS:3,unknown:1},'Arauto abatido':{ORDER:1,CHAOS:0,unknown:0},'Torre destruída':{ORDER:3,CHAOS:5,unknown:0}};
   for(const p of players.ally){p.items_available=true;p.items=[{id:1001,slot:0,count:1}]}
   for(const p of players.enemy){p.items_available=true;p.items=[{id:3071,slot:0,count:1}]}
   renderSmartTab();
  });
  const headings=page.locator('#tab-rosters .d07-team-heading');
  const progress=page.locator('#live-next-content .live-gold-progress');
  assert.equal(await progress.getAttribute('aria-valuenow'),'100');
  assert.equal(await progress.locator('span').evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(83, 217, 172)');
  for(const stat of await page.locator('.live-personal-stats .live-stat > strong').all())assert.equal(await stat.evaluate(n=>getComputedStyle(n).fontSize),width>600?'21px':'20px');
  assert.equal(await page.locator('#stat-cs').evaluate(n=>getComputedStyle(n).fontSize),'12px');
  await page.evaluate(()=>{tabPanel.fields.gold=600;tick()});
  assert.equal(await progress.getAttribute('aria-valuenow'),'40');
  assert.equal(await progress.locator('span').evaluate(n=>n.style.width),'40%');
  assert.equal(await progress.locator('span').evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(245, 179, 1)');
  await page.evaluate(()=>{tabPanel.fields.gold=2000;state.purchase_guide.inventory_full=true;state.purchase_guide.target.needs_slot=true;tick()});
  assert.equal(await progress.getAttribute('data-ready'),'false','enough gold never overrides inventory block');
  assert.match(await page.locator('.live-purchase-state').innerText(),/Sem vaga/);
  await page.evaluate(()=>{state.purchase_guide.inventory_full=false;state.purchase_guide.target.needs_slot=false;state.purchase_guide.target.remaining_cost=0;tabPanel.fields.gold=0;tick()});
  assert.equal(await progress.getAttribute('aria-valuenow'),'100','zero remaining cost without division by zero');
  await page.evaluate(()=>{tabPanel.fields.gold=null;tick()});assert.equal(await progress.count(),0,'missing gold does not invent progress');
  await page.evaluate(()=>{tabPanel.fields.gold=1800;state.purchase_guide.target.remaining_cost=1500;tick()});
  assert.equal(await page.locator('#tab-build .live-order-heading > #purchase-choose-build').count(),1);
  assert.equal(await page.locator('.purchase-hud-controls #purchase-choose-build').count(),0);
  assert.equal(await page.locator('#tab-build .d07-item-slot').first().evaluate(n=>getComputedStyle(n).width),'38px');
  await page.evaluate(()=>{d07RenderTabBuild(players.ally[0],{name:'Principal — Teste',planned:[1001,3071,6692,1036,1055,1058].map(id=>({id,name:'Item '+id}))});$('purchase-choose-build').textContent='Abrir Preparação'});
  const trail=page.locator('#tab-build .d07-item-slots');assert.equal(await trail.locator('.d07-item-slot').count(),6);
  assert.equal(await trail.locator('.d07-item-slot').first().evaluate(n=>getComputedStyle(n,'::after').content),'none','D91 uses numbered single row instead of arrows');
  assert.equal(await trail.locator('.d07-item-slot').last().evaluate(n=>getComputedStyle(n,'::after').content),'none');
  if(width>600){const rects=await page.locator('#tab-build .live-order-label,#tab-build .live-order-heading > #purchase-choose-build').evaluateAll(ns=>ns.map(n=>{const r=n.getBoundingClientRect();return {y:r.y,bottom:r.bottom}}));assert.ok(rects[0].y<rects[1].bottom&&rects[1].y<rects[0].bottom,'trail and contextual action share a line');}
  await page.locator('#purchase-choose-build').click();assert.equal(await page.evaluate(()=>actions.at(-1)),'builds');

  const vs=page.locator('#tab-comparison .d07-versus');assert.equal(await vs.locator(':scope > *').count(),3);
  assert.equal(await vs.locator('.d07-versus-center > strong').first().innerText(),'VS');
  assert.equal(await vs.locator('.d07-versus-center .d07-delta').getAttribute('data-tone'),'behind');
  assert.equal(await vs.locator('.d07-versus-center .d07-delta').evaluate(n=>getComputedStyle(n).color),'rgb(250, 140, 150)');
  assert.equal(await vs.locator('.d07-versus-portrait').first().evaluate(n=>getComputedStyle(n).width),'44px');
  for(const node of await page.locator('#tab-comparison,#tab-own-purchase,.live-build-consultation').all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'side panel width '+width);

  assert.equal(await page.locator('.live-match-strip > *').count(),3,'one broadcast strip, three zones');
  const stripZones=await page.locator('.live-match-strip > *').evaluateAll(ns=>ns.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom}}));
  if(width===1440){
    assert.ok(stripZones.every(z=>z.y<Math.min(...stripZones.map(z=>z.bottom))),'single broadcast row on wide window');
    assert.ok(stripZones[0].right<=stripZones[1].x&&stripZones[1].right<=stripZones[2].x,'broadcast zones do not overlap');
  }else assert.ok(stripZones[2].y>=stripZones[0].bottom,'personal stats stack cleanly in narrow windows');

  assert.equal(await page.locator('.live-match-strip #tab-score').count(),1,'score inside same strip');
  assert.equal(await page.locator('.live-match-strip #game-time').count(),1);
  assert.equal(await page.locator('#live-objectives').isVisible(),false);
  assert.equal(await page.locator('#live-objectives *').count(),0);
  assert.equal(await page.locator('.live-personal-stats .live-stat').count(),3);
  assert.equal(await page.locator('#tab-score .d07-score-ally').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
  assert.equal(await page.locator('#tab-score .d07-score-enemy').evaluate(n=>getComputedStyle(n).color),'rgb(250, 140, 150)');
  assert.equal(await page.locator('#tab-score').evaluate(n=>getComputedStyle(n).fontSize),'28px');
  assert.equal(await page.locator('#stat-gold').evaluate(n=>getComputedStyle(n).color),'rgb(245, 179, 1)');
  assert.equal(await page.locator('#live-demo-badge').isVisible(),false);
  const balance=page.locator('#tab-equipment .d07-balance-track');
  assert.equal(await balance.getAttribute('data-available'),'true');
  assert.ok(Math.abs(await balance.locator('.d07-balance-ally').evaluate(n=>parseFloat(n.style.width))-100/11)<0.001);
  assert.ok(Math.abs(await balance.locator('.d07-balance-enemy').evaluate(n=>parseFloat(n.style.width))-1000/11)<0.001);
  assert.match(await page.locator('.d07-equipment-context').getAttribute('title'),/Valor estimado.*sem saldo/);
  assert.doesNotMatch(await page.locator('.d07-equipment-context').innerText(),/Valor estimado/);
  assert.equal(await page.locator('.d07-lane-label svg').count(),5);
  assert.equal(await page.locator('.d07-lane-label').first().evaluate(n=>getComputedStyle(n).fontSize),'12px');
  assert.equal(await page.locator('.d07-lane .d07-delta').first().evaluate(n=>getComputedStyle(n).fontSize),'13px');
  for(const n of await page.locator('.live-match-strip,.live-personal-stats,#tab-equipment,.d07-overview-totals').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'broadcast/balance width '+width);

  assert.equal(await headings.locator('.d07-team-objective').count(),8);
  for(const header of await headings.all()) {
   assert.equal(await header.evaluate(n=>getComputedStyle(n).display),'grid');
   assert.equal(await header.locator(':scope > *').count(),3,'exactly title/objectives/summary');
   assert.equal(await header.locator(':scope > .d07-team-summary .d07-team-gold').count(),1);
   const zones=await header.evaluate(n=>[...n.children].map(x=>{const r=x.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom}}));
   if(width>600){
    assert.ok(zones.every(z=>z.y<Math.min(...zones.map(z=>z.bottom))),'all zones share a single row');
    assert.ok(zones[0].right<=zones[1].x && zones[1].right<=zones[2].x,'three zones never overlap');
    assert.ok(Math.abs((zones[1].x+zones[1].right)/2-await header.evaluate(n=>{const r=n.getBoundingClientRect();return (r.x+r.right)/2}))<2,'objectives geometrically centered');
   }else assert.ok(zones[1].y>=zones[0].bottom,'only narrow layout wraps objectives');
  }
  const icons=headings.nth(0).locator('.d07-team-objective svg');
  assert.deepEqual(await icons.evaluateAll(ns=>ns.map(n=>getComputedStyle(n).color)),['rgb(245, 179, 1)','rgb(182, 146, 255)','rgb(167, 139, 250)','rgb(156, 199, 226)']);
  assert.equal(await icons.locator('use').count(),0,'local solid silhouettes, no old symbol references');
  assert.equal(await icons.nth(1).locator('ellipse').count(),3,'three Voidgrubs');
  assert.equal(await icons.nth(2).locator('[fill-rule="evenodd"]').count(),1,'Herald eye cutout');
  assert.ok(await icons.evaluateAll(ns=>ns.every(n=>getComputedStyle(n).stroke==='none'&&n.getAttribute('viewBox')==='0 0 24 24'&&getComputedStyle(n).width==='16px')));

  assert.deepEqual(await headings.nth(0).locator('.d07-team-objective b').allTextContents(),['2','3','0','5']);
  assert.deepEqual(await headings.nth(1).locator('.d07-team-objective b').allTextContents(),['1','2','1','3']);
  assert.match(await headings.nth(0).locator('.d07-team-objective').nth(1).getAttribute('title'),/Vastilarvas.*sem equipe/);
  assert.equal(await headings.nth(0).locator('.d07-team-gold').evaluate(n=>getComputedStyle(n).color),'rgb(250, 140, 150)');
  assert.equal(await headings.nth(1).locator('.d07-team-gold').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
  assert.equal(await headings.nth(0).locator('.d07-team-gold').evaluate(n=>getComputedStyle(n).fontSize),'18px');
  await page.evaluate(()=>{state.snapshot.objective_totals['Vastilarva abatida'].CHAOS=4;renderSmartTab()});
  assert.equal(await headings.nth(0).locator('.d07-team-objective b').nth(1).textContent(),'4','objective-only change refreshes heading');
  await page.evaluate(()=>{for(const p of players.ally)p.items=[{id:3071,slot:0,count:1}];for(const p of players.enemy)p.items=[{id:1001,slot:0,count:1}];renderSmartTab()});
  assert.equal(await page.locator('.d07-overview-totals > .d07-delta').getAttribute('data-tone'),'ahead');
  assert.equal(await page.locator('.d07-overview-totals > .d07-delta').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
  assert.ok(await balance.locator('.d07-balance-ally').evaluate(n=>parseFloat(n.style.width)>90));
  await page.evaluate(()=>{for(const p of players.ally)p.items=[{id:1001,slot:0,count:1}];renderSmartTab()});
  await page.evaluate(()=>{for(const p of players.enemy)p.items=[{id:1001,slot:0,count:1}];renderSmartTab()});
  assert.equal(await headings.nth(0).locator('.d07-team-gold').getAttribute('data-advantage'),'neutral');assert.equal(await balance.locator('.d07-balance-ally').evaluate(n=>n.style.width),'50%');
  await page.evaluate(()=>{for(const side of ['ally','enemy'])for(const p of players[side])p.items=[];renderSmartTab()});
  assert.equal(await balance.locator('.d07-balance-ally').evaluate(n=>n.style.width),'50%','zero totals remain centered without NaN');
  assert.equal(await page.locator('.d07-overview-totals > .d07-delta').textContent(),'0 g');

  await page.evaluate(()=>{players.ally[0].items_available=false;state.snapshot.objective_totals=null;renderSmartTab()});
  assert.equal(await headings.nth(1).locator('.d07-team-gold').getAttribute('data-advantage'),'neutral');assert.equal(await balance.getAttribute('data-available'),'false');
  assert.deepEqual(await headings.nth(0).locator('.d07-team-objective b').allTextContents(),['—','—','—','—']);
  for(const n of await headings.all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'heading width '+width);
  assert.equal(await page.locator('#tab-layout').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),width>960?2:1);
  await page.evaluate(()=>{Object.assign(state.draft_plan_catalog.plans[0],{briefing:[{label:'Ameaça principal',brief:'Ameaça documentada',icon:'target'},{label:'Janela a observar',brief:'Janela documentada',icon:'eye'},{label:'Nível 6',brief:'Nível documentado',icon:'shield'}],strengths:'Forças',limits:'Limites'});state.app.mode='demo';renderSmartTab()});
  assert.equal(await page.locator('#purchase-options').isVisible(),false,'no component placeholder in Demo');
  assert.equal(await page.locator('#tab-plan .draft-plan-brief > li').count(),3);
  for(const box of await page.locator('#tab-plan .draft-plan-brief > li').all())assert.equal(await box.isVisible(),true);
  const detail=page.locator('#tab-plan details');assert.equal(await detail.getAttribute('open'),null);
  await detail.locator('summary').click();assert.equal(await detail.evaluate(n=>n.open),true);
  await page.evaluate(()=>{state.snapshot.game_time+=1;renderSmartTab()});assert.equal(await detail.evaluate(n=>n.open),true,'normal refresh preserves explicit expansion');
  await detail.locator('summary').click();assert.equal(await detail.evaluate(n=>n.open),false);

  await page.waitForFunction(()=>document.querySelectorAll('#tab-rosters .d07-tab-loadout img').length===30&&[...document.querySelectorAll('#tab-rosters .d07-tab-loadout img')].every(n=>n.naturalWidth>0));
  assert.equal(await page.locator('#live-demo-badge').isVisible(),true);
  assert.equal(await own.locator('.d07-tab-spell').nth(1).getAttribute('title'),'Teleporte','scripted Top uses own Demo loadout, not raw Ahri Ignite');
  for(const index of [1,6])assert.equal(await all.nth(index).locator('.d07-tab-spell').nth(1).getAttribute('title'),'Golpear','scripted jungle always has explicit synthetic Smite');
  assert.match(await all.nth(3).locator('.d07-tab-keystone').getAttribute('title'),/Agilidade nos Pés/,'scripted Jhin uses its Demo keystone');
  await page.evaluate(()=>{state.app.mode='live';state.app.match_session='fresh-real';for(const side of ['ally','enemy'])for(const row of players[side]){row.spells=[null,null];row.rune=null;}renderSmartTab()});assert.equal(await page.locator('.d07-tab-loadout img').count(),0,'real missing data never inherits Demo choices');
  await page.evaluate(()=>{for(const side of ['ally','enemy'])players[side].splice(0,players[side].length,...actualPlayers[side]);state.snapshot.objective_totals={'Vastilarva abatida':{ORDER:2,CHAOS:4,unknown:0}};renderSmartTab();state.client_session.phase='EndOfGame';fresh=false;tick();for(const side of ['ally','enemy'])for(const row of players[side]){row.spells=null;row.rune=null;}tick()});assert.equal(await page.locator('#match-final-notice').isVisible(),true);await page.evaluate(()=>{state.snapshot.objective_totals=null;tick()});assert.equal(await headings.nth(0).locator('.d07-team-objective b').nth(1).textContent(),'4','final reading retains observed team objectives');assert.equal(await page.locator('.d07-tab-loadout img').count(),30,'final read preserves actual observed choices');
  for(const n of await page.locator('#tab-rosters .d07-tab-player,#tab-rosters,#tab-own-purchase').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'container width '+width);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,'page width '+width);assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.90: larger metrics, gold progress/blocked/zero/missing, compact trail/action, VS/portraits, three briefings and manual details; D89 preserved: one broadcast strip/score/cards, no duplicated objectives, proportional equipment/tie/missing, lane glyphs and responsive geometry; D88 preserved: three-zone header/alignment/no overlap, four solid colored silhouettes, responsive narrow wrap; D87 preserved: per-team objectives/update/unknown, gold ahead/behind/tie/unavailable, responsive proportions; D86 preserved: Python DemoSource -> Engine -> ten live-rendered loadouts, scripted Demo coherence/real isolation, larger typography/assets, five classic-style SVGs, consultation/final and 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
