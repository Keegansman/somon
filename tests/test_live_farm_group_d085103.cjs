'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
let source=fs.readFileSync(path.join(__dirname,'test_live_item_duel_d08595.cjs'),'utf8');
source=source.replace('function renderChart(){}',"${cut('  function renderChart(', '  function renderAlerts(')} ${cut('  function confirmedFriend(', '  function friendKey(')}");
const marker="  const all=page.locator('#tab-rosters .d07-tab-player')";
const checks=String.raw`
  await page.evaluate(()=>{
   globalThis.farmSaved={app:{...state.app},snapshot:JSON.parse(JSON.stringify(state.snapshot)),client:JSON.parse(JSON.stringify(state.client_session)),friends:state.friend_highlights,plan:JSON.parse(JSON.stringify(state.draft_plan_catalog.plans[0]))};
   globalThis.originalFarm=$('farm-chart');state.snapshot.samples=[{time:60,cs_per_min:4},{time:300,cs_per_min:5},{time:600,cs_per_min:7}];tick();
  });
  assert.deepEqual(await page.locator('.d07-equipment-tabs button').allTextContents(),['Balança','Ouro no tempo','Seu farm']);
  assert.equal(await page.locator('#view-dashboard summary').filter({hasText:/Objetivos e eventos observados|Perfis e amigos na partida|Seu farm ao longo da sessão/}).count(),0);
  const geometry=()=>page.locator('#tab-equipment,.d07-equipment-context,.d07-equipment-chart,#tab-rosters').evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {height:r.height,top:r.top+scrollY}}));
  const baseline=await geometry();
  for(const name of ['Seu farm','Ouro no tempo','Balança','Seu farm']){
   await page.getByRole('button',{name,exact:true}).click();assert.deepEqual(await geometry(),baseline,'stable three-tab geometry '+width+' '+name);
   assert.equal(await page.getByRole('button',{name,exact:true}).getAttribute('aria-pressed'),'true');
  }
  const farm=page.locator('#farm-chart');assert.equal(await farm.count(),1);assert.equal(await farm.evaluate(n=>n===originalFarm),true,'same moved SVG');
  assert.equal(await farm.isVisible(),true);assert.equal(await page.locator('#tab-equipment #live-farm-graph').count(),1);
  await page.waitForFunction(()=>{const n=document.getElementById('farm-chart'),r=n.getBoundingClientRect();return Math.abs(n.viewBox.baseVal.width-r.width)<.1&&Math.abs(n.viewBox.baseVal.height-r.height)<.1});
  const curve=page.locator('#chart-line');assert.equal(((await curve.getAttribute('d')).match(/C/g)||[]).length,2);assert.doesNotMatch(await curve.getAttribute('d'),/L|NaN|Infinity/);
  assert.equal(await page.locator('#chart-x0').textContent(),'1:00');assert.equal(await page.locator('#chart-x2').textContent(),'10:00');
  assert.equal(await farm.evaluate(n=>getComputedStyle(n.querySelector('text')).fontSize),'11px');
  assert.ok(await farm.evaluate(n=>{const m=n.getScreenCTM();return Math.abs(m.a-1)<.001&&Math.abs(m.d-1)<.001}));
  assert.ok(await curve.evaluate(n=>{const svg=n.ownerSVGElement,p=n.getPointAtLength(n.getTotalLength());return Math.abs(p.x-(svg.viewBox.baseVal.width-10))<.1}),'farm uses full plot width');
  const input=await page.evaluate(()=>JSON.stringify(state.snapshot.samples));await page.evaluate(()=>renderChart(state.snapshot.samples));assert.equal(await page.evaluate(()=>JSON.stringify(state.snapshot.samples)),input,'no source mutation');
  await page.evaluate(()=>renderChart([{time:NaN,cs_per_min:2},{time:2,cs_per_min:-1},{time:null,cs_per_min:0}]));assert.equal(await curve.getAttribute('d'),'');assert.equal(await page.locator('#chart-empty').isVisible(),true);
  await page.evaluate(()=>renderChart([{time:60,cs_per_min:4}]));assert.match(await curve.getAttribute('d'),/^M/);assert.doesNotMatch(await curve.getAttribute('d'),/C/);assert.equal(await page.locator('#chart-point').isVisible(),true);
  await page.evaluate(()=>renderChart(state.snapshot.samples));
  await page.getByRole('button',{name:'Balança',exact:true}).click();assert.equal(await farm.isVisible(),false);assert.equal(await page.locator('#live-reference-compat #farm-chart').count(),1,'chart parked without duplicate');
  await page.getByRole('button',{name:'Seu farm',exact:true}).click();
  for(const n of await page.locator('#tab-equipment,.d07-equipment-context,#live-farm-graph,.d07-farm-time .chart-wrap').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth&&n.scrollHeight<=n.clientHeight+1),true,'farm fits '+width);
  await page.evaluate(()=>{state.client_session.party_size=5;state.friend_highlights={available:true,fresh:true,players:[]};renderSmartTab()});
  assert.equal(await page.locator('.tab-group-icon').count(),0,'party size never marks players');
  await page.evaluate(()=>{
   const p=players.ally[1];globalThis.friendRow={team:'ally',self:false,friend:true,champion:p.champion,champion_id:p.champion_id};
   state.friend_highlights={available:true,fresh:true,players:[friendRow,{...friendRow,team:'enemy'},{team:'ally',self:true,friend:true,champion:players.ally[0].champion,champion_id:players.ally[0].champion_id}]};renderSmartTab();
  });
  const friend=page.locator('.d07-team-ally .d07-tab-player').nth(1).locator('.tab-group-icon');assert.equal(await friend.count(),1,'friend response refreshes otherwise unchanged row');
  assert.equal(await page.locator('.d07-team-enemy .tab-group-icon,.is-self .tab-group-icon').count(),0);
  assert.equal(await friend.getAttribute('title'),'No seu grupo / lobby');assert.match(await friend.getAttribute('aria-label'),/Amigo confirmado.*lobby não informada/);
  assert.equal(await friend.locator('use').getAttribute('href'),'#i-people');assert.equal(await friend.evaluate(n=>getComputedStyle(n).width),'15px');assert.equal(await friend.evaluate(n=>getComputedStyle(n).color),'rgb(41, 211, 255)');
  await page.evaluate(()=>{state.friend_highlights.fresh=false;renderSmartTab()});assert.equal(await page.locator('.tab-group-icon').count(),0,'stale clears');
  await page.evaluate(()=>{state.friend_highlights.fresh=true;state.friend_highlights.players=[{...friendRow,champion_id:999999}];renderSmartTab()});assert.equal(await page.locator('.tab-group-icon').count(),0,'wrong champion id rejected');
  await page.evaluate(()=>{state.friend_highlights.players=[friendRow,{...friendRow}];renderSmartTab()});assert.equal(await page.locator('.tab-group-icon').count(),0,'ambiguous friendship rejected');
  await page.evaluate(()=>{state.friend_highlights.players=[friendRow];state.app.last_read_at+=1;tick();state.client_session.phase='EndOfGame';fresh=false;state.friend_highlights={available:false,fresh:false,players:[]};state.snapshot.samples=[];tick()});
  assert.equal(await page.locator('#match-final-notice').isVisible(),true);assert.equal(await page.locator('.tab-group-icon').count(),1,'final reading keeps observed friend');assert.equal(await page.locator('#chart-x2').textContent(),'10:00','final reading keeps farm series');
  await page.evaluate(()=>clearFinalMatchReading());assert.equal(await curve.getAttribute('d'),'','clear removes final farm');assert.equal(await page.locator('.tab-group-icon').count(),0);
  await page.evaluate(()=>{Object.assign(state.draft_plan_catalog.plans[0],{briefing:[],strengths:'Forças de prova',limits:'Limites de prova'});state.app.mode='demo';state.client_session.phase='InProgress';activate();state.snapshot.samples=[{time:30,cs_per_min:2},{time:120,cs_per_min:4}];state.friend_highlights={available:true,fresh:true,players:[friendRow]};tick()});
  assert.equal(await farm.isVisible(),true);assert.match(await curve.getAttribute('d'),/C/);assert.equal(await page.locator('.tab-group-icon').count(),0,'Demo never receives a real friendship badge');
  await page.evaluate(()=>{d07EquipmentView='balance';Object.assign(state.app,farmSaved.app);state.snapshot=farmSaved.snapshot;state.client_session=farmSaved.client;state.friend_highlights=farmSaved.friends;state.draft_plan_catalog.plans[0]=farmSaved.plan;fresh=true;lastRealMatchReading=null;finalMatchVisible=false;d07TabKey='';d07OverviewKey='';tick()});
`;
if(!source.includes(marker))throw new Error('D95 fixture insertion point missing');
source=source.replace(marker,checks+'\n'+marker).replace('PASS D08.5.95:','PASS D08.5.103: three stable tabs, reused smooth full-width farm SVG, empty/single/frozen/demo data and confirmed-friend icon lifecycle in 1440/800/480; D95 preserved:');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;test._compile(source,__filename);
