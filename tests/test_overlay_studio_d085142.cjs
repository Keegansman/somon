'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>r.abort());
 await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));await page.addStyleTag({content:css});
 await page.addScriptTag({content:`
 const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
 let settingsDirty=false,settingsSaving=false,overlayPointerDrag=null,overlayLayoutDraft=null,overlayCustomDraft=null,overlayLayoutMode='RIFT',overlayPresetSelection={RIFT:'custom',ARAM:'custom'},overlayDisplayAreas=null,overlayDisplayAreasRequested=false;
 const actions=[];function action(name){actions.push(name)}
 ${cut('  const defaultOverlayLayouts =', '  function syncSettings(')}
 ${cut('  function selectSettingsTab(', '  async function loadMatchupCatalog(')}
 ${cut('  function updateSaveStatus()', '  function settingsFromForm()')}
 ${cut('  $("settings-form").addEventListener("change",', '  document.querySelectorAll("[data-layout-preset]")')}
 ${cut('  document.querySelectorAll("[data-layout-preset]").forEach((button) => button.addEventListener(', '  $(\'unified-reset\')')}
 ${cut('  const overlayStage =', '  $("settings-form").addEventListener("submit",')}
 ${source.split('\n').find(line=>line.includes('$("test-overlay-settings").addEventListener'))}
 for(const view of document.querySelectorAll('.view'))view.hidden=view.id!=='view-settings';$('settings-fields').disabled=false;$('test-overlay-settings').disabled=false;
 overlayLayoutDraft=copyOverlayLayouts(defaultOverlayLayouts);overlayCustomDraft=copyOverlayLayouts(defaultOverlayLayouts);selectSettingsTab('overlay');
 `});
 assert.deepEqual(errors,[]);
 for(const selector of ['.transparency-preview','#overlay-preview-live','.overlay-component-toggles','#layout-show-alerts','#layout-show-purchase'])assert.equal(await page.locator(selector).isVisible(),false,selector);
 for(const id of ['overlay-preview-live','layout-show-alerts','layout-show-purchase','overlay-notice-preview','purchase-overlay-preview'])assert.equal(await page.locator('#'+id).count(),1,id);
 const dimensions=await page.locator('#overlay-preview-stage').boundingBox();assert.ok(dimensions.width<=680.5);assert.ok(Math.abs(dimensions.width/dimensions.height-16/9)<.01,JSON.stringify({width,dimensions}));assert.ok(dimensions.height<=383);
 const toolbar=page.locator('.overlay-studio-toolbar');assert.equal(await toolbar.locator('#overlay-layout-mode').count(),1);assert.equal(await toolbar.locator('[data-layout-preset]').count(),4);assert.equal(await toolbar.locator('#overlay-layout-reset').count(),1);
 if(width===1440){const positions=await Promise.all(['.overlay-mode-field','.overlay-presets','#overlay-layout-reset'].map(s=>toolbar.locator(s).boundingBox()));assert.ok(positions.every(b=>Math.abs(b.y+b.height-positions[0].y-positions[0].height)<2),'single desktop toolbar');const cards=await page.locator('.overlay-studio-control-card').evaluateAll(ns=>ns.map(n=>n.getBoundingClientRect().height));assert.ok(Math.abs(cards[0]-cards[1])<1)}
 await page.locator('[data-layout-preset=distributed]').click();
 const before=await page.evaluate(()=>({...layoutComponent('alerts')}));
 const grip=page.locator('[data-layout-drag=alerts]');await grip.scrollIntoViewIfNeeded();let box=await grip.boundingBox();
 await page.mouse.move(box.x+8,box.y+6);await page.mouse.down();await page.mouse.move(box.x+30,box.y+18,{steps:4});await page.mouse.up();
 const moved=await page.evaluate(()=>({...layoutComponent('alerts')}));assert.ok(moved.x>before.x && moved.y>before.y,'drag works '+width);
 const resize=page.locator('[data-layout-resize=alerts]');box=await resize.boundingBox();await page.mouse.move(box.x+8,box.y+8);await page.mouse.down();await page.mouse.move(box.x+30,box.y+20,{steps:4});await page.mouse.up();
 const resized=await page.evaluate(()=>({...layoutComponent('alerts')}));assert.ok(resized.w>moved.w && resized.h>moved.h,'resize works '+width);assert.equal(await page.locator('#save-settings').isEnabled(),true,JSON.stringify(await page.evaluate(()=>({settingsDirty,settingsSaving,disabled:$('save-settings').disabled,fieldset:$('settings-fields').disabled,errors:$('save-status').textContent}))));
 await page.locator('#overlay-layout-reset').click();assert.equal(await page.evaluate(()=>layoutComponent('alerts').x),.385);
 await page.locator('#overlay-layout-mode').selectOption('ARAM');assert.equal(await page.evaluate(()=>overlayLayoutMode),'ARAM');assert.ok(await page.locator('[data-layout-component=purchase]').isVisible());
 await page.locator('#test-overlay-settings').click();assert.deepEqual(await page.evaluate(()=>actions),['test_overlay']);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.querySelector('.workspace').scrollWidth<=document.querySelector('.workspace').clientWidth+1),'overflow '+width);
 assert.deepEqual(errors,[]);await page.close();
}}finally{await browser.close()}
console.log('PASS D08.5.142: compact stage/toolbar, duplicate controls hidden with IDs retained, drag/resize/mode/presets/reset/test action and 1440/800/480 without overflow.');
})().catch(e=>{console.error(e);process.exitCode=1});
