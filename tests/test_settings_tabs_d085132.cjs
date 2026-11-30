'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const preferenceControlIds=["coach-profile", "discard-settings", "gold-threshold", "health-threshold", "lane-alert-cooldown", "lane-cs-threshold", "lane-deficit-enabled", "lane-level-threshold", "layout-show-alerts", "layout-show-purchase", "module-gold", "module-health", "module-milestones", "module-objectives", "module-vision", "notification-enabled", "opponent-comparison-enabled", "overlay-duration", "overlay-enabled", "overlay-layout-mode", "overlay-layout-reset", "overlay-monitor", "overlay-preview-live", "overlay-transparency", "pause-coach-settings", "performance-auto", "performance-complete", "performance-game", "performance-normal", "purchase-overlay-enabled", "purchase-overlay-transparency", "rate", "reminder-minutes", "reopen-onboarding", "role", "save-settings", "speech-gap", "test-notification-settings", "test-overlay-settings", "test-voice-settings", "unified-h", "unified-overlay-enabled", "unified-reset", "unified-transparency", "unified-w", "unified-x", "unified-y", "voice-enabled", "voice-name", "volume"];
const cut=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x);assert(x>=0&&y>x,a);return source.slice(x,y)};
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',route=>route.abort());
 await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));await page.addStyleTag({content:css});
 const controls=await page.evaluate(()=>[...document.querySelectorAll('#settings-form input,#settings-form select,#settings-form button')].map(n=>n.id).filter(Boolean).sort());
 assert.deepEqual(controls.filter(id=>!['export-diagnostics','patch-check'].includes(id)),preferenceControlIds,'all preference controls stay in the original single form');
 await page.addScriptTag({content:`
 const $=id=>document.getElementById(id),setText=(id,text)=>$(id).textContent=text,setValue=(id,value)=>$(id).value=value;
 let currentView='home',homeScoreboard=null,matchupGuideRequest=null,matchupChampionEntry=null,draftBrowseOpen=false,homeChampionHistoryRequest=null;
 const quickBuildViews=new WeakMap(),moduleNames=['health','gold','vision','objectives','milestones'],calls=[];
 let connected=true,settingsDirty=false,settingsSaving=false,settingsInitialized=false,overlayLayoutDraft=null,overlayCustomDraft=null,overlayLayoutMode='RIFT',overlayPresetSelection={RIFT:'custom',ARAM:'custom'},overlayDisplayAreas=null,overlayDisplayAreasRequested=false,overlayPointerDrag=null;
 let state={settings:{notification_enabled:true,performance_mode:'normal',modules:{health:true,gold:true,vision:true,objectives:true,milestones:true},voice_enabled:false,voice_name:'',volume:75,rate:0,role:'AUTO',health_threshold:25,gold_threshold:1500,reminder_minutes:3,speech_gap:18},app:{paused:false}};
 function closeHomeScoreboard(){}function clearPreparationPersonal(){}function closeEvolutionExplorer(){}function closeMasteryExplorer(){}function closeHomeChampionsExplorer(){}function closeHomeTrendExplorer(){}
 function syncHomeMatches(){}function openPreparation(){}function loadRiotAccounts(){calls.push({kind:'accounts'})}function loadOfficialHistory(){}function renderOfficialHistory(){}function stopPreparationPolling(){}function syncPlayerProfiles(){}function renderPlayers(){}function renderDraft(){}function renderSmartTab(){}function renderMatchStage(){}
 function renderState(){}async function refreshState(){}function renderPurchaseOverlayControls(){}function toast(message){calls.push({kind:'toast',message})}
 async function api(url,options={}){calls.push({url,options});if(url==='/api/settings')return {settings:{...state.settings,...options.body}};if(url==='/api/overlay/displays')return {};if(url==='/api/overlay/preview')return {message:'fixture preview'};throw Error('Unexpected API '+url)}
 async function action(name){calls.push({kind:'action',name})}
 ${cut('  function showView(', '  async function loadMatchupCatalog(')}
 ${cut('  const defaultOverlayLayouts =', '  function resultInfo(')}
 ${cut('  $("settings-tabs").addEventListener(', '  document.querySelectorAll("[data-go]")')}
 ${source.split('\n').find(line=>line.includes('document.querySelectorAll("[data-go]").forEach'))}
 ${cut('  $("coach-profile").addEventListener(', '  $("select-demo-summary").addEventListener(')}
 ${cut('  $("pause-coach").addEventListener(', '  $("quick-notification").addEventListener(')}
 ${cut('  ["test-notification", "test-notification-settings"].forEach(', '  $("finish-session").addEventListener(')}
 $('settings-fields').disabled=false;$('pause-coach').disabled=false;$('pause-coach-settings').disabled=false;$('test-notification-settings').disabled=false;$('test-overlay-settings').disabled=false;
 syncSettings();showView('settings');
 `});
 assert.equal(await page.locator('.sidebar .navigation [data-view]').count(),5);
 assert.deepEqual(await page.locator('#settings-tabs [role=tab]').allTextContents(),['Conta & API','Avisos & Coach','Overlay no Jogo','Desempenho & Sistema']);
 assert.equal(await page.locator('#settings-form .settings-savebar').count(),1);assert.equal(await page.locator('#riot-key-form').evaluate(n=>n.closest('#settings-form')===null),true);assert.equal(await page.locator('#riot-profile-form').evaluate(n=>n.closest('#settings-form')===null),true);
 const expected={account:['riot-key-input','riot-profile-form','riot-mastery-open'],coach:['notification-enabled','coach-profile','module-health','pause-coach-settings'],overlay:['overlay-enabled','purchase-overlay-enabled','overlay-monitor','overlay-preview-stage','overlay-layout-reset'],system:['performance-normal','coach-resource-usage','export-diagnostics','reopen-onboarding']};
 for(const [key,ids] of Object.entries(expected)){
  await page.locator('#settings-tab-'+key).click();assert.equal(await page.locator('[data-settings-panel]:visible').count(),1);
  assert.equal(await page.locator('#settings-tab-'+key).getAttribute('aria-selected'),'true');
  for(const id of ids)assert.equal(await page.locator('#'+id).isVisible(),true,key+' contains '+id);
  assert.equal(await page.locator('.settings-savebar').isVisible(),key!=='account');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+width+' '+key);
 }
 await page.evaluate(()=>showView('profile',{focus:true}));assert.equal(await page.locator('#settings-tab-account').getAttribute('aria-selected'),'true');assert.equal(await page.locator('#settings-title').evaluate(n=>document.activeElement===n),true);
 await page.evaluate(()=>showView('riot-profile'));assert.equal(await page.evaluate(()=>currentView),'settings');
 await page.evaluate(()=>document.querySelector('.coach-panel-footer [data-go=settings]').click());assert.equal(await page.locator('#settings-tab-coach').getAttribute('aria-selected'),'true');
 await page.locator('#settings-tab-coach').focus();await page.keyboard.press('ArrowRight');assert.equal(await page.locator('#settings-tab-overlay').getAttribute('aria-selected'),'true');await page.keyboard.press('End');assert.equal(await page.locator('#settings-tab-system').getAttribute('aria-selected'),'true');await page.keyboard.press('Home');assert.equal(await page.locator('#settings-tab-account').getAttribute('aria-selected'),'true');
 // Draft preferences remain intact across panels; one save submits all categories.
 await page.locator('#settings-tab-coach').click();await page.locator('#coach-advanced > summary').click();await page.locator('#health-threshold').fill('30');
 await page.locator('#test-notification-settings').click();await page.locator('#pause-coach-settings').click();assert.equal(await page.evaluate(()=>state.app.paused),true);
 await page.locator('#settings-tab-overlay').click();await page.locator('#overlay-transparency').fill('35');await page.locator('#overlay-transparency').dispatchEvent('input');
 await page.locator('[data-layout-preset=distributed]').click();assert.equal(await page.locator('[data-layout-preset=distributed]').getAttribute('aria-pressed'),'true');
 const prior=await page.locator('[data-layout-component=alerts]').boundingBox(),handle=page.locator('[data-layout-drag=alerts]');await handle.scrollIntoViewIfNeeded();const box=await handle.boundingBox();await page.mouse.move(box.x+10,box.y+8);await page.mouse.down();await page.mouse.move(box.x+35,box.y+23,{steps:3});await page.mouse.up();assert.equal(await page.locator('[data-layout-preset=custom]').getAttribute('aria-pressed'),'true');
 const oldWidth=await page.evaluate(()=>layoutComponent('alerts').w),resize=page.locator('[data-layout-resize=alerts]');await resize.scrollIntoViewIfNeeded();const corner=await resize.boundingBox();await page.mouse.move(corner.x+corner.width/2,corner.y+corner.height/2);await page.mouse.down();await page.mouse.move(corner.x+corner.width/2+18,corner.y+corner.height/2+12,{steps:3});await page.mouse.up();assert.ok(await page.evaluate(()=>layoutComponent('alerts').w)>oldWidth,'resize remains functional');
 await page.locator('#overlay-layout-reset').click();assert.equal(await page.evaluate(()=>layoutComponent('alerts').x),.385);
 await page.locator('#test-overlay-settings').click();
 await page.locator('#settings-tab-system').click();await page.locator('#performance-game').check();await page.locator('#save-settings').click();
 const patch=await page.evaluate(()=>calls.filter(c=>c.url==='/api/settings').at(-1).options.body);assert.equal(patch.health_threshold,30);assert.equal(patch.overlay_transparency,35);assert.equal(patch.performance_mode,'game');assert.equal(await page.locator('#save-settings').isDisabled(),true);
 await page.locator('#settings-tab-coach').click();await page.locator('#health-threshold').fill('40');await page.locator('#settings-tab-overlay').click();await page.locator('#discard-settings').click();assert.equal(await page.locator('#health-threshold').inputValue(),'30');
 // An invalid hidden field reveals its panel before showing native validation.
 await page.locator('#settings-tab-coach').click();await page.locator('#health-threshold').fill('9');await page.locator('#coach-advanced > summary').click();await page.locator('#settings-tab-system').click();await page.locator('#save-settings').click();assert.equal(await page.locator('#settings-tab-coach').getAttribute('aria-selected'),'true');assert.equal(await page.locator('#health-threshold').evaluate(n=>document.activeElement===n),true);await page.locator('#discard-settings').click();
 assert.ok(await page.evaluate(()=>calls.some(c=>c.name==='test_notification')&&calls.some(c=>c.name==='test_overlay')));
 assert.deepEqual(errors,[]);await page.close();
}}finally{await browser.close()}
console.log('PASS D08.5.132: 5 routes, 4 accessible panels/keyboard, aliases/Coach shortcut, all original preference controls/forms, one savebar, cross-tab save/discard/validation, overlay drag/preset/reset, tests/pause and 1440/800/480 without overflow.');
})().catch(error=>{console.error(error);process.exitCode=1});
