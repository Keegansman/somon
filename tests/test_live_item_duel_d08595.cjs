'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const src=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const {execFileSync}=require('node:child_process');
const backendSnapshot=JSON.parse(execFileSync(path.join(process.cwd(),'runtime','python.exe'),['-c',"import json; from demo import DemoSource; from engine import Engine,DEFAULT_SETTINGS; print(json.dumps(Engine(DEFAULT_SETTINGS).update(DemoSource(clock=lambda:0).next(),now=0)['snapshot']))"],{encoding:'utf8'}));
const integration=JSON.parse(execFileSync(path.join(process.cwd(),'runtime','python.exe'),['-c',`import json; from pathlib import Path; from build_packages import load_package; p=load_package(Path('offline-data/build-patches'),include_item_names=True); c=json.loads(Path('offline-data/build-patches/champion-cards-p15.json').read_text(encoding='utf-8-sig')); print(json.dumps({'patch':p['patch'],'rows':[r for r in p['builds'] if r['champion_id']==64 and r['role']=='JUNGLE'],'names':p['item_names'],'details':p.get('item_details',{}),'card':dict(c['champions']['64'],id=64,patch=c['patch']),'extra_rows':[r for r in p['builds'] if (r['champion_id'],r['role']) in [(164,'TOP'),(103,'MID')]],'extra_cards':{str(i):dict(c['champions'][str(i)],id=i,patch=c['patch']) for i in [164,103]}}))`],{encoding:'utf8'}));
const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
(async()=>{
 const allPosted=[];const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1100}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>/\/assets\/game\/(rank-emblem\/(GOLD|EMERALD|PLATINUM)|champion\/\d+|item\/\d+|perk\/\d+|match-spell\/current\/[1-9]\d{0,6})\.png/.test(r.request().url()) ? r.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jxO8AAAAASUVORK5CYII=','base64')}) : r.abort());
  await page.setContent(html);const defs=await page.locator('svg.icon-definitions').evaluate(n=>n.outerHTML);const globalMarkup=await page.locator('#match-global-status').evaluate(n=>n.outerHTML)+await page.locator('#match-ready-popup').evaluate(n=>n.outerHTML);const markup=await page.locator('#view-dashboard').innerHTML();await page.setContent('<base href="http://fixture.invalid/">'+defs+globalMarkup+'<main class="workspace" style="padding:12px;width:100%;box-sizing:border-box"><p id="last-read-status" class="last-read stale">Última leitura bem-sucedida · informação antiga</p><section id="view-dashboard">'+markup+'</section></main><button id="nav-draft-intelligent" hidden></button><button id="open-draft-demo" hidden></button>');await page.addStyleTag({content:css});
  await page.addScriptTag({content:`
   const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
   function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
   ${cut('  function trendSmoothPath(', '  function rankToLadderPoints(')}
   ${cut('  function icon(', '  function setText(')}
   const formatNumber=new Intl.NumberFormat('pt-BR'),formatDecimal=new Intl.NumberFormat('pt-BR',{minimumFractionDigits:1,maximumFractionDigits:1});
   const EDITORIAL_NAMES={};
   ${cut('  const EDITORIAL_ITEM_REASONS =', '  const preparationApplied')}const roleNames={TOP:'Topo',JUNGLE:'Caçador',MID:'Meio',ADC:'Atirador',SUPPORT:'Suporte'},d07RoleLabels=roleNames;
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
   function showView(name){actions.push(name)}let integrationCard=null,integrationRows=[],integrationCards=null,planFailure=false;const planPosts=[];
   function preparationChampionCard(champion){return integrationCards?.[champion.id] || integrationCard}
   function toast(){}function refreshPreparationControls(){}async function refreshState(){tick()}
   async function api(url,options){
    if(url==='/api/preparation/plan'){
     planPosts.push(JSON.parse(JSON.stringify(options.body)));if(planFailure)throw new Error('Falha local simulada');
     const body=options.body,row=integrationRows.find(row=>row.id===body.editorial_id),mission=row.role==='SUPPORT'&&body.final_item_ids?.[5];
     const order=(body.purchase_order || row.items.core).slice();if(mission&&!order.includes(mission))order.push(mission);
     state.purchase_guide={available:true,editorial_id:row.id,editorial_name:row.name,selection:{...body},editorial_core:order.map(id=>({id,name:quickItemName(id)})),target:{id:order[0],name:quickItemName(order[0]),remaining_cost:1000},completed_core_ids:[],affordable:[]};
     return {ok:true,message:'Variante de prova escolhida.'};
    }
    requests.push(url);return new Promise(()=>{});
   }
   ${cut('  async function selectEditorialPurchasePlan(', '  function preparationApplyButton(')}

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
  const costLine=page.locator('#live-next-content > .live-purchase-cost-row');assert.equal(await costLine.count(),1);
  assert.equal(await costLine.locator('.live-purchase-state').innerText(),'Faltam 900g');
  assert.equal(await costLine.locator('.live-purchase-cost').innerText(),'Custo: 1.500 g');
  assert.equal(await costLine.evaluate(n=>getComputedStyle(n).display),'flex');
  assert.equal(await costLine.evaluate(n=>getComputedStyle(n).justifyContent),'space-between');
  assert.equal(await costLine.evaluate(n=>getComputedStyle(n).alignItems),'baseline');
  assert.equal(await costLine.locator('.live-purchase-state').evaluate(n=>getComputedStyle(n).fontSize),'14px');
  assert.equal(await costLine.locator('.live-purchase-state').evaluate(n=>getComputedStyle(n).color),'rgb(245, 179, 1)');
  assert.equal(await costLine.locator('.live-purchase-cost').evaluate(n=>getComputedStyle(n).fontSize),'12.5px');
  assert.equal(await costLine.locator('.live-purchase-cost').evaluate(n=>getComputedStyle(n).color),'rgb(184, 214, 234)');
  assert.ok(await costLine.locator('.live-purchase-cost').evaluate(n=>Number(getComputedStyle(n).fontWeight)>=700));
  assert.equal(await page.locator('#live-next-content > small').count(),0,'no extra tiny cost line');
  const costBoxes=await costLine.locator(':scope > *').evaluateAll(ns=>ns.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom}}));assert.ok(costBoxes[0].right<=costBoxes[1].x);assert.ok(costBoxes[0].y<costBoxes[1].bottom&&costBoxes[1].y<costBoxes[0].bottom,'one shared cost line at '+width);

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
  assert.equal(await page.locator('.live-next-icon').evaluate(n=>getComputedStyle(n).width),'42px');
  const duel=page.locator('#tab-comparison .d07-versus');
  assert.equal(await page.locator('#tab-comparison').evaluate(n=>getComputedStyle(n).padding),'14px 16px');
  for(const side of ['ally','enemy']){
   const card=duel.locator('.d07-versus-card[data-side="'+side+'"]');
   assert.equal(await card.evaluate(n=>getComputedStyle(n).borderTopWidth),'0px');assert.equal(await card.evaluate(n=>getComputedStyle(n).backgroundColor),'rgba(0, 0, 0, 0)');
   const face=card.locator('.d07-versus-portrait');assert.equal(await face.evaluate(n=>getComputedStyle(n).width),'44px');
   assert.equal(await face.evaluate(n=>getComputedStyle(n).borderTopColor),side==='ally'?'rgb(41, 211, 255)':'rgb(250, 140, 150)');
   assert.equal(await card.locator(':scope > div:first-child > strong').evaluate(n=>getComputedStyle(n).fontSize),'15px');
   const r=await card.boundingBox(),portrait=await face.boundingBox();assert.ok(Math.abs(side==='ally'?portrait.x-r.x:portrait.x+portrait.width-r.x-r.width)<2,'mirrored portrait at outer edge '+side+' '+width);
  }
  assert.equal(await duel.locator('[data-side="enemy"]').evaluate(n=>getComputedStyle(n).textAlign),'right');
  assert.equal(await page.locator('.d07-duel-row').count(),3);
  const goldMeter=page.locator('.d07-duel-meter[data-metric="gold"]');assert.ok(Math.abs(await goldMeter.locator('.d07-duel-ally').evaluate(n=>parseFloat(n.style.width))-100/11)<0.001);
  await page.evaluate(()=>{players.ally[0].cs=120;players.enemy[0].cs=80;renderSmartTab()});
  const csMeter=page.locator('.d07-duel-meter[data-metric="cs"]');assert.equal(await csMeter.locator('.d07-duel-ally').evaluate(n=>n.style.width),'60%');assert.equal(await csMeter.locator('.d07-duel-enemy').evaluate(n=>n.style.width),'40%');
  await page.evaluate(()=>{players.enemy[0].cs=null;renderSmartTab()});assert.equal(await csMeter.getAttribute('data-available'),'false');assert.equal(await csMeter.locator('.d07-duel-ally').evaluate(n=>n.style.width),'50%');assert.match(await csMeter.getAttribute('title'),/indisponível/);
  await page.evaluate(()=>{players.ally[0].cs=0;players.enemy[0].cs=0;renderSmartTab()});assert.equal(await csMeter.getAttribute('data-available'),'true');assert.equal(await csMeter.locator('.d07-duel-ally').evaluate(n=>n.style.width),'50%');assert.equal(await csMeter.locator('.d07-duel-enemy').evaluate(n=>n.style.width),'50%');
  await page.evaluate(()=>{players.ally[0].cs=120;players.enemy[0].cs=80;renderSmartTab()});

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
  await detail.locator('summary').click();
  await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').nth(1).click();
  await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').first().click();
  assert.equal(await page.locator('#tab-plan details').evaluate(n=>n.open),false,'returning to matchup creates genuinely collapsed mechanics');


  await page.waitForFunction(()=>document.querySelectorAll('#tab-rosters .d07-tab-loadout img').length===30&&[...document.querySelectorAll('#tab-rosters .d07-tab-loadout img')].every(n=>n.naturalWidth>0));
  assert.equal(await page.locator('#live-demo-badge').isVisible(),true);
  assert.equal(await own.locator('.d07-tab-spell').nth(1).getAttribute('title'),'Teleporte','scripted Top uses own Demo loadout, not raw Ahri Ignite');
  for(const index of [1,6])assert.equal(await all.nth(index).locator('.d07-tab-spell').nth(1).getAttribute('title'),'Golpear','scripted jungle always has explicit synthetic Smite');
  assert.match(await all.nth(3).locator('.d07-tab-keystone').getAttribute('title'),/Agilidade nos Pés/,'scripted Jhin uses its Demo keystone');
  await page.evaluate(()=>{state.app.mode='live';state.app.match_session='fresh-real';for(const side of ['ally','enemy'])for(const row of players[side]){row.spells=[null,null];row.rune=null;}renderSmartTab()});assert.equal(await page.locator('.d07-tab-loadout img').count(),0,'real missing data never inherits Demo choices');
  await page.evaluate(()=>{for(const side of ['ally','enemy'])players[side].splice(0,players[side].length,...actualPlayers[side]);state.snapshot.objective_totals={'Vastilarva abatida':{ORDER:2,CHAOS:4,unknown:0}};renderSmartTab();state.client_session.phase='EndOfGame';fresh=false;tick();for(const side of ['ally','enemy'])for(const row of players[side]){row.spells=null;row.rune=null;}tick()});assert.equal(await page.locator('#match-final-notice').isVisible(),true);await page.evaluate(()=>{state.snapshot.objective_totals=null;tick()});assert.equal(await headings.nth(0).locator('.d07-team-objective b').nth(1).textContent(),'4','final reading retains observed team objectives');assert.equal(await page.locator('.d07-tab-loadout img').count(),30,'final read preserves actual observed choices');
  for(const n of await page.locator('#tab-rosters .d07-tab-player,#tab-rosters,#tab-own-purchase').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'container width '+width);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,'page width '+width);
  await page.evaluate(data=>{
   state.app.mode='live';state.app.paused=false;state.app.match_session='d91';state.client_session.phase='InProgress';clearFinalMatchReading();activate();
   players.ally[0]={...players.ally[0],self:true,champion:'Lee Sin',champion_id:64,role:'JUNGLE',observed_role:'JUNGLE',items_available:true,items:[{id:3071,slot:0,count:1}]};
   players.ally[2].role='MID';players.enemy[1].role='TOP';players.enemy[0].role='MID';state.snapshot.player={champion:'Lee Sin',role:'JUNGLE',team:'ORDER'};
   integrationRows=data.rows;integrationCard=data.card;
   quickBuildCatalog={patch:data.patch,revision:'d91-proof',item_names:data.names,rune_names:{8010:'Conquistador'},equipment:new Map(),boots:new Set(),byChampion:indexQuickBuilds(data.rows)};
   preparationBuildEdits.clear();publishedPreparationBuilds.clear();
   const context=quickBuildContext(64,'RIFT','JUNGLE',false);
   globalThis.integrationSelections=data.rows.map(row=>tabEditorialSelection(row,integrationCard));
   const prep=element('section');prep.id='prep-fixture';document.body.append(prep);
   const status=element('p');status.id='preparation-search-status';prep.append(status);
   globalThis.showPrep=index=>{
    const row=integrationRows[index],host=element('div'),view={subject:{id:64,name:'Lee Sin',role:'JUNGLE',mode:'RIFT',preparation:true,self:true,demo:false},shell:{loadoutHost:host}};
    preparationBuildVariants.set(context,row.id);quickBuildViews.set(prep,view);createChampionLoadoutActions(prep,prep,view,row);
    Object.assign(view.loadoutActions,{slots:integrationSelections[index].final_item_ids,order:integrationSelections[index].purchase_order});paintChampionLoadoutActions(view);
    host.id='prep-send-host';view.loadoutActions.guide.id='prep-send';prep.replaceChildren(status,host);
   };
   tick();showPrep(0);
  },integration);
  assert.equal(await page.locator('#live-variant-pills button').count(),3);
  const selections=await page.evaluate(()=>integrationSelections);assert.ok(selections.every(Boolean),'three actual Lee Sin variants have a reviewed default route');
  for(let i=0;i<3;i++){
   await page.evaluate(i=>showPrep(i),i);
   assert.equal(await page.locator('#prep-send').innerText(),'Usar em Durante a partida');assert.equal(await page.locator('#prep-send').evaluate(n=>n.classList.contains('button-primary')),true);assert.match(await page.locator('#prep-send').evaluate(n=>getComputedStyle(n).backgroundImage),/linear-gradient/);
   await page.locator('#prep-send').click();await page.waitForFunction(i=>planPosts.length===i+1&&!preparationPlanning,i);
   const body=await page.evaluate(()=>planPosts.at(-1));assert.equal(body.editorial_id,integration.rows[i].id);assert.deepEqual(body.final_item_ids,selections[i].final_item_ids);assert.deepEqual(body.purchase_order,selections[i].purchase_order);
   const order=selections[i].purchase_order;assert.equal(order.length,6);
   assert.equal(await page.locator('#tab-build .live-order-heading h4').innerText(),'Ordem de compra');
   assert.equal(await page.locator('#tab-build .live-order-count').innerText(),'1/6');
   assert.equal(await page.locator('#tab-build .live-order-heading h4').evaluate(n=>getComputedStyle(n).fontSize),'12.5px');
   assert.equal(await page.locator('#tab-build .d07-build-layout > div').first().locator(':scope > p').count(),0,'no repeated long variant name');
   assert.equal(await page.locator('#tab-build').evaluate(n=>getComputedStyle(n).borderTopWidth),'0px');
   assert.equal(await page.locator('#tab-build').evaluate(n=>getComputedStyle(n).backgroundColor),'rgba(0, 0, 0, 0)');
   assert.equal(await page.locator('.live-build-consultation').evaluate(n=>getComputedStyle(n).borderTopWidth),'1px');
   assert.equal(await page.locator('.live-build-consultation').evaluate(n=>getComputedStyle(n).paddingTop),'10px');
   assert.equal(await page.locator('.live-build-consultation').evaluate(n=>getComputedStyle(n).marginTop),'10px');
   assert.equal(await page.locator('#tab-build .live-build-extras > small').innerText(),'Complementos');
   assert.equal(await page.locator('#tab-build .live-build-extras > small').evaluate(n=>getComputedStyle(n).fontSize),'12px');
   assert.equal(await page.locator('#tab-build .live-build-extras > small').evaluate(n=>getComputedStyle(n).color),'rgb(166, 203, 226)');
   assert.equal(await page.locator('#tab-build .live-build-extras .game-icon').first().evaluate(n=>getComputedStyle(n).width),'34px');
   const headerZones=await page.locator('#tab-build .live-order-heading > *').evaluateAll(ns=>ns.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,right:r.right,y:r.y,height:r.height}}));assert.ok(headerZones[0].right<=headerZones[1].x);assert.ok(Math.abs(headerZones[0].y+headerZones[0].height/2-headerZones[1].y-headerZones[1].height/2)<1,'order label/action vertically aligned at '+width);

   assert.deepEqual(await page.locator('#tab-build .d07-item-slot .game-icon img').evaluateAll(ns=>ns.map(n=>Number(n.getAttribute('src').match(/item\/(\d+)/)[1]))),order);
   assert.deepEqual(await page.locator('#tab-build .live-trail-number').allTextContents(),['1','2','3','4','5','6']);
   assert.equal(await page.locator('#live-variant-pills button').nth(i).getAttribute('aria-pressed'),'true');
   assert.ok(await page.locator('#tab-build .is-complete').count()>=1,'observed Cutelo marked complete');
   const extras=[...new Set([...integration.rows[i].items.complement,...integration.rows[i].items.situational])];
   assert.equal(await page.locator('#tab-build .live-build-extras .game-icon').count(),extras.length);
   assert.equal(await page.locator('#tab-build .live-build-extras .game-icon').first().getAttribute('title'),integration.names[String(extras[0])]);
   assert.equal(await page.locator('#tab-comparison .d07-item-slots').count(),0,'VS has no duplicate inventories');
   assert.equal(await page.locator('#tab-comparison .d07-duel-row > .d07-duel-value').count(),6);
  }
  await page.locator('#live-variant-pills button').first().focus();await page.evaluate(()=>{globalThis.focusedPill=document.activeElement;tick();tick()});assert.equal(await page.evaluate(()=>document.activeElement===focusedPill&&focusedPill.isConnected),true,'polling preserves the focused DOM node');

  await page.evaluate(data=>{quickBuildCatalog.equipment=new Map(Object.entries(data.details).map(([id,row])=>[Number(id),row]));quickBuildCatalog.guidance={[state.purchase_guide.editorial_id]:{3071:{when:'Condição editorial da variante de prova.'}}};},integration);
  const itemNote=page.locator('#live-item-note');assert.match(await itemNote.innerText(),/Clique em um item/);
  const noItemPost=await page.evaluate(()=>planPosts.length),guideBeforeInspect=await page.evaluate(()=>JSON.stringify(state.purchase_guide));
  const orderButtons=page.locator('#tab-build .d07-item-slots > button');assert.equal(await orderButtons.count(),6);
  for(let i=0;i<6;i++){
   const button=orderButtons.nth(i),id=await button.getAttribute('data-item-id');await button.click();
   assert.equal(await button.getAttribute('aria-pressed'),'true');assert.equal(await button.evaluate(n=>getComputedStyle(n).borderTopColor),'rgb(41, 211, 255)');
   assert.equal(await itemNote.locator(':scope > strong').innerText(),integration.names[id]);
   assert.match(await itemNote.locator(':scope > small').innerText(),/Custo do catálogo/);
   assert.equal(await button.getAttribute('aria-controls'),'live-item-note');
  }
  const cutelo=page.locator('#tab-build .d07-item-slots > button[data-item-id="3071"]');await cutelo.focus();await page.keyboard.press('Enter');assert.match(await itemNote.innerText(),/Condição editorial da variante de prova/);
  const extraButtons=page.locator('#tab-build .live-build-extras > button');assert.ok(await extraButtons.count()>0);
  const dance=page.locator('#tab-build .live-build-extras > button[data-item-id="6333"]');await dance.focus();await page.keyboard.press('Space');assert.match(await itemNote.innerText(),/Armadura e adiamento de parte do dano recebido/);
  assert.equal(await dance.getAttribute('aria-pressed'),'true');
  await page.evaluate(()=>{const row=quickBuildCatalog.equipment.get(6692);quickBuildCatalog.equipment.set(6692,{...row,attributes:''});});
  await page.locator('#tab-build .d07-item-slots > button[data-item-id="6692"]').click();assert.match(await itemNote.innerText(),/Item cadastrado na ordem ou no fechamento/,'clean role fallback without invented advice');
  await page.evaluate(()=>{globalThis.savedNoteMetadata=quickBuildCatalog.equipment.get(6692);quickBuildCatalog.equipment.set(6692,{...savedNoteMetadata,attributes:'Atributos locais de prova.'})});
  await page.locator('#tab-build .d07-item-slots > button[data-item-id="6692"]').click();assert.match(await itemNote.innerText(),/Atributos locais de prova/);
  await page.evaluate(()=>quickBuildCatalog.equipment.delete(6692));await page.locator('#tab-build .d07-item-slots > button[data-item-id="6692"]').click();assert.match(await itemNote.innerText(),/Custo não informado no catálogo local/,'no fabricated cost');await page.evaluate(()=>quickBuildCatalog.equipment.set(6692,savedNoteMetadata));

  await page.locator('.live-next-icon').click();assert.equal(await itemNote.locator(':scope > strong').innerText(),await page.evaluate(()=>state.purchase_guide.target.name));
  assert.equal(await page.evaluate(()=>planPosts.length),noItemPost);assert.equal(await page.evaluate(()=>JSON.stringify(state.purchase_guide)),guideBeforeInspect,'item consultation never edits or sends a plan');
  const noteBox=await itemNote.boundingBox(),listBox=await page.locator('#tab-build .live-item-lists').boundingBox();
  if(width>600)assert.ok(noteBox.x>=listBox.x+listBox.width,'description occupies right side on wide card');else assert.ok(noteBox.y>=listBox.y+listBox.height,'note stacks at narrow width');
  for(const n of await page.locator('.live-item-layout,#live-item-note,#tab-comparison .d07-versus').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'inspection/duel width '+width);
  const before=await page.evaluate(()=>planPosts.length);await page.evaluate(()=>{tick();tick()});assert.equal(await page.evaluate(()=>planPosts.length),before,'never posts automatically');
  for(let i=0;i<3;i++){
   await page.locator('#live-variant-pills button').nth(i).click();await page.waitForFunction(n=>planPosts.length===n&&!preparationPlanning,before+i+1);
   assert.equal(await page.locator('#live-variant-pills button').nth(i).getAttribute('aria-pressed'),'true');
   assert.equal(await page.evaluate(()=>preparationBuildVariants.get(quickBuildContext(64,'RIFT','JUNGLE',false))),integration.rows[i].id,'pill selection is shared with Preparation');
   assert.match(await page.locator('#live-item-note').innerText(),/Clique em um item/,'new variant clears previous contextual item note');
   assert.deepEqual(await page.locator('#tab-build .d07-item-slot .game-icon img').evaluateAll(ns=>ns.map(n=>Number(n.getAttribute('src').match(/item\/(\d+)/)[1]))),selections[i].purchase_order);
  }
  const prior=await page.locator('#tab-build').innerText();await page.evaluate(()=>{planFailure=true});await page.locator('#live-variant-pills button').first().click();await page.waitForFunction(()=>!preparationPlanning);assert.equal(await page.locator('#tab-build').innerText(),prior,'failed send keeps confirmed variant');
  await page.evaluate(()=>{planFailure=false;publishedPreparationBuilds.clear();integrationCard={...integrationCard,variants:{...integrationCard.variants,[integrationRows[1].id]:{...integrationCard.variants[integrationRows[1].id],purchase:{...integrationCard.variants[integrationRows[1].id].purchase,routes:{}}}}};renderSmartTab()});assert.equal(await page.locator('#live-variant-pills button').nth(1).isDisabled(),false,'D92 permits catalog variant without inventing a full purchase sequence');
  const rowsRects=await page.locator('#tab-build .d07-item-slot').evaluateAll(ns=>ns.map(n=>n.getBoundingClientRect().y));assert.equal(new Set(rowsRects).size,1,'six slots stay in a single row');
  for(const n of await page.locator('#tab-build,#tab-own-purchase,#tab-comparison,.live-build-extras').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'D91 panel width '+width);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  const finalTrail=await page.locator('#tab-build').innerText();await page.evaluate(()=>{state.client_session.phase='EndOfGame';fresh=false;tick()});
  for(const pill of await page.locator('#live-variant-pills button').all())assert.equal(await pill.isDisabled(),true);
  await page.evaluate(()=>showPrep(0));const postsBeforeFinal=await page.evaluate(()=>planPosts.length);await page.locator('#prep-send').click();await page.waitForFunction(n=>planPosts.length===n+1&&!preparationPlanning,postsBeforeFinal);
  assert.equal(await page.locator('#tab-build').innerText(),finalTrail,'future Preparation plan never rewrites the retained final read');

  await page.evaluate(data=>{
   state.client_session.phase='InProgress';fresh=true;state.app.match_session='d92';clearFinalMatchReading();activate();
   integrationRows=[...data.rows,...data.extra_rows];integrationCards={'64':data.card,...data.extra_cards};
   quickBuildCatalog={patch:data.patch,revision:'d92-real-catalog',item_names:data.names,rune_names:{8010:'Conquistador'},equipment:new Map(),boots:new Set(integrationRows.flatMap(row=>row.items.boots)),byChampion:indexQuickBuilds(integrationRows)};
   players.ally[0]={...players.ally[0],self:true,champion:'Camille',champion_id:164,role:'TOP',observed_role:'TOP'};
   players.ally[1].role='JUNGLE';players.ally[2]={...players.ally[2],self:false,champion:'Ahri',champion_id:103,role:'MID',observed_role:'MID'};
   players.enemy[0]={...players.enemy[0],champion:'Camille',champion_id:164,role:'TOP'};players.enemy[1].role='MID';
   state.snapshot.player={champion:'Camille',role:'TOP',team:'ORDER'};
   publishedPreparationBuilds.clear();preparationBuildEdits.clear();tick();
  },integration);
  const camille=integration.extra_rows.filter(row=>row.champion_id===164&&row.role==='TOP');assert.equal(camille.length,4);
  assert.deepEqual(await page.locator('#live-variant-pills button').allTextContents(),camille.map(row=>row.name),'all four exact catalog names, no fixed labels');
  for(let i=0;i<camille.length;i++){
   const beforePost=await page.evaluate(()=>planPosts.length);await page.locator('#live-variant-pills button').nth(i).click();await page.waitForFunction(n=>planPosts.length===n+1&&!preparationPlanning,beforePost);
   assert.equal(await page.locator('#live-variant-pills button').nth(i).getAttribute('aria-pressed'),'true');
   assert.equal(await page.locator('#tab-build .d07-item-slot .game-icon').count(),6,'Camille has six actual registered final items for variant '+i);
   assert.equal(await page.locator('#tab-build .d07-item-slot').count(),6);
   const posted=await page.evaluate(()=>planPosts.at(-1));assert.equal(posted.editorial_id,camille[i].id);
   assert.match(await page.locator('#live-next-content').innerText(),new RegExp(integration.names[String((posted.purchase_order||camille[i].items.core)[0])].replace(/[.*+?^${}()|[\]\\]/g,'\\$&')));
   assert.equal(await page.locator('#tab-build .live-build-extras .game-icon').count(),new Set([...camille[i].items.complement,...camille[i].items.situational]).size);
   const rects=await page.locator('#tab-build .d07-item-slot').evaluateAll(ns=>ns.map(n=>n.getBoundingClientRect().y));assert.equal(new Set(rects).size,1);
  }
  assert.ok(await page.evaluate(()=>planPosts.some(body=>body.champion_id===164&&!body.purchase_order)),'partially reviewed variants use existing four-field plan, no invented complete order');
  const ownGuide=await page.evaluate(()=>JSON.stringify(state.purchase_guide)),ownPosts=await page.evaluate(()=>planPosts.length);
  await page.locator('#tab-rosters .d07-team-ally .d07-tab-player').nth(2).click();
  const ahri=integration.extra_rows.filter(row=>row.champion_id===103&&row.role==='MID');
  assert.equal(ahri.length,3);assert.deepEqual(await page.locator('#tab-instant-build .tab-instant-variant').allTextContents(),ahri.map(row=>row.name));
  for(let i=0;i<ahri.length;i++){
   await page.locator('#tab-instant-build .tab-instant-variant').nth(i).click();
   assert.equal(await page.locator('#tab-instant-build .tab-instant-items > .game-icon').count(),6,'Ahri complete consulted final build');
   assert.equal(await page.locator('#tab-instant-build .tab-instant-empty').count(),0);
   assert.equal(await page.locator('#tab-instant-build .tab-instant-variant').nth(i).getAttribute('aria-pressed'),'true');
   await page.evaluate(()=>tick());assert.equal(await page.locator('#tab-instant-build .tab-instant-variant').nth(i).getAttribute('aria-pressed'),'true','consultation survives polling');
  }
  let instantBox=await page.locator('#tab-instant-build').boundingBox(),parentBox=await page.locator('.live-build-consultation').boundingBox(),trailBox=await page.locator('#tab-build').boundingBox();
  assert.ok(instantBox.width>=parentBox.width-2);assert.ok(instantBox.y>=trailBox.y+trailBox.height,'consulted build below own trail');
  await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').first().click();
  assert.deepEqual(await page.locator('#tab-instant-build .tab-instant-variant').allTextContents(),camille.map(row=>row.name));
  for(let i=0;i<camille.length;i++){
   await page.locator('#tab-instant-build .tab-instant-variant').nth(i).click();assert.equal(await page.locator('#tab-instant-build .tab-instant-items > .game-icon').count(),6,'all four Camille consulted final builds');
  }
  assert.equal(await page.evaluate(()=>JSON.stringify(state.purchase_guide)),ownGuide,'consulted variant never changes own guide');assert.equal(await page.evaluate(()=>planPosts.length),ownPosts,'consultation never posts a plan');
  await page.evaluate(()=>{quickBuildCatalog={...quickBuildCatalog,byChampion:indexQuickBuilds(integrationRows.filter(row=>row.champion_id!==164 || row.role!=='TOP' || integrationRows.filter(r=>r.champion_id===164&&r.role==='TOP').slice(0,2).some(r=>r.id===row.id)))};renderSmartTab()});
  assert.equal(await page.locator('#live-variant-pills button').count(),2,'no manufactured third variant');assert.equal(await page.locator('#tab-instant-build .tab-instant-variant').count(),2);
  for(const n of await page.locator('#tab-own-purchase,#tab-instant-build,.live-variant-pills,.tab-instant-variants,.tab-instant-items').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'D92 no horizontal overflow '+width);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);

  await page.evaluate(data=>{
   globalThis.realGuideBeforeDemo=JSON.stringify(state.purchase_guide);globalThis.realVariantBeforeDemo=preparationBuildVariants.get(quickBuildContext(164,'RIFT','TOP',false));globalThis.realSnapshotBeforeDemo=JSON.parse(JSON.stringify(state.snapshot));
   quickBuildCatalog={...quickBuildCatalog,byChampion:indexQuickBuilds(integrationRows),equipment:new Map(Object.entries(data.details).map(([id,row])=>[Number(id),row])),item_details:data.details};
   renderSmartTab();preparationBuildVariants.set(quickBuildContext(164,'RIFT','TOP',true),integrationRows.filter(row=>row.champion_id===164&&row.role==='TOP')[3].id);
   state.app.mode='demo';state.app.connection='demo';fresh=true;
   globalThis.setDemoChampion=(id,role,name)=>{
    Object.assign(state.draft_plan_catalog.plans[0],{ownId:id,ownName:name,role,opponentId:role==='MID'?238:234,opponentName:role==='MID'?'Zed':'Viego'});
    state.snapshot.player={champion:name,role,team:'ORDER'};renderSmartTab();
   };
   setDemoChampion(164,'TOP','Camille');
  },integration);
  const demoPosts=await page.evaluate(()=>planPosts.length);
  await page.locator('#live-variant-pills button').first().click();assert.equal(await page.evaluate(()=>preparationBuildVariants.get(quickBuildContext(164,'RIFT','TOP',true))),integration.extra_rows.find(row=>row.champion_id===164&&row.role==='TOP').id,'same-champion real-to-Demo transition binds local click handlers');assert.equal(await page.evaluate(()=>planPosts.length),demoPosts);
  for(const champion of [{id:103,role:'MID',name:'Ahri'},{id:64,role:'JUNGLE',name:'Lee Sin'}]){
   await page.evaluate(c=>setDemoChampion(c.id,c.role,c.name),champion);
   const available=[...integration.rows,...integration.extra_rows].filter(row=>row.champion_id===champion.id&&row.role===champion.role);
   assert.deepEqual(await page.locator('#live-variant-pills button').allTextContents(),available.map(row=>row.name));
   const targetIds=[];
   for(let i=0;i<available.length;i++){
    const pill=page.locator('#live-variant-pills button').nth(i);assert.equal(await pill.isDisabled(),false,'own Demo variant enabled');await pill.click();
    assert.equal(await page.locator('#live-variant-pills button').nth(i).getAttribute('aria-pressed'),'true');
    assert.equal(await page.locator('#live-variant-pills button').nth(i).evaluate(n=>getComputedStyle(n).opacity),'1');
    assert.equal(await page.locator('#live-variant-pills button').nth(i).evaluate(n=>getComputedStyle(n).borderTopColor),'rgb(41, 211, 255)');
    assert.equal(await page.locator('#tab-build .d07-item-slot .game-icon').count(),6,'own Demo six actual items');
    const expected=await page.evaluate(c=>{
     const own=d07ExampleRoster('ally',state.draft_plan_catalog.plans[0]).find(row=>row.self);
     const build=d07TabBuildData(own,state.purchase_guide,state.draft_plan_catalog.plans[0],true,'RIFT');return {ids:build.planned.map(item=>item.id),target:build.target,extras:build.extras.map(item=>item.id)};
    },champion);
    assert.deepEqual(await page.locator('#tab-build .d07-item-slot .game-icon img').evaluateAll(ns=>ns.map(n=>Number(n.getAttribute('src').match(/item\/(\d+)/)[1]))),expected.ids);
    assert.equal(await page.locator('#tab-build .live-build-extras .game-icon').count(),expected.extras.length);
    assert.ok(expected.target&&expected.target.remaining_cost>=0,'next Demo item and known local cost');targetIds.push(expected.target.id);
    assert.equal(await page.locator('#live-next-content .live-next-item img').getAttribute('src'),'/assets/game/item/'+expected.target.id+'.png');
    assert.match(await page.locator('#live-next-content .live-next-item').innerText(),new RegExp(expected.target.name.replace(/[.*+?^${}()|[\]\\]/g,'\\$&')));
    const percent=expected.target.remaining_cost===0?100:Math.min(100,1800/expected.target.remaining_cost*100);
    assert.ok(Math.abs(await page.locator('.live-gold-progress > span').evaluate(n=>parseFloat(n.style.width))-percent)<0.001);
    assert.equal(await page.evaluate(()=>planPosts.length),demoPosts,'Demo never posts to real guide');
    const y=await page.locator('#tab-build .d07-item-slot').evaluateAll(ns=>ns.map(n=>n.getBoundingClientRect().y));assert.equal(new Set(y).size,1);
    await page.evaluate(()=>tick());assert.equal(await page.locator('#live-variant-pills button').nth(i).getAttribute('aria-pressed'),'true','Demo selection survives polling');
   }
   if(champion.id===103)assert.ok(new Set(targetIds).size>=2,'Ahri differing variants immediately change next item');
  }

  await page.evaluate(()=>{tabPanel.fields.gold=10000;tick()});assert.equal(await page.locator('.live-gold-progress').getAttribute('aria-valuenow'),'100');assert.equal(await page.locator('.live-gold-progress > span').evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(83, 217, 172)');
  await page.evaluate(()=>{tabPanel.fields.gold=0;tick()});assert.equal(await page.locator('.live-gold-progress').getAttribute('aria-valuenow'),'0');
  await page.evaluate(()=>{tabPanel.fields.gold=1800;tick()});
  assert.equal(await page.evaluate(()=>JSON.stringify(state.purchase_guide)),await page.evaluate(()=>realGuideBeforeDemo),'Demo keeps real guide unchanged');
  assert.equal(await page.evaluate(()=>preparationBuildVariants.get(quickBuildContext(164,'RIFT','TOP',false))),await page.evaluate(()=>realVariantBeforeDemo),'separate Demo/real variant contexts');
  await page.evaluate(()=>{state.app.mode='live';state.app.connection='connected';state.snapshot=realSnapshotBeforeDemo;tick()});
  assert.equal(await page.locator('#tab-build .d07-item-slot .game-icon').count(),6,'real variant restored without Demo leakage');
  for(const n of await page.locator('#tab-own-purchase,#tab-build,.live-variant-pills,.live-gold-progress').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'D93 no overflow '+width);
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  const bodies=await page.evaluate(()=>planPosts);allPosted.push(...bodies);
  assert.deepEqual(errors,[]);await page.close();
 }
 const backendValidation=execFileSync(path.join(process.cwd(),'runtime','python.exe'),['-c',`
import json,sys,threading
from pathlib import Path
from unittest.mock import Mock
from build_packages import load_package
from offline_builds import load_current
from server import CoachApp
app=object.__new__(CoachApp)
app.complete_builds=load_package(Path('offline-data/build-patches'),include_item_names=True)
app.offline_builds=load_current()
app.champion_cards=json.loads(Path('offline-data/build-patches/champion-cards-p15.json').read_text(encoding='utf-8-sig'))
app.settings={'mode':'live'}
app.snapshot=None
app.engine=Mock(session_id="fixture")
app.stop_event=threading.Event()
app.lock=threading.RLock()
app.purchase_guide=Mock()
app.purchase_guide.set_build.return_value={'message':'fixture'}
app.purchase_overlay_plan=None
app._clear_purchase_overlay=Mock()
app.saved_purchase_plans=Mock()
app.saved_purchase_plans.save.return_value=False
bodies=json.load(sys.stdin)
for body in bodies:
    app.preparation_plan(body)
    row=next(r for r in app.complete_builds['builds'] if r['id']==body['editorial_id'])
    assert app.purchase_guide.set_build.call_args.kwargs['build']['core_ids']==body.get('purchase_order',row['items']['core'])
print('PASS existing Python preparation_plan validates '+str(len(bodies))+' frontend payloads without storage/network')
`],{input:JSON.stringify(allPosted),encoding:'utf8'});console.log(backendValidation.trim());
 console.log('PASS D08.5.95: 42/38/34px icons, all native item buttons, editorial/guidance/role notes, click/Enter/Space with zero plan mutation, mirrored 44px duel with connected comparison rows and proportional/unknown meters; D94 preserved: one baseline cost line/styles, borderless order/separator, compact label/counter/action alignment, 34/30px icons, no repeated variant and responsive geometry; D93 preserved: enabled real/Demo own variants, six complete items/extras/active style, immediate local target/cost/gold bar, Demo zero POST and real isolation in 1440/800/480; D92 preserved: exact dynamic 2/3/4 variants, real Camille/Ahri/Lee six items/closures, full-width allied/enemy consultation, isolated choices and partial route without forged order; D91 preserved: real Lee Sin catalog Preparation->guide and three pills, exact six purchase IDs/completions/extras, failure/no automatic posts/route gap/single-row, VS without items; D90 preserved: larger metrics, gold progress/blocked/zero/missing, compact trail/action, VS/portraits, three briefings and manual details; D89 preserved: one broadcast strip/score/cards, no duplicated objectives, proportional equipment/tie/missing, lane glyphs and responsive geometry; D88 preserved: three-zone header/alignment/no overlap, four solid colored silhouettes, responsive narrow wrap; D87 preserved: per-team objectives/update/unknown, gold ahead/behind/tie/unavailable, responsive proportions; D86 preserved: Python DemoSource -> Engine -> ten live-rendered loadouts, scripted Demo coherence/real isolation, larger typography/assets, five classic-style SVGs, consultation/final and 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
