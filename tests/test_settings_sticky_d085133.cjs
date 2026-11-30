'use strict';
// Isolated layout/scroll QA. Production logic is loaded unchanged, no API or user data.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',route=>route.abort());
 await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));await page.addStyleTag({content:css});
 await page.addScriptTag({content:`
 const $=id=>document.getElementById(id);
 ${cut('  function selectSettingsTab(', '  async function loadMatchupCatalog(')}
 ${cut('  $("settings-tabs").addEventListener(', '  document.querySelectorAll("[data-go]")')}
 for(const view of document.querySelectorAll('.view'))view.hidden=view.id!=='view-settings';$('settings-fields').disabled=false;selectSettingsTab('coach');
 `});
 const layout=await page.evaluate(()=>{
  const r=n=>{const b=n.getBoundingClientRect();return {x:b.x,y:b.y,width:b.width,height:b.height,bottom:b.bottom}};
  return {delivery:r(document.querySelector('.delivery-settings')),advanced:r(document.querySelector('#coach-advanced')),modules:r(document.querySelector('[aria-labelledby=modules-title]')),closed:!document.querySelector('#coach-advanced').open,inside:document.querySelector('#coach-advanced').contains(document.querySelector('.threshold-section'))};
 });
 assert.ok(layout.closed && layout.inside);assert.ok(layout.advanced.y>=Math.max(layout.delivery.bottom,layout.modules.bottom));
 if(width>680){assert.ok(layout.modules.x>layout.delivery.x+layout.delivery.width);assert.ok(Math.abs(layout.modules.y-layout.delivery.y)<1)}else assert.ok(layout.modules.y>=layout.delivery.bottom);
 await page.locator('#settings-tab-system').click();
 const system=await page.evaluate(()=>{
  const rect=n=>{const b=n.getBoundingClientRect();return {x:b.x,y:b.y,width:b.width,height:b.height,bottom:b.bottom}};
  return {modes:[...document.querySelectorAll('.performance-mode-option')].map(rect),performance:rect(document.querySelector('.performance-settings')),diagnostics:rect(document.querySelector('.settings-diagnostics')),privacy:rect(document.querySelector('.privacy-permissions'))};
 });
 if(width>600){assert.ok(system.modes.every(b=>Math.abs(b.y-system.modes[0].y)<1));assert.ok(system.modes[1].x>system.modes[0].x)}else assert.ok(system.modes[2].y>system.modes[1].y && system.modes[1].y>system.modes[0].y);
 assert.ok(system.diagnostics.y>=system.performance.bottom);
 if(width>900){assert.ok(system.privacy.x>system.diagnostics.x);assert.ok(Math.abs(system.privacy.y-system.diagnostics.y)<1);assert.ok(Math.abs(system.privacy.height-system.diagnostics.height)<1)}else assert.ok(system.privacy.y>=system.diagnostics.bottom);
 assert.equal(await page.locator('.settings-savebar').count(),1);
 // Force enough fixture-only content to exercise each panel's scrolling in both hosts.
 await page.evaluate(()=>{for(const panel of document.querySelectorAll('[data-settings-panel]')){const tail=document.createElement('div');tail.className='fixture-scroll-tail';tail.style.height='1100px';panel.append(tail)}});
 for(const host of ['window','workspace']){
  await page.evaluate(host=>{window.scrollTo(0,0);const main=document.querySelector('.workspace');main.style.height=host==='workspace'?'650px':'';main.style.overflowY=host==='workspace'?'auto':'';main.style.overflowX=host==='workspace'?'clip':'';main.scrollTop=0},host);
  for(const key of ['account','coach','overlay','system']){
   await page.evaluate(({key,host})=>{selectSettingsTab(key);if(host==='window')window.scrollTo(0,0);else document.querySelector('.workspace').scrollTop=0}, {key,host});
   const start=await page.locator('#settings-tabs').boundingBox();
   await page.evaluate(({host,offset})=>{if(host==='window')window.scrollTo(0,offset);else document.querySelector('.workspace').scrollTop=offset},{host,offset:start.y+300});await page.waitForTimeout(60);
   const state=await page.locator('#settings-tabs').evaluate(n=>{const b=n.getBoundingClientRect(),main=document.querySelector('.workspace'),s=getComputedStyle(n);return {top:b.top,height:b.height,hostTop:main.getBoundingClientRect().top+main.clientTop,position:s.position,z:s.zIndex,blur:s.backdropFilter,background:s.backgroundColor}});
   assert.equal(state.position,'sticky');assert.equal(state.z,'20');assert.match(state.blur,/blur\(8px\)/);assert.equal(state.background,'rgba(2, 11, 18, 0.94)');
   assert.ok(Math.abs(state.top-(host==='window'?0:state.hostTop))<2,'sticky anchor '+JSON.stringify({width,host,key,state}));
   const topBefore=state.top;await page.evaluate(host=>{if(host==='window')window.scrollBy(0,150);else document.querySelector('.workspace').scrollTop+=150},host);await page.waitForTimeout(40);assert.ok(Math.abs((await page.locator('#settings-tabs').boundingBox()).y-topBefore)<2,'no drift during scroll');
   assert.equal(await page.locator('[data-settings-panel]:visible').count(),1);assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'horizontal overflow '+width+' '+host+' '+key);
   assert.ok(await page.locator('.workspace').evaluate(n=>n.scrollWidth<=n.clientWidth+1),'workspace overflow '+width);
  }
 }
 assert.deepEqual(errors,[]);await page.close();
}}finally{await browser.close()}
console.log('PASS D08.5.133: card placement, 3 modes/equal diagnostic-privacy columns, narrow stacking, one savebar and all 4 tabs sticky in window/workspace scroll at 1440/800/480 without overflow.');
})().catch(error=>{console.error(error);process.exitCode=1});
