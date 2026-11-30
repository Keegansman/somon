'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
let source=fs.readFileSync(path.join(__dirname,'test_plan_polish_d085101.cjs'),'utf8');
const marker="   assert.equal(await panel.evaluate(n=>getComputedStyle(n).padding),'14px 16px');";
const checks=String.raw`
   if(index===0){
    await page.addScriptTag({content:
     'let opponentsSignature="";const overlayCalls=[];function action(name,button,message){overlayCalls.push({name,id:button.id,message})}\n'+
     cut('  function canShowComparison(', '  function opponentRole(')+cut('  function opponentRole(', '  function readingArrow(')+
     src.split('\n').find(line=>line.includes('$("show-comparison").addEventListener("click"'))
    });
    await page.evaluate(()=>globalThis.originalOverlayButton=$('show-comparison'));
   }
   assert.equal(await page.locator('#show-comparison').count(),1);
   const overlay=page.locator('#tab-comparison > .live-comparison-heading #show-comparison');
   assert.equal(await overlay.innerText(),'Mostrar no jogo');assert.equal(await overlay.evaluate(n=>n===originalOverlayButton),true,'same persistent action node');
   assert.equal(await page.locator('#view-dashboard summary').filter({hasText:/Comparação e sobreposição|Notificações e som/}).count(),0);
   assert.equal(await page.locator('.coach-panel .module-dots,.coach-panel [data-module-dot],.coach-panel .live-controls-detail').count(),0);
   for(const id of ['live-reference-compat','live-comparison-compat','live-delivery-compat','lane-reading-content','opponents-panel','quick-notification'])assert.equal(await page.locator('#'+id).isVisible(),false,'compatibility stays hidden '+id);
   assert.equal(await page.locator('.coach-panel #quick-notification').count(),0);
   const beforeOverlay=await page.evaluate(()=>overlayCalls.length);
   await page.evaluate(()=>{
    globalThis.cleanupSaved={overlay:state.app.overlay,lane:state.snapshot.lane_opponent,alerts:state.alerts,summary:state.demo_summary};
    state.app.overlay={available:false};state.demo_summary=null;
    state.snapshot.lane_opponent={status:'available',own:{...players.ally[0],role:'TOP'},opponent:{...players.enemy[0],role:'TOP'},differences:{cs:3,kills:1,deaths:0,assists:2}};
    renderOpponents();$('show-comparison').click();
   });assert.equal(await overlay.isDisabled(),true);assert.equal(await page.evaluate(()=>overlayCalls.length),beforeOverlay);
   await page.evaluate(()=>{state.app.overlay.available=true;renderOpponents()});assert.equal(await overlay.isEnabled(),true);
   assert.deepEqual(await page.evaluate(()=>{
    const mode=state.app.mode,complete=state.app.session_complete;
    state.app.mode='live';state.app.session_complete=false;const active=canShowComparison();
    state.app.session_complete=true;const ended=canShowComparison();state.app.mode=mode;state.app.session_complete=complete;
    return {active,ended};
   }),{active:true,ended:false},'real-mode availability rules unchanged');
   await overlay.click();assert.deepEqual(await page.evaluate(()=>overlayCalls.at(-1)),{name:'show_comparison',id:'show-comparison',message:'Comparação enviada à sobreposição.'});
   await overlay.focus();await page.evaluate(()=>{state.snapshot.game_time+=1;players.ally[0].kills+=1;renderSmartTab();players.ally[0].kills-=1;renderSmartTab()});
   assert.equal(await overlay.evaluate(n=>n===originalOverlayButton&&document.activeElement===n),true,'rerender retains node, handler and focus');
   await overlay.press('Space');assert.equal(await page.evaluate(()=>overlayCalls.length),beforeOverlay+2,'one action per explicit mouse/keyboard click');
   await page.evaluate(()=>{state.demo_summary={completed:true};renderOpponents()});assert.equal(await overlay.isDisabled(),true,'completed match keeps existing overlay block');
   await page.evaluate(()=>{state.demo_summary=null;state.snapshot.lane_opponent={status:'unavailable'};renderOpponents()});assert.equal(await overlay.isDisabled(),true,'missing comparison stays blocked');
   await page.evaluate(()=>{
    state.alerts=[{id:'new-'+state.snapshot.game_time,kind:'gold',title:'Ouro para uma compra',text:'Confira os componentes no guia.',game_time:240},{id:'older',kind:'vision',title:'Lembrete de visão',text:'Texto comprido '+ 'observação'.repeat(25),game_time:180}];renderAlerts();
   });
   const coach=page.locator('.coach-panel');assert.equal(await coach.evaluate(n=>getComputedStyle(n).padding),'14px 16px');
   assert.equal(await coach.locator('.alert-item').count(),2);assert.match(await coach.locator('.alert-item').first().innerText(),/Ouro para uma compra/);
   assert.equal(await coach.getByRole('button',{name:'Ajustar avisos'}).count(),1);
   for(const node of await page.locator('#tab-comparison,.live-comparison-heading,.coach-panel,.coach-panel .alert-feed,.coach-panel .alert-item').all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true,'clean layout width '+width);
   const comparisonBox=await page.locator('#tab-comparison').boundingBox(),overlayBox=await overlay.boundingBox();assert.ok(overlayBox.x+overlayBox.width<=comparisonBox.x+comparisonBox.width-15,'overlay inset from right border');
   await coach.getByRole('button',{name:'Ajustar avisos'}).click();assert.equal(await page.evaluate(()=>actions.at(-1)),'settings','existing settings access');
   await page.evaluate(()=>{
    state.app.overlay=cleanupSaved.overlay;state.snapshot.lane_opponent=cleanupSaved.lane;state.alerts=cleanupSaved.alerts;state.demo_summary=cleanupSaved.summary;renderOpponents();renderAlerts();
   });assert.equal(await coach.locator('.feed-empty .empty-orbit,.feed-empty > span').count(),0,'empty state has no decoration');
`;
if(!source.includes(marker))throw new Error('D101 fixture insertion point missing');
source=source.replace(marker,checks+'\n'+marker).replace('PASS D08.5.101:','PASS D08.5.102: hidden legacy/notification controls, persistent overlay action with existing gates, mouse/keyboard/focus, compact Coach feed and settings link in 1440/800/480; D101 preserved:');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;test._compile(source,__filename);
