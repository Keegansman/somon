'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const src=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const profiles=JSON.parse(fs.readFileSync('web/champion-profiles.json','utf8'));
const fixture=JSON.parse(execFileSync('runtime/python.exe',['-c',`import json; from pathlib import Path; from build_packages import load_package; p=load_package(Path('offline-data/build-patches'),include_item_names=True); print(json.dumps({'patch':p['patch'],'rows':[r for r in p['builds'] if r['champion_id']==58 and r['role']=='TOP'],'names':p['item_names']}))`],{encoding:'utf8'}));
const plans=JSON.parse(fs.readFileSync('offline-data/draft-plans.json','utf8'));
function cut(a,b){const start=src.indexOf(a),end=src.indexOf(b,start);assert.ok(start>=0&&end>start,a);return src.slice(start,end);}
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>route.abort());
  await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));
  await page.addStyleTag({content:css});
  await page.addScriptTag({content:`
   const $=id=>document.getElementById(id);const setText=(id,text)=>$(id).textContent=text;
   ${cut('  const EDITORIAL_NAMES =', '  const EDITORIAL_ITEM_REASONS =')}
   ${cut('  function element(', '  function icon(')}
   ${cut('  function icon(', '  function setText(')}
   ${cut('  function numeric(', '  function createdDate(')}
   function championCatalogEntry(p){const id=Number(p.champion_id),r=profiles.champions[id];return r ? {id,name:r.name} : null}
   function championPortrait(p,cls=''){const n=element('span',cls),img=element('img');img.alt=p.champion || '';img.src='/assets/game/champion/'+p.champion_id+'.png';n.append(img);return n}
   function gameIcon(url,name,cls=''){const n=element('span',cls),img=element('img');img.src=url;img.alt=name;n.title=name;n.append(img);return n}
   const profiles=${JSON.stringify(profiles)},fixture=${JSON.stringify(fixture)};
   let state={app:{mode:'demo',paused:false},client_session:{available:true,fresh:true,phase:'ChampSelect',queue_id:420},champion_icons:{champions:[]},draft_plan_catalog:${JSON.stringify(plans)}};
   let connected=true,stopped=false,currentView='dashboard',preparationClient=null,preparationClientUpdatedAt=0,riotAccountsMutation=false;
   let riotAccounts={id:'account-a',riot_id:'Conta A#BR',has_puuid:true},homeMatchProfile='account-a',homeMatchData={profile_id:'account-a',matches:[]},homeDetails={};
   let preparationPlanning=false,preparationApplying=false,preparationCatalog=null,preparationAutoAttempt='',tabPreparationContext=null;
   let tabChampionProfiles,tabChampionProfilesStatus='ready';
   const calls=[],pending=[],navigation=[];const selectedRiotProfile=x=>x;
   function api(url,options){calls.push(url);return new Promise(resolve=>pending.push({url,options,resolve}))}
   const homeMatchDate=x=>x || '',homeMatchQueue=row=>row.queue_id===420 ? 'Solo/Duo' : 'ARAM';
   function loadTabChampionProfiles(){} function renderSmartTab(){} function currentMatchPanel(){return null} function playersCurrent(){return false}
   function clientSessionView(){return {heading:'',elapsed:''}}
   function preparationChampionCard({id}){return cards[id] || null} const cards={};
   function showView(view){navigation.push(view)} function renderMatchStage(){return 'selection'}
   function setPreparationFollowing(){}function setPreparationMode(mode){navigation.push(mode)}function fillPreparationChampions(){const option=element('option');option.value=String(draftPreparationSubject()?.id);$('preparation-champion').replaceChildren(option)}
   function invalidatePreparationPreview(){}function renderPreparationMode(){}function loadPreparationRoles(){}function setPreparationGalleryOpen(){}
   function selectEditorialPurchasePlan(row,button,selection){calls.push({build:row.id,selection})}
   function playerChampion(p){return p.champion || p.name || ''}function championNameKey(n){return String(n).toLowerCase()}
   ${cut('  const lastDraftRender =', '  function renderClientSession()')}
   ${cut('  let quickBuildCatalog,', '  const d07ExampleItems')}
   ${cut('  function finalBuildEntries(', '  function editorialItemName(')}
   ${cut('  function tabVariantFinalSlots(', '  function d07TabBuildData(')}
   ${cut('  function openTabPreparation(', '  function selectTabBuild(')}
   ${cut('  function validatedChampionProfiles(', '  function loadTabChampionProfiles(')}
   ${cut('  function tabChampionProfile(', '  function tabProfilePace(')}
   ${cut('  function tabRoleIcon(', '  function tabGroupMember(')}
   ${cut('  function tabGroupMember(', '  function d07TabTeam(')}
   ${cut('  function confirmedFriend(', '  function friendKey(')}
   tabChampionProfiles=validatedChampionProfiles(profiles);
   quickBuildCatalog={patch:fixture.patch,item_names:fixture.names,rune_names:{},byChampion:indexQuickBuilds(fixture.rows)};
   document.querySelectorAll('.view').forEach(n=>n.hidden=n.id!=='view-dashboard');
   syncDraftPlanCatalog(state.draft_plan_catalog);draftDemoScene='matchup';renderDraft();
  `});
  assert.equal(await page.locator('#draft-allies .draft-pick').count(),5);
  assert.equal(await page.locator('#draft-enemies .draft-pick').count(),5);
  assert.equal(await page.locator('.draft-slot-art,.d07-profile-cards').count(),0);
  assert.equal(await page.locator('.draft-xray').count(),2);
  assert.match(await page.locator('#draft-profile h3').innerText(),/Seu pick · Renekton/);
  assert.equal(await page.locator('.draft-prep-items>span').count(),6);
  assert.equal(await page.getByRole('button',{name:'Enviar runas ao LoL',exact:true}).isDisabled(),true);
  assert.equal(await page.getByRole('button',{name:'Usar em Durante a partida',exact:true}).isDisabled(),true,'Demo preserves existing purchase integration guard');
  await page.locator('#draft-enemies .draft-pick').first().click();
  assert.match(await page.locator('#draft-profile h3').innerText(),/Contra Jax/);
  assert.equal(await page.locator('.draft-recommendation').count(),3);
  assert.equal(await page.locator('.draft-kit-tips section').count(),2);
  assert.equal(await page.locator('#draft-quick-build').isVisible(),true);
  assert.equal(await page.locator('#draft-quick-build .d085-loadout-actions').count(),0);
  assert.equal(await page.locator('.draft-personal-sample').innerText(),'');
  assert.doesNotMatch(await page.locator('#draft-profile').innerText(),/Taxa —|Amostra —|Dados gerais indisponíveis/);
  assert.equal(await page.locator('.draft-context-portrait').evaluate(n=>getComputedStyle(n).width),'46px');
  assert.equal(await page.locator('.draft-portrait').first().evaluate(n=>getComputedStyle(n).width),'40px');
  // Existing catalog rows: correct direction, relation, role and scope; no fabricated partner.
  await page.evaluate(()=>{
   const source={synthetic:true,authorized:false,catalog:'bundled-generated'};
   const synergy={champion_id:103,opponentId:64,kind:'statistical-local-generated',context:{role:'MID',mode:'RIFT',patch:fixture.patch,team_relation:'ally',comparison_type:'ally_role'},evidence:{rate:53,games:120,source}};
   cards[103]={id:103,patch:fixture.patch,stats_scope:'real',stats:{MID:{duplas_mesma_rota:[synergy,{...synergy,opponentId:999,context:{...synergy.context,team_relation:'enemy'}}]}}};
  });
  assert.deepEqual(await page.evaluate(()=>draftCatalogPartners(cards[103],'MID',false,false).map(r=>r.champion_id)),[64]);
  assert.deepEqual(await page.evaluate(()=>draftCatalogPartners(cards[103],'MID',false,true)),[],'real catalog statistics do not leak into Demo');
  // Real account A: one own win vs Jax, one loss vs an ally Jax (not counted), duplicate and unknown result skipped.
  await page.evaluate(()=>{
   state.app.mode='live';state.client_session.draft={allies:[{champion_id:58,role:'TOP',self:true},{champion_id:103,role:'MID'}],enemies:[{champion_id:24,role:'TOP'}]};
   const participants=[{selected:true,team:100,champion_id:58},{team:200,champion_id:24}];
   homeMatchData.matches=[{match_id:'1',result:'win'},{match_id:'1',result:'win'},{match_id:'2',result:'loss'},{match_id:'3',result:'unknown'}];
   homeDetails={'1':{scoreboard:{participants}},'2':{scoreboard:{participants:[{selected:true,team:100},{team:100,champion_id:24}]}},'3':{scoreboard:{participants}}};
   draftDemoScene=null;draftProfilePick={side:'enemies',index:0,id:24};renderDraft();
  });
  assert.equal(await page.locator('.draft-personal-sample strong').innerText(),'100% V');
  assert.match(await page.locator('.draft-personal-sample').getAttribute('title'),/1 placares locais.*Não é estatística isolada/);
  assert.equal(await page.evaluate(()=>calls.filter(x=>typeof x==='string'&&x.includes('mastery-history')).length),0,'enemy history never substituted with playing-as history');
  await page.getByRole('button',{name:'Abrir Jax em Campeões →',exact:true}).click();
  assert.equal(await page.locator('#preparation-champion').inputValue(),'24');
  assert.deepEqual(await page.evaluate(()=>navigation.slice(-2)),['RIFT','builds']);
  await page.locator('#draft-allies .draft-pick').first().click();
  assert.equal(await page.getByRole('button',{name:'Usar em Durante a partida',exact:true}).isDisabled(),false);
  await page.getByRole('button',{name:'Usar em Durante a partida',exact:true}).click();
  assert.equal(await page.evaluate(()=>calls.find(x=>typeof x==='object').build),fixture.rows[0].id);
  await page.evaluate(()=>openTabPreparation(new Event('click')));
  assert.equal(await page.locator('#preparation-champion').inputValue(),'58','existing direct event listener still opens the observed subject');
  await page.evaluate(()=>{pending.shift().resolve({available:true,profile_id:'account-a',champion_id:58,history:{count:10,wins:6,losses:4,win_rate:60,stored_count:0}})});
  await page.waitForTimeout(10);
  assert.equal(await page.locator('.draft-personal-sample strong').innerText(),'60% V');
  await page.locator('#draft-allies .draft-pick').nth(1).click();
  assert.match(await page.locator('#draft-profile h3').innerText(),/Aliado · Ahri/);
  assert.match(await page.locator('.draft-recommendation').innerText(),/Lee Sin/);
  assert.match(await page.locator('.draft-recommendations').innerText(),/Referências ilustrativas/);
  assert.equal(await page.locator('#draft-quick-build').isVisible(),true);
  assert.equal(await page.locator('#draft-quick-build .d085-loadout-actions').count(),0);
  // A stale own-champion response cannot repaint an enemy or a different account.
  await page.locator('#draft-enemies .draft-pick').first().click();
  await page.evaluate(()=>{riotAccounts={id:'account-b',has_puuid:true};renderDraft();pending.shift().resolve({available:true,profile_id:'account-a',champion_id:103,history:{count:1,win_rate:999,stored_count:0}})});
  await page.waitForTimeout(10);assert.equal(await page.locator('.draft-personal-sample').innerText(),'');
  // No provisional identities contribute to recommendations, preparation or composition.
  await page.evaluate(()=>{state.client_session.draft.enemies[0].provisional=true;renderDraft()});
  assert.match(await page.locator('#draft-profile').innerText(),/Pick provisório/);
  assert.equal(await page.locator('.draft-recommendation').count(),0);
  assert.match(await page.locator('.draft-xray').last().innerText(),/0\/5 revelados/);
  // Deterministic composition; mixed damage splits equally, thresholds require 3 known picks.
  const composition=await page.evaluate(()=>{
   const ids=values=>values.map(champion_id=>({champion_id}));
   return [draftComposition(ids([202,51])),draftComposition(ids([202,51,22])),draftComposition(ids([103,1,61])),draftComposition(ids([24]))];
  });
  assert.equal(composition[0].count,2);assert.equal(composition[1].ad,100);assert.equal(composition[1].aa,3);assert.equal(composition[2].ad,0);assert.equal(composition[3].ad,50);
  await page.evaluate(()=>{state.client_session.draft={allies:[202,51,22].map(champion_id=>({champion_id})),enemies:[103,1,61].map(champion_id=>({champion_id}))};draftProfilePick=null;renderDraft()});
  assert.match(await page.locator('.draft-xray').first().innerText(),/Full AD.*Melee.*Ranged.*Sem Tanque.*CC:.*AA: Alto \(2\+\)/s);
  assert.match(await page.locator('.draft-xray').last().innerText(),/Full AP/);
  // Every demo scenario still renders five slots per side; exiting selection hides Draft.
  for(const scene of ['empty','provisional','revealed','statistics','unavailable','swapped','removed','matchup']){
   await page.evaluate(scene=>{state.app.mode='demo';draftDemoScene=scene;draftProfilePick=null;renderDraft()},scene);
   assert.equal(await page.locator('#draft-allies .draft-slot').count(),5);assert.equal(await page.locator('#draft-enemies .draft-slot').count(),5);
  }
  await page.locator('#draft-enemies .draft-pick').first().focus();await page.keyboard.press('Enter');
  assert.match(await page.locator('#draft-profile h3').innerText(),/Contra Jax/);
  assert.deepEqual(await page.evaluate(()=>{const invalid=structuredClone(profiles);invalid.champions[24].comp.tank='yes';return [validatedChampionProfiles(invalid).champions[24].comp,Object.keys(validatedChampionProfiles(profiles).champions).length]}),[null,173]);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'page overflow '+width);
  for(const node of await page.locator('#draft-panel .draft-slot,#draft-profile,.draft-xray,#draft-quick-build').all())if(await node.isVisible())assert.ok(await node.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'component overflow '+width);
  await page.evaluate(()=>{state.app.mode='live';draftDemoScene=null;state.client_session.phase='InProgress';renderDraft()});
  assert.equal(await page.locator('#draft-panel').isVisible(),false);
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.105: compact revealed picks, both composition estimates, contextual counters/synergies, isolated real history, existing guarded preparation actions, demo scenarios, keyboard and 1440/800/480 without horizontal overflow.');
 }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
