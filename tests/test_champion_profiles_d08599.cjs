'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
let source=fs.readFileSync(path.join(__dirname,'test_live_item_duel_d08595.cjs'),'utf8');
const profiles=JSON.parse(fs.readFileSync('web/champion-profiles.json','utf8'));
const plan=JSON.parse(fs.readFileSync('offline-data/draft-plans.json','utf8')).plans.find(row=>row.ownId===58&&row.opponentId===24);
source=source.replace('const actions=[],requests=[];','const actions=[],requests=[],profileRequests=[];const profileFixture='+JSON.stringify(profiles)+';const specificProfilePlan='+JSON.stringify(plan)+';');
const stub='requests.push(url);return new Promise(()=>{});';
if(!source.includes(stub))throw new Error('API fixture missing');
source=source.replace(stub,"if(url==='/champion-profiles.json'){requests.push(url);return new Promise((resolve,reject)=>profileRequests.push({resolve,reject}));}"+stub);
const marker="  const all=page.locator('#tab-rosters .d07-tab-player')";
const checks=String.raw`
  const specificProfilePlan=JSON.parse(fs.readFileSync('offline-data/draft-plans.json','utf8')).plans.find(row=>row.ownId===58&&row.opponentId===24);
  assert.equal(await page.evaluate(()=>profileRequests.length),1,'one lazy local request');
  await page.evaluate(()=>{
   globalThis.profileSaved={app:{...state.app},snapshot:JSON.parse(JSON.stringify(state.snapshot)),players:JSON.parse(JSON.stringify(players)),plan:JSON.parse(JSON.stringify(state.draft_plan_catalog.plans[0]))};
   Object.assign(state.draft_plan_catalog.plans[0],specificProfilePlan);state.app.mode='demo';activate();d07SelectedRole='JUNGLE';renderSmartTab();d07SelectedRole='MID';renderSmartTab();
  });
  assert.match(await page.locator('#tab-plan').innerText(),/Carregando perfis locais/);
  await page.evaluate(async()=>{profileRequests[0].resolve(profileFixture);await loadTabChampionProfiles.pending});
  assert.match(await page.locator('#tab-plan').innerText(),/Contra Zed/,'late response applies current selection, not previous lane');
  assert.equal(await page.locator('#tab-plan .tab-profile-plan').count(),1);
  const pairs=[['Renekton','Jax'],['Lee Sin','Viego'],['Ahri','Zed'],['Jhin','Caitlyn'],['Leona','Bardo']];
  for(let index=0;index<5;index++){
   await page.locator('#tab-rosters .d07-team-enemy .d07-tab-player').nth(index).click();
   const panel=page.locator('#tab-plan'),text=await panel.innerText();
   for(const name of pairs[index])assert.ok(text.includes(name),'named pair '+pairs[index]);
   assert.doesNotMatch(text,/Ficha indisponível/);assert.equal(await panel.locator('.tab-profile-spike').count(),2);
   if(index===0){assert.equal(await panel.locator('.draft-plan-brief > li').count(),3);assert.equal(await panel.locator('details').evaluate(n=>n.open),false);assert.ok(text.includes(specificProfilePlan.briefing[0].brief));}
   else{
    assert.equal(await panel.locator('.tab-profile-side').count(),2);
    assert.match(text,/Ameaça principal.*Quando punir/s);assert.match(text,/Ponto forte.*Cuidado principal/s);
    assert.doesNotMatch(text,/Leitura por perfis dos campeões · sem estatísticas/);
    assert.match(await panel.locator('.tab-profile-pace').getAttribute('title'),/Leitura por perfis dos campeões · sem estatísticas/);
    assert.equal(await panel.getByRole('button',{name:'Abrir guias de matchups',exact:true}).count(),0,'redundant guide access removed');
    assert.equal(await panel.locator('details').count(),0,'no copied matchup details');
   }
   for(const n of await panel.locator('.tab-profile-columns,.tab-profile-side,.tab-profile-spikes').all())assert.equal(await n.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'profile layout '+width);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,'page width '+width);
  }
  assert.equal(await page.evaluate(()=>profileRequests.length),1,'all five lanes reuse catalog');
  assert.deepEqual(await page.evaluate(()=>[
   tabProfilePace({phase:'early'},{phase:'late'}),tabProfilePace({phase:'late'},{phase:'early'}),tabProfilePace({phase:'mid'},{phase:'mid'})
  ]),['Early vs Late · Pressione cedo','Late vs Early · Jogue seguro para escalar','Ritmo semelhante']);
  assert.deepEqual(await page.evaluate(()=>[
   tabChampionProfile({champion:'Bard'})?.name,tabChampionProfile({champion:"Kha’Zix"})?.name,tabChampionProfile({champion_id:999999,champion:'Ahri'})
  ]),['Bardo',"Kha'Zix",null]);
  await page.evaluate(()=>{d07SelectedRole='MID';tabChampionProfiles={revision:2,champions:{...tabChampionProfiles.champions}};delete tabChampionProfiles.champions[103];renderSmartTab()});
  assert.match(await page.locator('#tab-plan').innerText(),/Ficha indisponível.*Ahri/);assert.equal(await page.locator('#tab-plan .tab-profile-plan').count(),0,'no stale previous profile');
  await page.evaluate(()=>{tabChampionProfilesStatus='idle';loadTabChampionProfiles();d07TabKey='';renderSmartTab()});
  assert.equal(await page.evaluate(()=>profileRequests.length),2);await page.evaluate(async()=>{profileRequests[1].reject(Error('offline'));await loadTabChampionProfiles.pending});
  assert.match(await page.locator('#tab-plan').innerText(),/Não foi possível ler/);
  await page.evaluate(()=>{tick();tick()});assert.equal(await page.evaluate(()=>profileRequests.length),2,'failed load does not retry-loop');
  await page.locator('#tab-plan').getByRole('button',{name:'Tentar novamente',exact:true}).click();
  await page.evaluate(async()=>{profileRequests[2].resolve(profileFixture);await loadTabChampionProfiles.pending});assert.match(await page.locator('#tab-plan').innerText(),/Contra Zed/);
  const validation=await page.evaluate(()=>{
   const data=JSON.parse(JSON.stringify(profileFixture));data.champions[103].phase='unknown';data.champions[58].window='x'.repeat(181);
   const checked=validatedChampionProfiles(data);let rejected=false;try{validatedChampionProfiles({...data,schema:2})}catch{rejected=true}
   return {count:Object.keys(checked.champions).length,rejected};
  });assert.deepEqual(validation,{count:Object.keys(JSON.parse(fs.readFileSync('web/champion-profiles.json','utf8')).champions).length-2,rejected:true});
  await page.evaluate(()=>{const p=JSON.parse(JSON.stringify(profileFixture));p.champions[238].threat='<img src=x onerror=alert(1)>';tabChampionProfiles=validatedChampionProfiles({...p,revision:3});renderSmartTab()});
  assert.equal(await page.locator('#tab-plan .tab-profile-plan img').count(),2);assert.equal(await page.locator('#tab-plan img[src="x"]').count(),0);assert.match(await page.locator('#tab-plan').innerText(),/<img src=x/,'all editorial strings rendered as text');
  await page.evaluate(()=>{
   tabChampionProfiles=validatedChampionProfiles(profileFixture);state.app.mode='live';state.client_session.phase='InProgress';
   for(const side of ['ally','enemy']){const rows=d07ExampleRoster(side,state.draft_plan_catalog.plans[0]);players[side].splice(0,players[side].length,...rows.map(row=>({...row,observed_role:row.role})));}
   renderSmartTab();d07SelectedRole='MID';renderSmartTab();
  });assert.match(await page.locator('#tab-plan').innerText(),/Contra Zed/,'general profiles work in real mode, without demo-specific data');
  await page.evaluate(()=>{
   Object.assign(state.app,profileSaved.app);state.snapshot=profileSaved.snapshot;Object.assign(state.draft_plan_catalog.plans[0],profileSaved.plan);
   for(const side of ['ally','enemy'])players[side].splice(0,players[side].length,...profileSaved.players[side]);
   tabBuildPick=null;tabPreparationPick=null;d07SelectedRole='';d07TabKey='';d07TabPlanKey='';lastRealMatchReading=null;finalMatchVisible=false;tick();
  });
`;
if(!source.includes(marker))throw new Error('Browser insertion point missing');
source=source.replace(marker,checks+'\n'+marker).replace('PASS D08.5.95:','PASS D08.5.99: five Demo lanes, specific priority, profile rhythm/spikes, lazy deduplicated load, late response, errors/retry/missing/validation/text safety and real mode in 1440/800/480; D95 preserved:');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;test._compile(source,__filename);
