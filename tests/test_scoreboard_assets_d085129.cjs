'use strict';
// Isolated DOM, intercepted fixtures and no application/user storage.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>route.abort());
  await page.setContent('<div id="official-history-list"><div id="history"></div></div><dialog id="home-match-modal"><div id="modal"></div></dialog>');
  await page.addStyleTag({content:css+' #history,#modal{min-height:120px}'});
  await page.addScriptTag({content:`
   function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
   ${cut('  function scoreboardHighlights(', '  function homeMatchTeams(')}
   ${cut('  function groupScoreboardAssets(', '  function renderHomeScoreboardKills(')}
   document.querySelector('dialog').showModal();
   window.begin=(id)=>{const box=document.getElementById(id);box._scoreboardAssetsCancel?.();box.replaceChildren();
    for(let i=0;i<2;i++){const image=document.createElement('img');image.dataset.scoreboardImageState='loading';box.append(image)}
    const tags=scoreboardHighlights({participants:Array.from({length:10},()=>({damage:10,cs:20,gold:30,vision:40,first_blood:true,multi_kill:5}))});box.append(scoreboardHighlightBadges(tags[0]));groupScoreboardAssets(box,()=>window.valid!==false)};
   window.settle=(id,index,error=false)=>{const image=document.getElementById(id).querySelectorAll('img')[index];image.dataset.scoreboardImageState=error?'failed':'ready';image.dispatchEvent(new Event(error?'error':'load'))};
  `});
  for(const id of ['history','modal']){
   await page.evaluate(id=>begin(id),id);
   assert.equal(await page.locator('#'+id).getAttribute('aria-busy'),'true');
   assert.equal(await page.locator('#'+id+' .scoreboard-assets-content').evaluate(n=>getComputedStyle(n).opacity),'0');
   assert.equal(await page.locator('#'+id+' .scoreboard-highlight').count(),3);
   assert.match(await page.locator('#'+id+' .scoreboard-highlights').getAttribute('title'),/First Blood.*Penta Kill.*Maior Dano.*Melhor Farm.*Mais Ouro.*Mais Visão/s);
   await page.evaluate(id=>settle(id,0),id);await page.waitForTimeout(50);
   assert.equal(await page.locator('#'+id).getAttribute('data-assets-state'),'loading','first icon cannot reveal block');
   await page.evaluate(id=>settle(id,1,true),id);await page.waitForFunction(id=>document.getElementById(id).dataset.assetsState==='ready',id);
   await page.waitForFunction(id=>getComputedStyle(document.querySelector('#'+id+' .scoreboard-assets-content')).opacity==='1',id);
   assert.equal(await page.locator('#'+id).getAttribute('aria-busy'),null);
  }
  await page.evaluate(()=>{begin('modal');begin('history')});
  await page.waitForFunction(()=>['modal','history'].every(id=>document.getElementById(id).dataset.assetsState==='timeout'),null,{timeout:2600});
  await page.waitForTimeout(210);assert.equal(await page.locator('#modal .scoreboard-assets-loader').isVisible(),false);
  await page.emulateMedia({reducedMotion:'reduce'});await page.evaluate(()=>begin('modal'));
  assert.equal(await page.locator('#modal .scoreboard-assets-spinner').evaluate(n=>getComputedStyle(n).animationName),'none');
  assert.ok(await page.locator('#modal .scoreboard-assets-content').evaluate(n=>parseFloat(getComputedStyle(n).transitionDuration)<=0.001));
  await page.evaluate(()=>document.getElementById('modal')._scoreboardAssetsCancel());
  assert.equal(await page.locator('#modal').getAttribute('aria-busy'),null);
  await page.evaluate(()=>{begin('history');window.valid=false;settle('history',0)});await page.waitForTimeout(30);
  assert.equal(await page.locator('#history').getAttribute('aria-busy'),null,'invalid profile/view cancels reveal listener');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+width);assert.deepEqual(errors,[]);await page.close();
 }}finally{await browser.close()}
 console.log('PASS D08.5.129: agrupamento dos dois contextos, último load/error, timeout 1800ms, cancelamento, limite de badges, redução de movimento e 1440/800/480.');
})().catch(error=>{console.error(error);process.exitCode=1});
