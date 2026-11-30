'use strict';
// Extend the integrated D95 browser fixture; retain its local catalog and all regressions.
const fs=require('node:fs'),Module=require('node:module'),path=require('node:path');
const fixture=fs.readFileSync(path.join(__dirname,'test_live_item_duel_d08595.cjs'),'utf8');
const marker='  const before=await page.evaluate(()=>planPosts.length);';
if(!fixture.includes(marker))throw new Error('D95 fixture insertion point missing');
const checks=String.raw`
  assert.deepEqual(await page.evaluate(()=>{
   let p=[];p=d07SampleEquipment(p,10,200);p=d07SampleEquipment(p,20,300);p=d07SampleEquipment(p,40,350);p=d07SampleEquipment(p,41,-400);
   return {points:p,invalid:d07SampleEquipment(p,NaN,0),restart:d07SampleEquipment(p,2,100)};
  }),{points:[[10,200],[40,350],[41,-400]],invalid:[[10,200],[40,350],[41,-400]],restart:[[2,100]]});
  await page.evaluate(()=>{
   globalThis.timeSaved={snapshot:JSON.parse(JSON.stringify(state.snapshot)),app:{...state.app},phase:state.client_session.phase,view:currentView,prices:tabPanel.tab.equipment_prices};
   tabPanel.tab.equipment_prices=Object.fromEntries([...players.ally,...players.enemy].flatMap(player=>player.items.map(item=>[item.id,1000])));
   state.app.mode='live';state.app.match_session='time-fixture';state.app.session_complete=false;state.client_session.phase='InProgress';fresh=true;
   d07EquipmentTimeline={session:null,points:[]};currentView='home';state.snapshot.game_time=100;renderSmartTab();
   state.snapshot.game_time=130;renderSmartTab();currentView='dashboard';tick();
  });
  assert.deepEqual(await page.evaluate(()=>d07EquipmentTimeline.points.map(p=>p[0])),[100,130],'capture continues in another view');
  await page.getByRole('button',{name:'Ouro no tempo',exact:true}).click();
  const timeline=page.locator('.d07-equipment-time');
  assert.equal(await timeline.locator('svg').count(),1);assert.equal(await timeline.locator('clipPath').count(),2);
  assert.equal(await timeline.locator('.equipment-zero').count(),1);assert.match(await timeline.innerText(),/0 g/);
  assert.equal(await timeline.locator('svg').getAttribute('preserveAspectRatio'),null);
  assert.ok(await timeline.locator('text').filter({hasText:'0m'}).count());
  const beforeFinal=await page.evaluate(()=>JSON.stringify(d07EquipmentTimeline.points));
  await page.evaluate(()=>{state.client_session.phase='EndOfGame';fresh=false;tick()});
  assert.equal(await page.evaluate(()=>JSON.stringify(d07EquipmentTimeline.points)),beforeFinal,'post-game retains series');
  assert.equal(await timeline.locator('svg').count(),1,'frozen chart remains visible');
  await page.evaluate(()=>{clearFinalMatchReading()});assert.deepEqual(await page.evaluate(()=>d07EquipmentTimeline.points),[],'clear drops series');
  await page.evaluate(()=>{state.client_session.phase='ReadyCheck';d07EquipmentTimeline={session:'old',points:[[1,3]]};renderSmartTab()});
  assert.deepEqual(await page.evaluate(()=>d07EquipmentTimeline.points),[],'new ready check resets series');
  await page.evaluate(()=>{state.client_session.phase='InProgress';fresh=true;state.app.match_session='another-time-session';state.snapshot.game_time=20;tick()});
  assert.deepEqual(await page.evaluate(()=>d07EquipmentTimeline.points.map(p=>p[0])),[20],'new active session starts its own series');
  await page.evaluate(()=>{globalThis.single=JSON.stringify(d07EquipmentTimeline.points);tabPanel.tab.equipment_prices={};state.snapshot.game_time=60;tick()});
  assert.equal(await page.evaluate(()=>JSON.stringify(d07EquipmentTimeline.points)),await page.evaluate(()=>single),'unknown equipment prices never become a fabricated zero');
  await page.evaluate(()=>{d07EquipmentTimeline.points=[];d07OverviewKey='';tick()});
  assert.match(await timeline.innerText(),/Aguardando leituras completas/);
  await page.evaluate(()=>{state.app.mode='demo';state.client_session.phase='InProgress';activate();state.snapshot.game_time=600;tick()});
  assert.match(await timeline.innerText(),/Demonstração · curva ilustrativa/);
  assert.ok(await page.evaluate(()=>{const p=d07EquipmentHistory(true,600,700);return p.some(p=>p[1]<0)&&p.some(p=>p[1]>0)&&p.at(-1)[1]===700}));
  assert.deepEqual(await page.evaluate(()=>d07EquipmentTimeline.points),[],'demo never fills real series');
  for(const n of await page.locator('#tab-equipment,.d07-equipment-time,#tab-comparison,.d07-duel-rows,.d07-duel-row').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'D96 width '+width);
  const rows=page.locator('.d07-duel-row');assert.equal(await rows.count(),3);
  assert.deepEqual(await rows.evaluateAll(nodes=>nodes.map(n=>n.dataset.metric)),['kda','cs','gold']);
  for(const row of await rows.all()){
   const cells=await row.evaluate(n=>Array.from(n.children).map(c=>{const r=c.getBoundingClientRect();return {left:r.left,right:r.right}}));
   assert.ok(cells[0].right<=cells[1].left&&cells[1].right<=cells[2].left,'connected rows do not overlap '+width);
  }
  await page.getByRole('button',{name:'Balança',exact:true}).click();assert.equal(await page.locator('.d07-balance-track').count(),1);
  await page.evaluate(()=>{Object.assign(state.app,timeSaved.app);state.snapshot=timeSaved.snapshot;tabPanel.tab.equipment_prices=timeSaved.prices;state.client_session.phase=timeSaved.phase;fresh=true;currentView=timeSaved.view;lastRealMatchReading=null;finalMatchVisible=false;tick()});
`;
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;
test._compile(fixture.replace(marker,checks+'\n'+marker).replace('PASS D08.5.95:','PASS D08.5.96: session sampling, frozen/reset/demo isolation, time SVG and connected comparison rows in 1440/800/480; D95 preserved:'),__filename);
