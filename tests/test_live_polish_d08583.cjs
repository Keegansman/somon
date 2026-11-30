'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const src=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>src.slice(src.indexOf(a),src.indexOf(b,src.indexOf(a)));
const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jxO8AAAAASUVORK5CYII=','base64');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1100}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',r=>/\/assets\/game\/(?:champion\/58|item\/\d+)\.png/.test(r.request().url()) ? r.fulfill({contentType:'image/png',body:png}) : r.abort());
  await page.setContent(html.replace('<head>','<head><base href="http://fixture.invalid/">'));await page.addStyleTag({content:css});
  await page.addScriptTag({content:`
   const $=id=>document.getElementById(id),formatNumber=new Intl.NumberFormat('pt-BR'),formatDecimal=new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1});
   const rosterNumber=value=>value===null?'—':String(value);
   const roleNames={TOP:'Topo'},d07RoleLabels=roleNames;let connected=true,stopped=false,final=null,quickBuildCatalog=null;
   const retainedMatchReading=()=>final,syncFinalMatchReading=()=>{},renderChart=()=>{},currentMatchPanel=()=>panel;
   const tabPreparationSubject=()=>({id:58,name:'Renekton',role:'TOP',mode:'RIFT'}),d07Gold=value=>Number.isFinite(value)?formatNumber.format(value)+' g':'—';
   let state={settings:{health_threshold:30},champion_icons:{available:false,ready:0,champions:[]},app:{mode:'live',connection:'connected'},
    snapshot:{map_number:11,game_mode:'CLASSIC',player:{champion:'Unknown wire alias',role:'TOP'},allies:[{self:true,champion_id:58,champion:'Renekton',items_available:true,items:[{id:1036,name:'Espada Longa',count:1,slot:0}]}]}};
   let panel={fields:{gold:600,kills:2,deaths:1,assists:3,level:8,time:120}};
   state.purchase_guide={available:true,gold:600,target:{id:3071,name:'Cutelo Negro',remaining_cost:2000,total_cost:3000,owned_value:1000,needs_slot:false},
    affordable:[{id:3133,name:'Martelo de Caulfield',cost:550,total_cost:1050,needs_slot:false,consumes:[{id:1036,count:1}]}],upcoming:[{id:3067,name:'Gema Ardente',cost:800,missing_gold:200,needs_slot:false}]};
   ${cut('  function element(', '  function setValue(')}
   ${cut('  function numeric(', '  function createdDate(')}
   ${cut('  function gameAsset(', '  function purchaseOverlayControls(')}
   ${cut('  function championNameKey(', '  function playerProfilesKey(')}
   ${cut('  function renderSnapshot(', '  function canShowComparison(')}
   ${cut('  function renderLiveObjectives(', '  function renderSmartTab(')}
   document.querySelectorAll('.view').forEach(n=>n.hidden=n.id!=='view-dashboard');$('live-workspace').hidden=false;$('waiting-guide').hidden=true;$('mode-demo').disabled=false;
   function tick(){renderSnapshot();renderLiveMatchWorkspace(true,false,false,false,{target:state.purchase_guide?.target},panel)}
   tick();renderLiveObjectives([['Dragões',[0,0],2],['Arauto',[1,0],0],['Torres',[null,null],0]]);
  `});
  assert.deepEqual(errors,[]);
  await page.waitForFunction(()=>document.querySelector('.champion-own-portrait img')?.naturalWidth>0);
  assert.equal(await page.locator('.champion-own-portrait img').getAttribute('src'),'/assets/game/champion/58.png','observed ID works before catalog and despite player alias');
  assert.equal(await page.locator('.champion-own-portrait').evaluate(n=>getComputedStyle(n).opacity),'1');
  const avatar=await page.locator('.champion-emblem').boundingBox(),image=await page.locator('.champion-own-portrait img').boundingBox(),level=await page.locator('#player-level').boundingBox();
  assert.ok(image.width>=avatar.width-4&&image.height>=avatar.height-4,'image fills emblem '+JSON.stringify({avatar,image,level}));assert.ok(level.x>avatar.x+avatar.width/2&&level.y>avatar.y+avatar.height/2,'level bottom right');assert.equal(await page.locator('#player-level').innerText(),'8');
  assert.equal(await page.locator('#live-objectives').isVisible(),false);assert.equal(await page.locator('#live-objectives').locator('*').count(),0);
  assert.equal(avatar.width,48);assert.equal(avatar.height,48);
  assert.equal(await page.locator('#purchase-options').evaluate(n=>Boolean(n.closest('details'))),false);
  assert.equal(await page.locator('#live-purchase-components #purchase-options').count(),0);assert.equal(await page.locator('#purchase-options').count(),1);
  assert.equal(await page.locator('.live-component-row').count(),2);
  assert.match(await page.locator('.live-component-row').first().innerText(),/Martelo de Caulfield.*550 g.*Comprável agora/s);
  assert.equal(await page.locator('.live-component-row').first().getAttribute('data-state'),'ready');assert.equal(await page.locator('.live-component-row').first().locator('.live-component-state').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
  assert.match(await page.locator('.live-component-row').last().innerText(),/Faltam 200g/);assert.equal(await page.locator('.live-component-row').last().locator('.live-component-state').evaluate(n=>getComputedStyle(n).color),'rgb(245, 179, 1)');
  assert.match(await page.locator('.live-component-recipe').innerText(),/Espada Longa/);assert.equal(await page.locator('.live-component-recipe img').count(),3);
  assert.match(await page.locator('.live-item-progress').innerText(),/1.000 g.*2.000 g.*3.000 g/);assert.ok(Math.abs(await page.locator('.live-item-track > span').evaluate(n=>parseFloat(n.style.width))-100/3)<.01);
  assert.equal(await page.locator('.live-component-main .game-icon').first().evaluate(n=>getComputedStyle(n).width),'24px');
  await page.evaluate(()=>{panel.fields.gold=500;tick()});assert.match(await page.locator('.live-component-row').first().innerText(),/Faltam 50g/);
  await page.evaluate(()=>{panel.fields.gold=null;tick()});assert.match(await page.locator('.live-component-row').first().innerText(),/Saldo não informado/);
  await page.evaluate(()=>{panel.fields.gold=600;state.purchase_guide.inventory_full=true;state.purchase_guide.affordable[0].needs_slot=true;tick()});assert.match(await page.locator('.live-component-row').first().innerText(),/Sem vaga/);
  await page.evaluate(()=>{state.purchase_guide.affordable[0].needs_slot=false;tick()});assert.equal(await page.locator('.live-component-row').first().getAttribute('data-state'),'ready','combining provided consumed parts can free a slot');
  await page.evaluate(()=>{state.snapshot.allies[0].items=[];tick()});assert.equal(await page.locator('.live-component-recipe').count(),0,'no invented ownership');
  await page.evaluate(()=>{state.purchase_guide.upcoming[0].cost=1000;tick()});assert.match(await page.locator('.live-component-row').last().innerText(),/Faltam 400g/,'options change without gold change updates');
  await page.evaluate(()=>{final=JSON.parse(JSON.stringify({snapshot:state.snapshot,teams:{ally:state.snapshot.allies},panel,purchase_guide:state.purchase_guide,client_session:{queue_id:420,ranked_confirmed:true}}));state.snapshot=null;state.purchase_guide=null;renderSnapshot();renderLiveMatchWorkspace(true,false,false,false,{},null)});
  assert.equal(await page.locator('.champion-own-portrait img').getAttribute('src'),'/assets/game/champion/58.png');assert.equal(await page.locator('.live-component-row').count(),2,'final read retains components');
  await page.evaluate(()=>{final=null;state.app.mode='demo';state.snapshot={player:{champion:'Renekton',champion_id:58},allies:[],game_mode:'CLASSIC'};renderSnapshot();renderLiveMatchWorkspace(true,false,false,false,{target:{id:3071,name:'Cutelo Negro',remaining_cost:3000}},panel)});assert.equal(await page.locator('#purchase-options').isVisible(),false);assert.equal(await page.locator('#purchase-options').textContent(),'');
  await page.evaluate(()=>renderOwnChampionPortrait({champion_id:103,champion:'Ahri'}));await page.waitForFunction(()=>document.querySelector('.champion-own-portrait')._championPortrait.failed);
  assert.equal(await page.locator('.champion-own-portrait').evaluate(n=>getComputedStyle(n).opacity),'1');assert.equal(await page.locator('.champion-own-portrait .game-icon-fallback').isVisible(),true,'individual failure leaves fallback');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,'page width '+width);
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.83: actual portrait load/cold catalog/fallback/level, D89 portrait scale/no duplicate objectives, single visible component list/affordability/cost/owned chain/updates/final/Demo and 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
