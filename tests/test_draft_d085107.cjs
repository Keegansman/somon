'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
let source=fs.readFileSync(path.join(__dirname,'test_draft_d085105.cjs'),'utf8');
const marker="  await page.locator('#draft-enemies .draft-pick').first().click();";
const checks=String.raw`
  const extra=JSON.parse(execFileSync('runtime/python.exe',['-c',"import json;from pathlib import Path;from build_packages import load_package;p=load_package(Path('offline-data/build-patches'),include_item_names=True);c=json.loads(Path('offline-data/build-patches/champion-cards-p15.json').read_text(encoding='utf-8'));print(json.dumps({'rows':[r for r in p['builds'] if (r['champion_id'],r['role']) in [(24,'TOP'),(103,'MID')]],'names':c['rune_names'],'cards':{str(i):dict(c['champions'][str(i)],id=i,patch=c['patch']) for i in [24,103,58]}}))"],{encoding:'utf8'}));
  await page.evaluate(extra=>{
   globalThis.d107Saved={state:structuredClone(state),catalog:quickBuildCatalog,profiles:riotAccounts};
   quickBuildCatalog={...quickBuildCatalog,rune_names:extra.names,byChampion:indexQuickBuilds([...fixture.rows,...extra.rows])};
   Object.assign(cards,extra.cards);renderDraft();
  },extra);
  const prep=page.locator('#draft-quick-build');
  async function checkRunes(expected){
   assert.equal(await prep.locator('.draft-prep-rune').count(),expected.length);
   assert.equal(await prep.locator('.is-keystone').count(),1);
   assert.deepEqual(await prep.locator('.draft-prep-rune img').evaluateAll(nodes=>nodes.map(n=>Number(n.getAttribute('src').match(/(\d+)[.]png$/)[1]))),expected);
   const titles=await prep.locator('.draft-prep-rune').evaluateAll(nodes=>nodes.map(n=>n.title));
   assert.deepEqual(titles,expected.map(id=>extra.names[id]));
   assert.equal(await prep.locator('.is-keystone').evaluate(n=>getComputedStyle(n).width),'32px');
  }
  await checkRunes(fixture.rows[0].runes);
  await prep.locator('[data-draft-variant]').nth(1).click();await checkRunes(fixture.rows[1].runes);
  assert.equal(await prep.getByRole('button',{name:'Enviar runas ao LoL',exact:true}).isDisabled(),true);
  await page.evaluate(()=>{
   state.app.mode='live';state.client_session.draft={allies:[{champion_id:58,role:'TOP',self:true},{champion_id:103,role:'MID'}],enemies:[{champion_id:24,role:'TOP'}]};
   draftDemoScene=null;draftProfilePick={side:'enemies',index:0,id:24};renderDraft();
   globalThis.personalSelection=JSON.stringify([...preparationBuildVariants]);
  });
  const jax=extra.rows.filter(row=>row.champion_id===24);
  assert.deepEqual(await prep.locator('[data-draft-variant]').allTextContents(),jax.map(row=>row.name));
  assert.equal(await prep.locator('.draft-prep-step').count(),6);await checkRunes(jax[0].runes);
  assert.equal(await prep.locator('.d085-loadout-actions').count(),0);
  await prep.locator('[data-draft-variant]').nth(1).click();await checkRunes(jax[1].runes);
  assert.equal(await page.evaluate(()=>JSON.stringify([...preparationBuildVariants])===personalSelection),true,'enemy consultation does not change the personal map');
  await page.locator('#draft-allies .draft-pick').nth(1).click();
  const ahri=extra.rows.filter(row=>row.champion_id===103);
  assert.deepEqual(await prep.locator('[data-draft-variant]').allTextContents(),ahri.map(row=>row.name));
  await checkRunes(ahri[0].runes);assert.equal(await prep.locator('.d085-loadout-actions').count(),0);
  await prep.locator('[data-draft-variant]').nth(1).focus();await page.keyboard.press('Enter');await checkRunes(ahri[1].runes);
  assert.equal(await page.evaluate(()=>JSON.stringify([...preparationBuildVariants])===personalSelection),true,'ally consultation also stays isolated');
  await page.locator('#draft-allies .draft-pick').first().click();
  assert.equal(await prep.locator('.d085-loadout-actions').count(),1);
  assert.equal(await prep.getByRole('button',{name:'Enviar runas ao LoL',exact:true}).isDisabled(),true,'existing unresolved permission/destination gate retained in real mode');
  assert.match(await prep.getByRole('button',{name:'Enviar runas ao LoL',exact:true}).getAttribute('title'),/Permissão.*página.*backup/);
  assert.equal(await page.evaluate(()=>calls.filter(x=>typeof x==='object').length),0,'no personal guide/rune submission while browsing');
  // Uniform grids with a long name, genuine proof-fixture percentages and absent/synthetic evidence.
  await page.evaluate(()=>{
   const list=[{champion_id:20,name:'Nunu e Willump',kind:'statistical',evidence:{rate:56,games:200,source:{authorized:true}}},
    {champion_id:86,name:'Garen',kind:'statistical',evidence:{rate:0,games:300,source:{authorized:true}}},
    {champion_id:54,name:'Malphite',kind:'statistical',evidence:{rate:100,games:400,source:{authorized:true}}},
    {champion_id:78,name:'Poppy',synthetic:true,rate:57}];
   globalThis.recommendationFixture=list;
   draftProfilePick={side:'enemies',index:0,id:24};renderDraftProfile(null,state.client_session.draft,false,new Map([[24,list]]));
  });
  const recs=page.locator('.draft-recommendation');assert.equal(await recs.count(),4);
  assert.deepEqual(await recs.locator('.draft-recommendation-rate').allTextContents(),['56%','0%','100%']);
  assert.match(await recs.first().getAttribute('title'),/Nunu e Willump.*200 partidas/);
  const widths=await recs.evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().width));assert.ok(Math.max(...widths)-Math.min(...widths)<1,'all recommendation widths equal '+width);
  assert.deepEqual(await recs.first().locator('.draft-recommendation-name').evaluate(n=>[getComputedStyle(n).whiteSpace,getComputedStyle(n).textOverflow,n.title]),['nowrap','ellipsis','Nunu e Willump']);
  // Rates based on cached pairs require the selected account, own champion, known teams/results and unique matches.
  const local=await page.evaluate(()=>{
   homeMatchData={profile_id:'account-a',matches:[{match_id:'x',result:'win'},{match_id:'x',result:'win'},{match_id:'y',result:'loss'},{match_id:'z',result:'win'}]};
   homeDetails={x:{scoreboard:{participants:[{selected:true,team:100,champion_id:20},{team:200,champion_id:24}]}},y:{scoreboard:{participants:[{selected:true,team:100,champion_id:20},{team:200,champion_id:24}]}},z:{scoreboard:{participants:[{selected:true,team:100,champion_id:58},{team:200,champion_id:24}]}}};
   return [draftRecommendationRate({champion_id:20},24,true,false,riotAccounts),draftRecommendationRate({champion_id:20},24,true,true,riotAccounts),draftRecommendationRate({champion_id:20},24,true,false,{id:'other'})];
  });
  assert.equal(local[0].rate,50);assert.match(local[0].note,/1V 1D.*2 placares/);assert.equal(local[1],null);assert.equal(local[2],null);
  await page.evaluate(()=>{renderDraftProfile(null,state.client_session.draft,false,new Map([[24,[{champion_id:20,name:'Nunu e Willump'}]]]));});
  assert.equal(await page.locator('.draft-recommendation-rate').innerText(),'50%');assert.match(await page.locator('.draft-recommendation').getAttribute('title'),/Seu histórico local/);
  // A target's own 41% is shown as its counter's 59%, never mislabelled as 41%.
  const counter=await page.evaluate(()=>draftCatalogPartners({id:24,patch:fixture.patch,stats_scope:'real',stats:{TOP:{mesma_rota:[{champion_id:24,opponentId:20,kind:'statistical',context:{role:'TOP',mode:'RIFT',patch:fixture.patch,team_relation:'opponent'},evidence:{rate:41,games:500,source:{authorized:true}}}]}}},'TOP',true,false));
  assert.equal(counter[0].rate,59);
  await page.evaluate(()=>{
   cards[58]={...cards[58],stats_scope:'real',stats:{TOP:{duplas_mesma_rota:recommendationFixture.map((r,i)=>({champion_id:58,opponentId:r.champion_id,kind:i===3?'statistical-local-generated':'statistical',context:{role:'TOP',mode:'RIFT',patch:fixture.patch,team_relation:'ally',comparison_type:'ally_role'},evidence:{rate:53+i,games:500,source:i===3?{synthetic:true,authorized:false}:{authorized:true}}}))}}};
   draftProfilePick={side:'allies',index:0,id:58};renderDraftProfile(null,state.client_session.draft,false,new Map());
  });
  assert.equal(await recs.count(),4);assert.equal(await recs.locator('.draft-recommendation-rate').count(),3);
  const synergyWidths=await recs.evaluateAll(nodes=>nodes.map(n=>n.getBoundingClientRect().width));assert.ok(Math.max(...synergyWidths)-Math.min(...synergyWidths)<1);
  assert.ok(await page.locator('#draft-profile').evaluate(n=>n.scrollWidth<=n.clientWidth+1),'uniform grids fit '+width);
  await page.evaluate(()=>{
   state=d107Saved.state;riotAccounts=d107Saved.profiles;quickBuildCatalog=d107Saved.catalog;
   for(const key of Object.keys(cards))delete cards[key];
   homeMatchData={profile_id:'account-a',matches:[]};homeDetails={};calls.length=0;pending.length=0;
   preparationBuildVariants.clear();quickBuildViews.delete($('draft-quick-build'));draftProfilePick=null;draftProfileKey='';draftDemoScene='matchup';renderDraft();
  });
`;
if(!source.includes(marker))throw new Error('D105 fixture insertion point missing');
source=source.replace(marker,checks+'\n'+marker).replace('PASS D08.5.105:','PASS D08.5.107: equal recommendation cards, honest catalog/local pair rates, variant runes with PT-BR titles, own/ally/enemy preparation, consultation isolation and existing permission gate in 1440/800/480; D105 preserved:');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;test._compile(source,__filename);
