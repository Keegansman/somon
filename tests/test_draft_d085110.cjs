'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
let source=fs.readFileSync(path.join(__dirname,'test_draft_d085105.cjs'),'utf8');
const marker="  await page.locator('#draft-enemies .draft-pick').first().click();";
const checks=String.raw`
  await page.emulateMedia({reducedMotion:'no-preference'});
  const teamRows=page.locator('#draft-teams .draft-slot');
  for(const row of await teamRows.all()){
   const id=await row.getAttribute('data-champion-id'),kit=profiles.champions[id];
   if(!kit)continue;
   const tags=await row.locator('.draft-mini-tag').allTextContents();
   assert.ok(tags.includes(({ad:'AD',ap:'AP',mixed:'Misto'})[kit.comp.damage]));
   assert.ok(tags.includes(({early:'Early',mid:'Mid',late:'Late'})[kit.phase]));
   assert.equal(tags.includes('Tanque'),kit.comp.tank);
   assert.equal(await row.locator('.is-win,.is-loss').count(),0,'no synthetic personal rate in Demo');
   const role=row.locator('.draft-role-icon');assert.equal(await role.count(),1);
   assert.equal(await role.evaluate(n=>n.namespaceURI),'http://www.w3.org/2000/svg');assert.ok(await role.locator('path').count()>0);
   assert.equal(await role.evaluate(n=>getComputedStyle(n).width),'16px');
   assert.ok(await row.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'row fits '+width);
  }
  assert.equal(await page.locator('#draft-allies .draft-self').count(),1);assert.equal(await page.locator('#draft-enemies .draft-self').count(),0);
  assert.deepEqual(await page.locator('.draft-self').evaluate(n=>{const s=getComputedStyle(n);return [s.backgroundColor,s.borderColor,s.color,s.fontWeight,s.fontSize]}),['rgba(41, 211, 255, 0.14)','rgb(41, 211, 255)','rgb(124, 235, 255)','800','10px']);
  const own=page.locator('#draft-allies .draft-slot').first(),enemy=page.locator('#draft-enemies .draft-slot').first();
  assert.equal(await enemy.getAttribute('data-confirmed'),'true');assert.equal(await own.getAttribute('data-confirmed'),'false','own champion alone is not proof of a lock');
  await own.hover();assert.equal(await own.evaluate(n=>getComputedStyle(n,'::after').animationName),'draft-pick-orbit');
  await page.locator('#draft-title').hover();
  await page.evaluate(()=>{
   globalThis.d110Saved={state:structuredClone(state),account:riotAccounts};
   state.app.mode='live';draftDemoScene=null;draftProfilePick=null;
   state.client_session={available:true,fresh:true,phase:'ChampSelect',queue_id:420,draft:{allies:[{champion_id:58,role:'TOP',self:true,provisional:true}],enemies:[{champion_id:24,role:'TOP',provisional:true}]}};renderDraft();
  });
  assert.equal(await enemy.getAttribute('data-confirmed'),'false');assert.match(await enemy.getAttribute('class'),/is-picking/);
  assert.equal(await enemy.locator('.draft-row-tags').count(),0,'provisional picks do not disclose confirmed kit/history tags');
  assert.equal(await enemy.evaluate(n=>getComputedStyle(n,'::after').animationName),'draft-pick-orbit');
  assert.equal(await enemy.evaluate(n=>getComputedStyle(n,'::after').pointerEvents),'none');
  assert.equal(await page.locator('#draft-enemies .draft-slot').nth(1).evaluate(n=>n.classList.contains('is-picking')),false,'no invented active turn');
  await page.evaluate(()=>{state.client_session.draft.enemies[0].provisional=false;Object.assign(state.client_session.draft.allies[0],{provisional:false,confirmed:true});renderDraft()});
  assert.equal(await enemy.getAttribute('data-confirmed'),'true');assert.match(await enemy.getAttribute('class'),/is-locking/);
  assert.deepEqual(await enemy.evaluate(n=>[getComputedStyle(n).animationName,getComputedStyle(n).animationDuration]),['draft-lock-flash','0.7s']);
  assert.match(await own.getAttribute('class'),/is-locking/,'explicit own lock can be animated');
  await page.waitForTimeout(850);assert.doesNotMatch(await enemy.getAttribute('class'),/is-locking/);
  await page.evaluate(()=>{globalThis.confirmedRow=$('draft-enemies').children[0];renderDraft()});
  assert.equal(await enemy.evaluate(n=>n===confirmedRow),true,'unchanged polling reuses confirmed row');
  // Real cached data: own/ally means user's history playing that champion, enemy means opposing team.
  await page.evaluate(()=>{
   const make=(match_id,result,champion_id,extra={})=>({match_id,result,champion_id,profile_id:'account-a',completed:true,...extra});
   homeMatchData={profile_id:'account-a',matches:[make('w1','win',58),make('w2','win',58),make('l1','loss',58),make('w1','win',58),make('a1','win',103),make('foreign','win',58,{profile_id:'other'}),make('pending','loss',58,{completed:false}),make('unknown','unknown',58)]};
   const board=id=>({scoreboard:{participants:[{selected:true,team:100,champion_id:58},{team:200,champion_id:id}]}});
   homeDetails={w1:board(24),l1:board(24),w2:board(86),foreign:board(24)};
   state.client_session.draft.allies.push({champion_id:103,role:'MID'});renderDraft();
  });
  assert.equal(await own.locator('.is-win').innerText(),'67%');assert.match(await own.locator('.is-win').getAttribute('title'),/Seu histórico com Renekton.*2V 1D.*3 partidas/);
  assert.equal(await enemy.locator('.is-win').innerText(),'50%');assert.match(await enemy.locator('.is-win').getAttribute('title'),/Seu histórico contra Jax.*1V 1D.*2 partidas/);
  assert.equal(await page.locator('#draft-allies .draft-slot').nth(1).locator('.is-win').innerText(),'100%');
  assert.doesNotMatch(await own.getAttribute('class'),/is-locking/);assert.doesNotMatch(await enemy.getAttribute('class'),/is-locking/,'history changes never replay confirmation');
  await page.evaluate(()=>{riotAccounts={id:'other',has_puuid:true};renderDraft()});
  assert.equal(await page.locator('#draft-teams .is-win,#draft-teams .is-loss').count(),0,'account switch clears old personal rates');
  await page.evaluate(()=>{
   globalThis.jaxProfile=tabChampionProfiles.champions[24];delete tabChampionProfiles.champions[24];renderDraft();
  });
  assert.equal(await enemy.locator('.draft-row-tags').count(),0,'missing profile is not replaced with guessed metadata');
  await page.evaluate(()=>{tabChampionProfiles.champions[24]=jaxProfile;renderDraft()});
  assert.ok(await enemy.locator('.draft-mini-tag').count()>=2,'late profile arrival updates cached row');
  assert.doesNotMatch(await enemy.getAttribute('class'),/is-locking/);
  await page.emulateMedia({reducedMotion:'reduce'});
  await page.evaluate(()=>{state.client_session.draft.enemies[0].provisional=true;renderDraft()});
  assert.equal(await enemy.evaluate(n=>getComputedStyle(n,'::after').animationName),'none');
  await page.evaluate(()=>{state.client_session.draft.enemies[0].provisional=false;renderDraft()});
  assert.equal(await enemy.evaluate(n=>getComputedStyle(n).animationName),'none');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'page fits enriched rows '+width);
  for(const row of await teamRows.all())if(await row.isVisible())assert.ok(await row.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'enriched row overflow '+width);
  await page.evaluate(()=>{
   state=d110Saved.state;riotAccounts=d110Saved.account;homeMatchData={profile_id:'account-a',matches:[]};homeDetails={};
   calls.length=0;pending.length=0;draftProfileKey='';draftProfilePick=null;draftDemoScene='matchup';renderDraft();
  });
  await page.emulateMedia({reducedMotion:'no-preference'});
`;
if(!source.includes(marker))throw new Error('D105 fixture insertion point missing');
source=source.replace(marker,checks+'\n'+marker).replace('PASS D08.5.105:','PASS D08.5.110: actual TAB role SVGs, kit/phase/tank tags, isolated real personal history, high-contrast You badge, concentric choice border, one-shot 700ms confirmed transitions, reduced motion and 1440/800/480 without overflow; D105 preserved:');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;test._compile(source,__filename);
