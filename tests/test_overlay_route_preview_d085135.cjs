'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',route=>route.abort());
 await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));await page.addStyleTag({content:css});
 await page.addScriptTag({content:`
 const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
 let overlayLayoutDraft=null,overlayCustomDraft=null,overlayLayoutMode='RIFT',overlayPresetSelection={RIFT:'custom',ARAM:'custom'},overlayDisplayAreas=null,overlayDisplayAreasRequested=false;
 ${cut('  const defaultOverlayLayouts =', '  function syncSettings(')}
 ${cut('  function selectSettingsTab(', '  async function loadMatchupCatalog(')}
 for(const view of document.querySelectorAll('.view'))view.hidden=view.id!=='view-settings';$('settings-fields').disabled=false;
 overlayLayoutDraft=copyOverlayLayouts(defaultOverlayLayouts);selectSettingsTab('overlay');
 `});
 for(const scope of ['#purchase-overlay-preview','[data-layout-component=purchase]']){
  const panel=page.locator(scope);assert.equal(await panel.locator('.overlay-sample-item').count(),3);
  assert.equal(await panel.locator('.overlay-sample-gold').textContent(),'1.250 ouro');
  for(const [state,color,progress] of [['ready','rgb(83, 217, 172)',1],['saving','rgb(245, 179, 1)',1250/3000],['blocked','rgb(168, 177, 189)',1250/3200]]){
   const row=panel.locator('.is-'+state),fill=row.locator('.overlay-sample-track i');
   assert.equal(await fill.evaluate(n=>getComputedStyle(n).backgroundColor),color);
   assert.ok(Math.abs(await fill.evaluate(n=>parseFloat(n.style.width)/100)-progress)<.00001);
   assert.ok((await row.getAttribute('title')).length>5);
  }
  assert.equal(await panel.evaluate(n=>n.scrollWidth<=n.clientWidth+1),true,'no horizontal panel overflow '+width);
 }
 const card=page.locator('[data-layout-component=purchase]');
 const a=await card.boundingBox();await page.evaluate(()=>{overlayLayoutDraft.RIFT.purchase={x:.1,y:.2,w:.3,h:.2,visible:true};renderOverlayStudio()});const b=await card.boundingBox();assert.ok(b.width>a.width&&b.height>a.height,'preview follows configured size');
 await page.evaluate(()=>{$('purchase-overlay-transparency').value=65;renderOverlayStudio()});assert.equal(await card.evaluate(n=>n.style.opacity),'0.35');
 assert.equal(await card.locator('[data-layout-drag=purchase]').count(),1);assert.equal(await card.locator('[data-layout-resize=purchase]').count(),1);
 await page.evaluate(()=>{overlayLayoutDraft.RIFT.purchase.visible=false;renderOverlayStudio()});assert.equal(await card.isVisible(),false);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'page overflow '+width);assert.deepEqual(errors,[]);await page.close();
}}finally{await browser.close()}
console.log('PASS D08.5.135: both previews/three progress states, correct ratios/colors/gold, configured size/transparency/visibility and preserved handles in 1440/800/480 without overflow.');
})().catch(error=>{console.error(error);process.exitCode=1});
