'use strict';
// Real local builds/profiles, isolated browser; all asset traffic fulfilled locally.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const {execFileSync}=require('node:child_process');
const source=fs.readFileSync('web/app.js','utf8'),css=fs.readFileSync('web/style.css','utf8');
const read=file=>JSON.parse(fs.readFileSync('offline-data/build-patches/'+file,'utf8'));
const catalog=read(read('current.json').file),cards=read('champion-cards-p15.json');
const profiles=JSON.parse(fs.readFileSync('web/champion-profiles.json','utf8'));
const names=Object.fromEntries(catalog.items.map(row=>[row.id,row.name]));
const cut=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x);assert(x>=0&&y>x,a);return source.slice(x,y)};
const check114=process.env.CHAMPION_DETAIL_D114==='1';
const check116=process.env.CHAMPION_DETAIL_D116==='1';
const check117=process.env.CHAMPION_DETAIL_D117==='1';
const check119=process.env.CHAMPION_DETAIL_D119==='1';
const check120=process.env.CHAMPION_DETAIL_D120==='1';
const check121=process.env.CHAMPION_DETAIL_D121==='1';
const builds=catalog.package.builds.filter(row=>(check119 ? [105,202,64] : check117 ? [202,64,86] : check114 ? [64,86,164] : [86,164,58]).includes(row.champion_id) && row.role===(row.champion_id===64 ? 'JUNGLE' : row.champion_id===202 ? 'ADC' : row.champion_id===105 ? 'MID' : 'TOP'));
const metadata=JSON.parse(execFileSync('runtime/python.exe',['-c',"import json;from pathlib import Path;from build_packages import load_package;p=load_package(Path('offline-data/build-patches'),include_item_names=True);print(json.dumps({'details':p.get('item_details',{}),'styles':p.get('rune_styles',[])}))"],{encoding:'utf8'}));
const details=metadata.details;
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];
 page.on('pageerror',error=>errors.push(error.message));
 await page.route('**/*',route=>{
   if(route.request().url().includes('/champion-card/perk/8230?'))return route.fulfill({status:404,body:''});
   return route.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jxO8AAAAASUVORK5CYII=','base64')});
 });
 await page.setContent('<base href="http://fixture.invalid/"><main id="view-builds"><section id="hero"></section><section id="equipment"></section><section id="preparation-quick-build" class="d085-quick-build"><div class="d085-card-surface"></div></section></main>');
 await page.addStyleTag({content:css});
 await page.addScriptTag({content:`
 const element=(tag,cls='',text='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n};
 const $=id=>document.getElementById(id);
 const quickBuildCatalog={flexible_builds:{},equipment:new Map(Object.entries(${JSON.stringify(details)}).map(([id,row])=>[Number(id),row])),rune_names:${JSON.stringify(cards.rune_names)},rune_styles:${JSON.stringify(metadata.styles)},rune_descriptions:{},guidance:{}};
 const quickBuildModels=new WeakMap(),EDITORIAL_NAMES={};
 quickBuildCatalog.item_names=${JSON.stringify(names)};
 ${cut('  function quickItemName(', '  function indexQuickEquipment(')}
 const builds=${JSON.stringify(builds)},cards=${JSON.stringify(cards.champions)},quickBuildChampions=[];
 const tabChampionProfiles=${JSON.stringify(profiles)};
 function tabChampionProfile(player){return tabChampionProfiles.champions[player.champion_id]}
 function draftPlanSection(label,...children){const n=element('details');n.append(element('summary','',label),...children);return n}
 const d07Gold=value=>value+' g';
 ${cut('  function cardAssetPath(', '  function refreshPreparedCardImages(')}
 ${cut('  function gameAsset(', '  function purchaseOverlayControls(')}
 ${cut('  function quickEquipmentButton(', '  function paintQuickEquipmentEditor(')}
 ${cut('  function finalBuildEntries(', '  function editorialItemName(')}
 ${cut('  function quickEquipmentConflict(', '  function editQuickSlot(')}
 ${cut('  function quickBuildModel(', '  function plannedQuickSlots(')}
 ${cut('  function quickBuildItemGroup(', '  async function copyQuickBuild(')}
 ${cut('  function quickBuildChoice(', '  function preparationPortraitFrame(')}
 let offmetaLoaded=true,offmetaLoading=false,offmetaError='',offmetaMessage='';
 ${cut('  function renderPreparationBuildChoices(', '  async function deleteOffmetaBuild(')}
 ${cut('  function renderQuickBuildOption(', '  function createChampionLoadoutActions(')}
 function createChampionLoadoutActions(){}
 const preparationBuildVariants=new Map();
 function renderQuickBuild(panel,subject){const id=preparationBuildVariants.get('fixture');renderVariant(builds.findIndex(row=>row.id===id))}
 ${cut('  function livePurchaseItemNote(', '  function inspectLivePurchaseItem(')}
 function preparationSituationalChoices(){return []}
 ${cut('  function renderQuickEquipmentConsultation(', '  function renderChampionCardArt(')}
 ${cut('  function renderChampionCardSkills(', '  function renderChampionCardStats(')}
 ${cut('  function championPerformanceGrade(', '  function homeChampionOrder(')}
 ${cut('  function preparationGlobalTier(', '  function preparationGalleryTile(')}
 ${cut('  function quickBuildExport(', '  function aiFocusedContext(')}
 function aiConsultationText(){return 'fixture: cópia local'}
 let activeView;
 window.renderVariant=index=>{
   window.activeVariantIndex=index;
   const build=builds[index],variant=cards[build.champion_id].variants[build.id];
   $('hero').replaceChildren();appendPreparationHeroProfile($('hero'),build.champion_id,{});
   const entry=preparationPersonalGradeEntry({count:27,wins:18,kda_count:27,average_kda:[5,3,7]});
   $('hero').append(homeChampionGradeBadge(entry));
   const equipment=element('div'),purchase=element('div');
   activeView={equipment,purchase,championCard:{purchase_item_names:${JSON.stringify(cards.purchase_item_names)}},orderPending:false};
   if(${check117}) {
     Object.assign(activeView,{subject:{preparation:true,mode:'RIFT',assetVersion:'16.22.1'},actions:{},shell:{purchaseHost:element('div')}});
     const card=element('div','d085-quick-card');
      const choices={build,options:builds.filter(row=>row.champion_id===build.champion_id),context:'fixture'};
      renderPreparationBuildChoices($('equipment'),card,activeView,choices);
      renderQuickBuildOption($('equipment'),card,activeView,choices,quickBuildModel(build),true,variant);
     $('equipment').replaceChildren(card);
   } else {
     renderChampionEquipment(activeView,build,quickBuildModel(build),variant,'16.22.1');
     $('equipment').replaceChildren(equipment);
   }
 };
 window.grade=championPerformanceGrade;window.entry=preparationPersonalGradeEntry;
 window.tier=preparationGlobalTier;window.badge=preparationTierBadge;
 quickBuildExport($('preparation-quick-build'),true);
 `});
 for(let index=0;index<builds.length;index++){
   await page.evaluate(index=>renderVariant(index),index);
   assert.equal(await page.locator('.d085-order-steps').count(),1);
   assert.equal(await page.locator('.d085-order-steps>li').count(),6);
   if(check117) {
     assert.equal(await page.locator('.d085-modular-card').count(),5);
     assert.equal(await page.locator('.d085-compact-rune').count(),0);
     assert.ok(await page.locator('.d085-rune-trees').isVisible());
     assert.ok(await page.locator('.d085-rune-fragments').isVisible());
     assert.equal(await page.locator('.d085-rune-option[data-selected="true"]').count(),9);
     for(const rune of await page.locator('.d085-rune-option').all())assert.ok((await rune.getAttribute('title')).includes(' · '));
     assert.equal(await page.locator('.d085-full-rune-tree').count(),0);
     assert.equal(await page.locator('.d085-build-path .d085-path-recipe').count(),6);
     assert.equal(await page.locator('.d085-path-component').count(),0,'no invented recipe in current metadata');
     const runeBox=await page.locator('.d085-modular-runes').boundingBox(),itemBox=await page.locator('.d085-modular-items').boundingBox();
     const pathBox=await page.locator('.d085-build-path').boundingBox(),situationalBox=await page.locator('.d085-situational-items').boundingBox(),profileBox=await page.locator('.d085-build-summary').boundingBox();
     if(width>960){
       assert.ok(Math.abs(runeBox.y-itemBox.y)<1);assert.equal(runeBox.width,330);
       assert.ok(itemBox.x>=runeBox.x+330);
     } else assert.ok(runeBox.y<itemBox.y);
     assert.equal(await page.locator('.d085-build-left').evaluate(n=>n.children.length),1,'only runes at left');
     assert.equal(await page.locator('.d085-build-left>.d085-modular-runes').count(),1);
     assert.equal(await page.locator('.d085-build-top>.d085-build-summary').count(),1,'profile in right trio');
     const rightBox=await page.locator('.d085-build-right').boundingBox();
     if(rightBox.width>820){
       assert.ok(Math.abs(itemBox.y-situationalBox.y)<1 && Math.abs(itemBox.y-profileBox.y)<1,'trio top alignment');
       assert.ok(Math.abs(itemBox.height-situationalBox.height)<1 && Math.abs(itemBox.height-profileBox.height)<1,'trio equal heights');
       assert.ok(situationalBox.x>=itemBox.x+itemBox.width && profileBox.x>=situationalBox.x+situationalBox.width,'trio order');
     } else assert.ok(itemBox.y<situationalBox.y && situationalBox.y<profileBox.y,'narrow trio stacks cleanly');
     assert.ok(pathBox.y>=Math.max(itemBox.y+itemBox.height,situationalBox.y+situationalBox.height,profileBox.y+profileBox.height));
     assert.ok(Math.abs(pathBox.width-rightBox.width)<1,'path spans right column');
     assert.ok(await page.locator('.d085-rune-trees').evaluate(n=>n.getBoundingClientRect().width<=300));
     assert.equal(await page.locator('.d085-rune-trees').evaluate(n=>getComputedStyle(n).columnGap),'10px');
     assert.ok(await page.locator('.d085-modular-runes').evaluate(n=>n.scrollWidth<=n.clientWidth+1),'rune card overflow');
     assert.equal(await page.locator('.d085-situational-items>.d085-variant-item-row').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),1);
     assert.equal(await page.locator('.d085-build-summary').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),1);
     assert.ok((await page.locator('.d085-build-summary>div').first().evaluate(n=>getComputedStyle(n).borderLeftColor)).includes('245, 179, 1'));
     if(check119 && builds[index].champion_id===105){
       const boot=cards.champions[105].variants[builds[index].id].initial[0];
       assert.equal(await page.locator('.d085-build-path .d085-path-recipe').nth(1).getAttribute('data-final-item'),String(boot));
       assert.equal(await page.locator('.d085-order-item').nth(1).getAttribute('data-item-id'),String(boot));
     }
     if(check120){
       assert.ok(itemBox.width<=338,'items card stays compact');
       assert.equal(await page.locator('.d085-order-steps').evaluate(n=>getComputedStyle(n).columnGap),'8px');
       const boxes=await page.locator('.d085-order-item .game-icon').evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width}}));
       assert.ok(boxes.every(box=>box.w===44));
       for(let i=1;i<boxes.length;i++)if(boxes[i].y===boxes[i-1].y)assert.ok(Math.abs(boxes[i].x-boxes[i-1].x-boxes[i-1].w-8)<1,'actual icon gap');
       for(const step of await page.locator('.d085-order-steps>li').all())assert.ok(await step.evaluate(n=>{
         const number=n.querySelector('.d085-order-number').getBoundingClientRect(),icon=n.querySelector('.game-icon').getBoundingClientRect();
         return Math.abs(number.x+number.width/2-icon.x-icon.width/2)<1;
       }),'number centered over its own item');
     }
   }
   if(check116) {
     assert.deepEqual(await page.locator('.d085-order-number').allTextContents(),['1','2','3','4','5','6']);
     assert.equal(await page.locator('.d085-order-steps>li[data-core="true"]').count(),3);
     assert.equal(await page.locator('.d085-core-caption').textContent(),'Core');
     assert.equal(await page.locator('.d085-order-steps').evaluate(n=>getComputedStyle(n,'::before').borderTopColor),'rgba(245, 179, 1, 0.32)');
     const steps=page.locator('.d085-order-steps>li'),boxes=await steps.evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width}}));
     assert.ok(boxes[2].x>boxes[0].x,'distributed core');
     const columns=await page.locator('.d085-order-steps').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length);
     assert.equal(columns,6);
     assert.equal(boxes[3].y===boxes[0].y,columns===6);
     assert.ok((await page.locator('.d085-path-arrow').first().textContent()).includes('›'));
     for(const button of await page.locator('.d085-order-item').all()) {
       const id=await button.getAttribute('data-item-id');
       assert.equal(await button.locator('.d085-order-name').textContent(),names[id] || 'Item '+id);
       assert.equal(await button.locator('.d085-order-name').evaluate(n=>getComputedStyle(n).webkitLineClamp),'2');
       assert.ok(await button.locator('.d085-order-name').evaluate(n=>n.getBoundingClientRect().height<=28));
       if(Number.isFinite(details[id]?.cost))assert.equal(await button.locator('.d085-order-price').textContent(),details[id].cost.toLocaleString('pt-BR')+' g');
       else assert.equal(await button.locator('.d085-order-price').count(),0);
     }
     assert.equal(await page.locator('.d085-build-summary>div').count(),3);
     assert.equal(await page.locator('.d085-build-summary').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),1);
     assert.equal(await page.locator('.d085-build-summary>div').nth(1).locator('strong').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
     assert.equal(await page.locator('.d085-build-summary>div').nth(2).locator('strong').evaluate(n=>getComputedStyle(n).color),'rgb(250, 140, 150)');
   }
   assert.equal(await page.locator('.d085-variant-preview-list').count(),0);
   assert.equal(await page.getByText('Build completa',{exact:true}).count(),0);
   for(const label of ['Núcleo','Botas','Fechamento / Complemento'])assert.equal(await page.locator('#equipment h5').filter({hasText:new RegExp('^'+label+'$')}).filter({visible:true}).count(),0);
   assert.equal(await page.locator('.preparation-hero-tags').count(),1);
   assert.equal(await page.locator('.preparation-hero-spike').count(),0);
   assert.ok((await page.locator('.d085-build-summary').textContent()).includes('Pico de poder'));
   assert.equal(await page.locator('.d085-order-item .game-icon').first().evaluate(n=>n.getBoundingClientRect().width),44);
   assert.equal(await page.locator('.d085-modular-opening .game-icon').first().evaluate(n=>n.getBoundingClientRect().width),32);
   assert.equal(await page.locator('.d085-decisive-build details').count(),0);
   assert.doesNotMatch(await page.locator('.d085-decisive-build').textContent(),/Rota [234]|Ver alternativas|Sugestão editorial|Calçados Mágicos/);
   const before=await page.evaluate(()=>JSON.stringify(activeView.aiPreparation));
   const item=page.locator('.d085-order-item').first();await item.click();
   assert.ok(await page.locator('.d085-route-detail').isVisible());
   const itemId=await item.getAttribute('data-item-id');
   if(Number.isFinite(details[itemId]?.cost))assert.ok((await page.locator('.d085-item-cost').textContent()).includes(details[itemId].cost.toLocaleString('pt-BR')));
   assert.ok((await page.locator('.d085-item-quick-note p').textContent()).length<=180);
   const extras=page.locator('.d085-decisive-build .d085-flexible-choice');
   if(await extras.count()) {
     assert.equal(await extras.first().locator('.game-icon').evaluate(n=>n.getBoundingClientRect().width),34);
     for(const card of await extras.all()) {
       assert.ok((await card.locator('.d085-situational-info>strong').textContent()).trim());
       assert.ok((await card.locator('.situational-when-tags').textContent()).trim());
     }
     await extras.first().focus();await page.keyboard.press('Enter');
     assert.equal(await extras.first().getAttribute('aria-pressed'),'true');
   }
   assert.equal(await page.evaluate(()=>JSON.stringify(activeView.aiPreparation)),before,'Item consultation preserves primary recommendation and guide');
   assert.ok((await page.locator('.d085-build-summary').textContent()).includes('Cuidado principal'));
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+width+' '+builds[index].id);
 }
 if(check116) {
   await page.locator('#equipment').evaluate(n=>n.style.width='280px');
   assert.equal(await page.locator('.d085-order-steps').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),3);
   assert.equal(await page.locator('.d085-build-summary').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),1);
   assert.ok(await page.locator('.d085-modular-items').evaluate(n=>n.scrollWidth<=n.clientWidth+1),'narrow actual build column');
   await page.locator('#equipment').evaluate(n=>n.style.width='');
 }
 if(check119) {
   const index=builds.findIndex(row=>row.champion_id===105);
   await page.evaluate(index=>{
     window.explicitBuild=builds[index];window.explicitOriginal=explicitBuild.purchase_order;
     renderVariant(index);
     const boot=activeView.aiPreparation.slots[0],items=activeView.aiPreparation.slots.filter(id=>id && id!==boot);
     explicitBuild.purchase_order=[items[0],items[1],boot,...items.slice(2)];renderVariant(index);
   },index);
   assert.deepEqual(await page.locator('.d085-path-recipe').evaluateAll(nodes=>nodes.map(n=>Number(n.dataset.finalItem))),await page.evaluate(()=>explicitBuild.purchase_order));
   await page.evaluate(()=>{
     const boot=activeView.aiPreparation.slots[0];explicitBuild.purchase_order=[boot,...explicitBuild.purchase_order.filter(id=>id!==boot)];renderVariant(activeVariantIndex);
   });
   assert.equal(await page.locator('.d085-path-recipe').first().getAttribute('data-final-item'),await page.evaluate(()=>String(activeView.aiPreparation.slots[0])));
   await page.evaluate(()=>{explicitBuild.purchase_order=explicitOriginal;renderVariant(activeVariantIndex)});
   assert.deepEqual(await page.evaluate(()=>championPurchaseDisplayIds({items:{boots:[1001]},purchase_order:[]},
     {slots:[1001,3071,6692,6333,3026,3814],order:[3071,6692,1001,6333,3026,3814]})),[3071,6692,1001,6333,3026,3814]);
   assert.ok(await page.evaluate(()=>{
     const build={items:{boots:[1001]},purchase_order:[]},selection={slots:[1001,3071,6692,6333,3026,3876],displayOrder:[3071,6692,6333,1001,3026,3876]};
     const before=JSON.stringify([build,selection]),result=championPurchaseDisplayIds(build,selection);
     return JSON.stringify(result)===JSON.stringify([3071,1001,6692,6333,3026,3876]) && JSON.stringify([build,selection])===before;
   }),'fallback is pure and preserves the support mission slot');
   if(width===1440){
     await page.setViewportSize({width:960,height:1000});
     assert.equal(await page.locator('.d085-variant-panel').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),1);
     await page.setViewportSize({width:961,height:1000});
     assert.equal(await page.locator('.d085-modular-runes').evaluate(n=>n.getBoundingClientRect().width),330);
     assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
     await page.setViewportSize({width,height:1000});
   }
 }
 if(check117) {
   assert.ok(await page.locator('.d085-rune-trees').isVisible());
   await page.locator('.d085-rune-option').first().click();
   assert.ok((await page.locator('.d085-rune-description').textContent()).trim());
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'expanded full tree overflow');
   await page.evaluate(()=>{
     window.recipeId=Number(document.querySelector('.d085-order-item').dataset.itemId);
     window.recipeOriginal=quickBuildCatalog.equipment.get(recipeId);
     quickBuildCatalog.equipment.set(recipeId,{...recipeOriginal,from:['1036','1036',0,-1,'invalid',recipeId]});
     renderVariant(activeVariantIndex);
   });
   assert.equal(await page.locator('.d085-path-component').count(),2,'repeat components preserved; invalid/self IDs rejected');
   assert.equal(await page.locator('.d085-path-component .game-icon').first().evaluate(n=>n.getBoundingClientRect().width),32);
   for(const component of await page.locator('.d085-path-component').all())assert.equal(await component.locator('.d085-order-price').textContent(),details['1036'].cost.toLocaleString('pt-BR')+' g');
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'priced recipe page overflow');
   assert.ok(await page.locator('.d085-build-path').evaluate(n=>n.scrollWidth<=n.clientWidth+1),'priced recipe card overflow');
   assert.equal(await page.locator('.d085-path-final .game-icon').first().evaluate(n=>n.getBoundingClientRect().width),42);
   const recipeState=await page.evaluate(()=>JSON.stringify(activeView.aiPreparation));
   await page.locator('.d085-path-component').first().click();
   assert.ok(await page.locator('.d085-build-path .d085-item-quick-note').isVisible());
   assert.equal(await page.evaluate(()=>JSON.stringify(activeView.aiPreparation)),recipeState);
   await page.evaluate(()=>{quickBuildCatalog.equipment.set(recipeId,recipeOriginal);renderVariant(activeVariantIndex)});
   assert.equal(await page.locator('.d085-path-component').count(),0);
   const beforeVariant=await page.evaluate(()=>activeVariantIndex);
   const tabs=page.locator('.preparation-variant-options>button');
   for(let i=0;i<await tabs.count();i++)if(await tabs.nth(i).getAttribute('aria-pressed')==='false'){await tabs.nth(i).click();break;}
   assert.notEqual(await page.evaluate(()=>activeVariantIndex),beforeVariant);
   assert.equal(await page.locator('.d085-rune-option[data-selected="true"]').count(),9);
   assert.equal(await page.locator('.d085-order-steps>li').count(),6);
   assert.equal(await page.locator('.d085-full-rune-tree').count(),0);
 }
 // A failed versioned Phase Rush asset must recover via the existing local perk route.
 await page.evaluate(()=>{const icon=gameIcon('/assets/game/champion-card/perk/8230?v=16.22.1','Ímpeto do Incursor','rune-test');document.getElementById('hero').append(icon)});
 await page.waitForFunction(()=>document.querySelector('.rune-test img')?.getAttribute('src')==='/assets/game/perk/8230.png' && document.querySelector('.rune-test .game-icon-fallback').hidden);
 assert.equal(await page.locator('.rune-test img').isVisible(),true);
 // Special-kit rules still guard generic orders, but no editorial rule block belongs in the Hero.
 assert.equal(await page.evaluate(()=>{
   const card=cards[121],header=element('div');
   if(!card.special)throw new Error('Kha Zix special fixture missing');
   renderChampionCardSkills(card,null,header);
   return header.textContent.includes('Regra do campeão') || header.textContent.includes(card.special);
 }),false);
 const ai=page.locator('details.d085-quick-export');assert.equal(await ai.evaluate(n=>n.open),false);
 assert.equal(await page.locator('#preparation-quick-build').evaluate(n=>getComputedStyle(n).borderWidth),'0px');
 assert.equal(await ai.evaluate(n=>getComputedStyle(n).borderLeftWidth),'0px');
 assert.equal(await ai.evaluate(n=>getComputedStyle(n).borderRightWidth),'0px');
 assert.equal(await ai.evaluate(n=>getComputedStyle(n).borderBottomWidth),'0px');
 assert.equal(await ai.evaluate(n=>getComputedStyle(n).borderTopWidth),'1px');
 assert.equal(await ai.evaluate(n=>getComputedStyle(n).backgroundColor),'rgba(0, 0, 0, 0)');
 const closedHeight=(await ai.boundingBox()).height;
 assert.ok(closedHeight<50,'one compact footer row: '+closedHeight+' / '+await ai.evaluate(n=>getComputedStyle(n).lineHeight));
 await ai.locator('summary').first().click();await ai.locator('textarea').first().fill('Plano inicial');
 await ai.locator('summary').first().click();await ai.locator('summary').first().click();assert.equal(await ai.locator('textarea').first().inputValue(),'Plano inicial');
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'expanded context has no overflow');
 assert.deepEqual(await page.evaluate(()=>[tier({}),tier({tier:'—'}),tier({tier:'S+'})]),[null,null,'S+']);
 assert.equal(await page.evaluate(()=>grade(entry({count:2,wins:2,kda_count:2,average_kda:[9,0,3]})).label),'—');
 assert.equal(await page.evaluate(()=>grade(entry({count:4,wins:4,kda_count:4,average_kda:[9,0,3]})).provisional),true);
 assert.equal(await page.evaluate(()=>grade(entry({count:27,wins:18,kda_count:27,average_kda:[5,3,7]})).score),await page.evaluate(()=>grade({count:27,wins:18,kills:135,deaths:81,assists:189}).score));
 assert.equal(await page.evaluate(()=>grade(entry({count:27,wins:18,kda_count:10,average_kda:[5,3,7]})).score),null);
 assert.deepEqual(errors,[]);await page.close();
}console.log(check121 ? 'PASS D08.5.121: runes-only left column, equal-height items/situationals/profile right trio, single-column situationals, full-width path below, nine variants, notes and boot orders preserved in 1440/800/480 without overflow.' : check120 ? 'PASS D08.5.120 regression: compact 44px items/8px gaps/centered numbers, full-width path, boot fallback and explicit orders preserved in 1440/800/480.' : check119 ? 'PASS D08.5.119 regression: Fizz/Jhin/Lee Sin nine variants, 330px runes, fallback boots second, explicit/reviewed positions preserved and responsive layout without overflow.' : check117 ? 'PASS D08.5.118 regression: open complete rune tree, preserved Core/opening, priced components/finals, repeated recipes, unchanged guide, variant switch and 1440/800/480 without overflow.' : 'PASS Champions detail regression: names/prices/Core retained, profile/rune fallback, labeled situationals, unchanged guide, collapsed AI and responsive 1440/800/480.');
}finally{await browser.close()}})().catch(error=>{console.error(error);process.exitCode=1});
