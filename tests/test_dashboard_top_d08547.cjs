'use strict';
// Isolated real DOM fixture; no app/server and no external network or personal data.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const markup=html.slice(html.indexOf('<div id="home-real"'),html.indexOf('<div id="home-preview"'));
const helpers=source.slice(source.indexOf('  function renderHomeProfileArtwork('),source.indexOf('  function clearHomeMatches('));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  for(const width of [1440,800,480]) {
   const page=await browser.newPage({viewport:{width,height:1000}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',r=>r.request().url().endsWith('/assets/game/rank-emblem/SILVER.png')?r.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+afoUAAAAASUVORK5CYII=','base64')}):r.abort());
   await page.setContent('<base href="http://fixture.local/"><main class="home-view" style="padding:12px;width:100%;box-sizing:border-box">'+markup+'</main>');
   await page.addStyleTag({content:css});
   await page.addScriptTag({content:`
    const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
    function element(tag,cls="",text=""){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
    const championCatalogEntry=({champion})=>({Ahri:{id:103},Jhin:{id:202}}[champion]||null);
    const homeMatchDate=date=>date.slice(0,10);
    let homeRankProfile='fixture',homeRankData=null,homeRankLoading=false;
    ${helpers}
    const rank=(entries,state='ready',error=null)=>({state,has_cache:true,entries,error,updated_at:'2026-11-19T12:00:00Z'});
    const silver={tier:'SILVER',division:'I',lp:90},gold={tier:'GOLD',division:'IV',lp:22};
    let oldLoad,oldError,firstImage;
   `});
   assert.equal(await page.locator('.home-stat-card.dv-stat').count(),4);
   await page.evaluate(()=>{$('home-profile-level').hidden=false;$('home-profile-level').textContent='958'});
   assert.equal(await page.locator('#home-profile-favorite').count(),0);
   assert.equal(await page.locator('#home-profile-card').evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(3, 24, 39)');
   assert.equal(await page.locator('#home-profile-level').innerText(),'958');
   await page.evaluate(()=>{homeRankData=rank({RANKED_SOLO_5x5:silver,RANKED_FLEX_SR:gold});renderHomeProfileRank({id:'fixture'})});
   assert.equal(await page.locator('#home-profile-rank-label').innerText(),'Prata I · 90 PDL');
   assert.match(await page.locator('#home-profile-rank').getAttribute('title'),/Solo\/Duo/);
   assert.match(await page.locator('#home-profile-rank-image').getAttribute('src'),/rank-emblem\/SILVER\.png/);
   await page.waitForFunction(()=>!document.getElementById('home-profile-rank-image').hidden);
   assert.equal(await page.locator('#home-profile-rank-fallback').evaluate(n=>n.hidden),true);
   assert.equal(await page.locator('#home-profile-rank-fallback').evaluate(n=>getComputedStyle(n).display),'none');
   assert.equal(await page.locator('#home-profile-rank-image').isVisible(),true);
   await page.evaluate(()=>{renderHomeProfileRank({id:'fixture'});oldLoad=$('home-profile-rank-image').onload});
   assert.equal(await page.locator('#home-profile-rank-fallback').isVisible(),false);

   await page.evaluate(()=>$('home-profile-rank-image').onerror());
   assert.equal(await page.locator('#home-profile-rank-fallback').isVisible(),true);
   await page.evaluate(()=>{homeRankData=rank({RANKED_FLEX_SR:gold},'cached','offline');renderHomeProfileRank({id:'fixture'})});
   assert.equal(await page.locator('#home-profile-rank-label').innerText(),'Ouro IV · 22 PDL');
   assert.match(await page.locator('#home-profile-rank').getAttribute('title'),/Flex.*cache/);
   await page.waitForFunction(()=>document.getElementById('home-profile-rank-image').hidden && !document.getElementById('home-profile-rank-fallback').hasAttribute('hidden'));
   assert.equal(await page.locator('#home-profile-rank-fallback').isVisible(),true);
   await page.evaluate(()=>oldLoad());
   assert.equal(await page.locator('#home-profile-rank-image').isVisible(),false);

   await page.evaluate(()=>renderHomeProfileRank({id:'other'}));
   assert.equal(await page.locator('#home-profile-rank-label').innerText(),'Elo indisponível');
   assert.equal(await page.locator('#home-profile-rank-image').getAttribute('src'),null);
   await page.evaluate(()=>{homeRankData=rank({});renderHomeProfileRank({id:'fixture'})});
   assert.equal(await page.locator('#home-profile-rank-label').innerText(),'Não ranqueado');
   await page.evaluate(()=>{homeRankData={state:'error',has_cache:false,error:'offline'};renderHomeProfileRank({id:'fixture'})});
   assert.equal(await page.locator('#home-profile-rank-label').innerText(),'Elo indisponível');
   await page.evaluate(()=>{homeRankData=rank({RANKED_SOLO_5x5:silver});renderHomeProfileRank({id:'fixture'});$('home-profile-name').textContent='Nome de perfil longo para leitura';$('home-profile-tag').textContent='#TAG'});
   const badge=await page.locator('#home-profile-rank').boundingBox(),card=await page.locator('#home-profile-card').boundingBox();
   assert(badge.x>=card.x&&badge.x+badge.width<=card.x+card.width+.5);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   const stat=page.locator('.dv-stat').first();
   assert.match(await stat.evaluate(n=>getComputedStyle(n).backgroundImage),/linear-gradient/);
   assert.equal(await stat.evaluate(n=>getComputedStyle(n).borderRadius),'10px');
   await stat.hover();await page.waitForTimeout(250);
   assert.equal(await stat.evaluate(n=>getComputedStyle(n).borderTopColor),'rgb(31, 91, 130)');
   await page.locator('#home-win-ring').evaluate(n=>n.classList.remove('dv-ring-empty'));
   assert.match(await page.locator('#home-win-ring').evaluate(n=>getComputedStyle(n).filter),/drop-shadow/);
   await page.emulateMedia({reducedMotion:'reduce'});
   assert(await stat.evaluate(n=>parseFloat(getComputedStyle(n).transitionDuration)<=.00001));
   await page.evaluate(()=>{renderHomeProfileRank(null);renderHomeProfileArtwork(null,null)});
   assert.equal(await page.locator('#home-profile-rank').isVisible(),false);
   assert.equal(await page.locator('#home-profile-favorite').count(),0);
   assert.equal(await page.locator('#home-profile-level').innerText(),'958');

   assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.47/D08.5.48: sem Mais jogado, brasão carregado/fallback estritamente oculto/falha/repetição, fundo sólido e nível 958 preservado, Solo/Flex/ausente/cache/conta diferente, KPIs/hover/anel, movimento reduzido e 1440/800/480px.');
 } finally {await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
