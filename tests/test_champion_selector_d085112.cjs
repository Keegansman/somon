'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const src=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const roster=JSON.parse(fs.readFileSync('offline-data/'+fs.readFileSync('offline-data/current.txt','utf8').trim(),'utf8')).champions;
const fixture=JSON.parse(execFileSync('runtime/python.exe',['-c',"import json;from pathlib import Path;from build_packages import load_package;p=load_package(Path('offline-data/build-patches'));c=json.loads(Path('offline-data/build-patches/champion-cards-p15.json').read_text(encoding='utf-8'));print(json.dumps({'rows':[{'champion_id':r['champion_id'],'role':r['role'],'mode':r['mode']} for r in p['builds']],'version':c['asset_version']}))"],{encoding:'utf8'}));
const cut=(a,b)=>{const x=src.indexOf(a),y=src.indexOf(b,x);assert.ok(x>=0&&y>x,a);return src.slice(x,y)};
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>route.request().url()==='http://fixture.invalid/' ? route.fulfill({contentType:'text/html',body:html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,'')}) : route.abort());
 await page.goto('http://fixture.invalid/');await page.addStyleTag({content:css});
 await page.addScriptTag({content:`
  const $=id=>document.getElementById(id),setText=(id,t)=>{if($(id))$(id).textContent=t};
  ${cut('  function element(', '  function setText(')}
  ${cut('  function numeric(', '  function numberText(')}
  const numberText=x=>String(x),createdDate=x=>String(x);
  const roster=${JSON.stringify(roster)},fixture=${JSON.stringify(fixture)};
  let state={app:{mode:'live'},champion_icons:{version:fixture.version,champions:roster},champion_card_assets:{version:fixture.version}};
  let connected=true,stopped=false,currentView='builds',preparationApplying=false,preparationPlanning=false,preparationActiveMode='RIFT',preparationPreview=null,editorialView=false;
  let preparationCatalog=roster.slice().sort((a,b)=>a.name.localeCompare(b.name,'pt-BR')),preparationCatalogLoaded=true,preparationClient=null,preparationClientUpdatedAt=0;
  const preparationRoles=['TOP','JUNGLE','MID','ADC','SUPPORT'],d07TabRoles=preparationRoles;
  let preparationCache={state:'partial',ready_count:5,total:10,completed:5,pending:5,failed:0},preparationAutoAttempt='',tabPreparationContext=null;
  let matchupFavoriteIds=null;const matchupFavoritesKey='isolated-selector-favorites';
  let clientChecks=0,cacheRefreshes=0,detailRequests=[];
  const preparationBuildPreferences=new Map(),championCardRequests=new Map();
  ${cut('  function loadMatchupFavorites(', '  function saveMatchupFavorites(')}
  ${cut('  function championNameKey(', '  function championCatalogEntry(')}
  ${cut('  function preparationPortraitFrame(', '  function cardAssetPath(')}
  function loadPreparationPortrait(frame,id){if(frame.querySelector('img'))return;const img=element('img');img.alt='';img.src='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jxO8AAAAASUVORK5CYII=';frame.replaceChildren(img)}
  ${cut('  function indexQuickBuilds(', '  function quickDraftBuildMode(')}
  let quickBuildCatalog={byChampion:indexQuickBuilds(fixture.rows)},quickBuildRevision='test';const quickBuildChampions=roster;
  function clearMatchupStatistics(){}function refreshPreparationClient(){clientChecks++}
  ${cut('  const preparationGalleryTiles', '  function setPreparationMode(')}
  ${cut('  function preparationMode(value)', '  function preparationModeQuery(')}
  ${cut('  function renderPreparationCache(', '  function followPreparationSelection(')}
  function renderPreparationRoles(){}
  function renderPreparationQuickBuild(champion){const panel=$('preparation-quick-build');panel.hidden=!champion;panel.replaceChildren();if(champion){detailRequests.push(champion.id);panel.append(element('h2','',champion.name))}}
  function manualPreparationSelection(){renderPreparationMode()}
  ${cut('  $("preparation-champion-search").addEventListener', '  document.querySelectorAll("[data-preparation-mode]")')}
  $('preparation-follow-client').addEventListener('click',()=>setPreparationFollowing(!preparationFollowClient));
  $('preparation-cache-refresh').addEventListener('click',()=>cacheRefreshes++);
  $('preparation-fields').disabled=false;$('preparation-cache-refresh').disabled=false;
  document.querySelectorAll('.view').forEach(n=>n.hidden=n.id!=='view-builds');
  globalThis.originalFollow=$('preparation-follow-client');
  localStorage.setItem(matchupFavoritesKey,JSON.stringify([64,103]));renderPreparationMode();renderPreparationFollowing();renderPreparationCache();
 `});
 const view=page.locator('#view-builds'),grid=page.locator('#preparation-champion-options'),tiles=grid.locator('.preparation-champion-tile');
 assert.equal(await page.locator('#builds-title').innerText(),'Campeões');assert.equal(await page.locator('#preparation-catalog-count').innerText(),'173 disponíveis');
 assert.equal(await tiles.count(),173);assert.equal(await view.evaluate(n=>n.classList.contains('is-selecting')),true);
 assert.equal(await page.locator('.preparation-detail').isVisible(),false);
 const galleryBox=await page.locator('.preparation-gallery').boundingBox(),workspaceBox=await page.locator('.preparation-workspace').boundingBox();
 assert.ok(galleryBox.width>=workspaceBox.width*.98,'gallery fills entire workspace '+width);
 assert.equal(await grid.evaluate(n=>getComputedStyle(n).maxHeight),'none');
 const tile=tiles.first(),face=tile.locator('.champion-portrait');
 assert.deepEqual(await face.evaluate(n=>[getComputedStyle(n).width,getComputedStyle(n).height,getComputedStyle(n).borderRadius]),['68px','68px','8px']);
 assert.deepEqual(await tile.locator('.preparation-tile-name').evaluate(n=>[getComputedStyle(n).fontSize,getComputedStyle(n).fontWeight]),['11.5px','700']);
 assert.equal(await page.locator('#preparation-catalog-label').innerText(),'Catálogo local · '+fixture.version);
 assert.equal(await page.locator('#preparation-cache-panel').isVisible(),false,'no permanent cache banner');
 await page.locator('#preparation-catalog-label').click();assert.equal(await page.locator('#preparation-cache-refresh').isVisible(),true);
 assert.ok(await page.locator('#preparation-catalog-content').evaluate(n=>{const r=n.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth}),'catalog popover stays inside viewport '+width);
 await page.locator('#preparation-cache-refresh').click({timeout:3000});assert.equal(await page.evaluate(()=>cacheRefreshes),1);
 await page.locator('#preparation-catalog-label').click();
 assert.deepEqual(await page.locator('#preparation-selector-shortcuts .preparation-shortcut-name').allTextContents(),['Lee Sin','Ahri']);
 assert.equal(await page.locator('#preparation-selector-shortcuts .champion-portrait').first().evaluate(n=>getComputedStyle(n).width),'28px');
 for(const chip of await page.locator('#preparation-selector-shortcuts .preparation-shortcut').all())assert.ok(await chip.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'named shortcut fits '+width);
 assert.equal(await page.locator('#preparation-selector-actions #preparation-follow-client').evaluate(n=>n===originalFollow),true,'same following control, not a clone');
 assert.equal(await page.locator('#preparation-follow-client').evaluate(n=>getComputedStyle(n,'::before').backgroundColor),'rgb(83, 217, 172)');
 for(const role of ['TOP','JUNGLE','MID','ADC','SUPPORT']){
  await page.locator('[data-preparation-filter="'+role+'"]').click();
  const actual=await grid.locator('.preparation-champion-tile:visible').evaluateAll(nodes=>nodes.map(n=>Number(n.dataset.championId)).sort((a,b)=>a-b));
  const expected=[...new Set(fixture.rows.filter(r=>r.mode==='RIFT'&&r.role===role).map(r=>r.champion_id))].sort((a,b)=>a-b);
  assert.deepEqual(actual,expected,'role sourced only from local catalog '+role);
 }
 await page.locator('[data-preparation-filter="favorites"]').click();
 assert.deepEqual(await grid.locator('.preparation-champion-tile:visible .preparation-tile-name').allTextContents(),['Ahri','Lee Sin']);
 assert.equal(await grid.locator('.preparation-tile-favorite:visible').count(),2);
 await page.locator('#preparation-champion-search').fill('lee');assert.equal(await grid.locator('.preparation-champion-tile:visible').count(),1);
 await page.locator('#preparation-champion-search').fill('zzzzzz');assert.equal(await grid.locator('.preparation-champion-tile:visible').count(),0);assert.match(await page.locator('#preparation-gallery-status').innerText(),/Nenhum campeão/);
 await page.locator('#preparation-champion-search').fill('');await page.locator('[data-preparation-filter="all"]').click();
 await page.locator('#preparation-champion-search').fill('kha zix');assert.equal(await grid.locator('.preparation-champion-tile:visible').count(),1);
 await page.locator('#preparation-champion-search').press('Enter');
 const khazix=roster.find(r=>r.name==="Kha'Zix").id;
 assert.equal(await page.locator('#preparation-champion').inputValue(),String(khazix));assert.equal(await page.locator('#preparation-quick-build').isVisible(),true);
 assert.equal(await page.locator('.preparation-gallery').isVisible(),false);assert.equal(await page.locator('#preparation-follow-client').getAttribute('aria-pressed'),'false');
 assert.equal(await page.locator('#preparation-toolbar-fields #preparation-follow-client').count(),1);
 await page.locator('#preparation-gallery-toggle').click();assert.ok(await view.evaluate(n=>n.classList.contains('is-selecting')));
 assert.equal(await page.locator('#preparation-gallery-close').isVisible(),true);await page.locator('#preparation-gallery-close').click();
 assert.equal(await page.locator('#preparation-quick-build').isVisible(),true,'return preserves selected card');
 await page.locator('#preparation-gallery-toggle').click();await page.locator('#preparation-champion-search').fill('');
 await page.locator('#preparation-selector-shortcuts .preparation-shortcut').filter({hasText:'Lee Sin'}).click();assert.equal(await page.locator('#preparation-champion').inputValue(),'64');
 await page.locator('#preparation-gallery-toggle').click();
 await page.evaluate(()=>{togglePreparationFavorite(103);matchupFavoriteIds=null;renderPreparationGallery()});
 assert.deepEqual(await page.evaluate(()=>loadMatchupFavorites()),[64]);
 await page.locator('[data-preparation-filter="favorites"]').click();assert.deepEqual(await grid.locator('.preparation-champion-tile:visible .preparation-tile-name').allTextContents(),['Lee Sin']);
 const checksBefore=await page.evaluate(()=>clientChecks);await page.locator('#preparation-follow-client').click();assert.equal(await page.evaluate(()=>clientChecks),checksBefore+1,'moved control retains one query handler');
 await page.evaluate(()=>{preparationCache.state='offline';renderPreparationCache()});assert.match(await page.locator('#preparation-catalog-label').innerText(),/offline/);
 await page.locator('#preparation-catalog-label').click();assert.equal(await page.locator('#preparation-cache-panel').isVisible(),true);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'page overflow '+width);
 for(const n of await page.locator('.preparation-page-heading,.preparation-gallery-toolbar,.preparation-gallery,#preparation-catalog-content').all())if(await n.isVisible())assert.ok(await n.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'component overflow '+width);
 assert.deepEqual(errors,[]);await page.close();
}console.log('PASS D08.5.112: full-width 173-champion gallery, 68px faces, real role/favorite/search filters, named 28px shortcuts, shared follow control, discreet catalog/update details, selection/return and 1440/800/480 without overflow.');
}finally{await browser.close()}})().catch(error=>{console.error(error);process.exitCode=1});
