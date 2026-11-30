'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8'),source=fs.readFileSync('web/app.js','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const advanced=['opponent-comparison-enabled','lane-deficit-enabled','lane-cs-threshold','lane-level-threshold','lane-alert-cooldown','role','health-threshold','gold-threshold','reminder-minutes','speech-gap'];
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>r.abort());
 await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));await page.addStyleTag({content:css});
 await page.addScriptTag({content:`const $=id=>document.getElementById(id);${cut('  function selectSettingsTab(', '  async function loadMatchupCatalog(')}
 for(const view of document.querySelectorAll('.view'))view.hidden=view.id!=='view-settings';$('settings-fields').disabled=false;selectSettingsTab('coach');`});
 const details=page.locator('#coach-advanced');assert.equal(await details.getAttribute('open'),null);
 assert.equal(await details.locator('details').count(),0,'one advanced disclosure');
 assert.equal(await page.locator('#voice-options').getAttribute('open'),null,'voice remains compact');
 for(const id of advanced){assert.equal(await page.locator('#'+id).count(),1);assert.equal(await page.locator('#'+id).isVisible(),false);assert.equal(await details.locator('#'+id).count(),1)}
 for(const id of ['notification-enabled','test-notification-settings','pause-coach-settings','coach-profile','module-health','module-gold','module-vision','module-objectives','module-milestones'])assert.ok(await page.locator('#'+id).isVisible(),id);
 const layout=await page.evaluate(()=>{const r=n=>{const b=n.getBoundingClientRect();return {x:b.x,y:b.y,bottom:b.bottom,width:b.width}};return {left:r(document.querySelector('.delivery-settings')),right:r(document.querySelector('[aria-labelledby=modules-title]')),advanced:r(document.querySelector('#coach-advanced')),save:r(document.querySelector('.settings-savebar'))}});
 assert.ok(layout.advanced.y>=Math.max(layout.left.bottom,layout.right.bottom),'advanced below both columns');
 if(width>680){assert.ok(layout.right.x>layout.left.x);assert.ok(Math.abs(layout.left.y-layout.right.y)<1);assert.ok(layout.save.bottom<=900,'closed essentials fit screen '+JSON.stringify({width,layout}))}
 else assert.ok(layout.right.y>=layout.left.bottom,'narrow stacking');
 const noOverflow=async()=>assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth&&document.querySelector('.workspace').scrollWidth<=document.querySelector('.workspace').clientWidth+1),'horizontal overflow '+width);
 await noOverflow();await details.locator('summary').focus();await page.keyboard.press('Enter');
 assert.equal(await details.evaluate(n=>n.open),true);
 for(const id of advanced)assert.equal(await page.locator('#'+id).isVisible(),true,id);
 await page.locator('#health-threshold').fill('35');await page.locator('#role').selectOption('JUNGLE');
 await noOverflow();await details.locator('summary').click();
 assert.equal(await details.evaluate(n=>n.open),false);assert.equal(await page.locator('#health-threshold').inputValue(),'35');assert.equal(await page.locator('#role').inputValue(),'JUNGLE');
 assert.equal(await page.locator('#health-threshold').evaluate(n=>n.form.id),'settings-form');
 assert.equal(await page.locator('#settings-form .settings-savebar').count(),1);
 await noOverflow();assert.deepEqual(errors,[]);await page.close();
}}finally{await browser.close()}
console.log('PASS D08.5.141: compact essentials, one closed advanced disclosure, controls/values/form preserved, keyboard open/close and 1440/800/480 without horizontal overflow.');
})().catch(e=>{console.error(e);process.exitCode=1});
