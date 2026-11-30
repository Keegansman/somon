'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8'),source=fs.readFileSync('web/app.js','utf8');
const start=source.indexOf('  function selectSettingsTab('),end=source.indexOf('  async function loadMatchupCatalog(',start);
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>r.abort());
 await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));await page.addStyleTag({content:css});
 await page.addScriptTag({content:`const $=id=>document.getElementById(id);${source.slice(start,end)}
 for(const view of document.querySelectorAll('.view'))view.hidden=view.id!=='view-settings';$('settings-fields').disabled=false;`});
 for(const [tab,ids] of [['coach',['notification-enabled']],['overlay',['overlay-enabled','purchase-overlay-enabled']]]){
  await page.evaluate(tab=>selectSettingsTab(tab),tab);
  for(const id of ids){const geometry=await page.locator('#'+id).evaluate(n=>{const row=n.closest('.notification-choice'),content=row.querySelector(':scope>div'),toggle=n.closest('.switch'),b=row.getBoundingClientRect(),c=content.getBoundingClientRect(),t=toggle.getBoundingClientRect(),s=getComputedStyle(row);return {padding:[s.paddingTop,s.paddingRight,s.paddingBottom,s.paddingLeft],left:c.left-b.left,right:b.right-t.right,inside:t.right<=b.right && c.left>=b.left,width:b.width,scroll:row.scrollWidth}});
   assert.deepEqual(geometry.padding,['14px','16px','14px','16px'],id+' '+width);
   assert.ok(geometry.left>=16 && geometry.right>=16 && geometry.inside,id+' insets');assert.ok(geometry.scroll<=geometry.width+1,id+' row overflow');
  }
  if(tab==='overlay'){const gap=await page.evaluate(()=>{const grid=document.querySelector('.overlay-studio-controls').getBoundingClientRect(),studio=document.querySelector('.overlay-studio').getBoundingClientRect();return studio.top-grid.bottom});assert.ok(Math.abs(gap-16)<1,'16px separation '+width+' got '+gap)}
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth && document.querySelector('.workspace').scrollWidth<=document.querySelector('.workspace').clientWidth+1),'page overflow '+width+' '+tab);
 }
 assert.deepEqual(errors,[]);await page.close();
}}finally{await browser.close()}
console.log('PASS D08.5.143: three toggle blocks have 14x16 padding, switches/content remain inset, studio gap is 16px and 1440/800/480 have no horizontal overflow.');
})().catch(e=>{console.error(e);process.exitCode=1});
