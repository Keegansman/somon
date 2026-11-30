'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
// Extend the real-DOM D105 fixture: network remains blocked, actual local catalog rows retained.
let source=fs.readFileSync(path.join(__dirname,'test_draft_d085105.cjs'),'utf8');
const marker="  await page.locator('#draft-enemies .draft-pick').first().click();";
const checks=String.raw`
  const prep=page.locator('#draft-quick-build');
  assert.equal(await page.locator('#draft-demo-controls #draft-demo-plan').count(),0,'duplicate top action removed');
  assert.equal(await page.getByRole('button',{name:'Plano de Confronto',exact:true}).count(),0);
  const plan=page.locator('#draft-plan-preview > details');
  assert.equal(await plan.count(),1);assert.equal(await plan.evaluate(n=>n.open),false);
  await plan.locator(':scope > summary').click();assert.equal(await plan.evaluate(n=>n.open),true);
  assert.match(await plan.innerText(),/Renekton|Jax/);await plan.locator(':scope > summary').click();
  assert.deepEqual(await prep.locator('[data-draft-variant]').allTextContents(),fixture.rows.map(row=>row.name),'exact real names, no fixed three-label array');
  for(let index=0;index<fixture.rows.length;index++){
   await prep.locator('[data-draft-variant]').nth(index).click();
   const row=fixture.rows[index];
   assert.equal(await prep.locator('.draft-prep-style').innerText(),row.style);
   assert.equal(await prep.locator('[aria-pressed="true"]').count(),1);
   assert.equal(await prep.locator('[aria-pressed="true"]').getAttribute('data-draft-variant'),row.id);
   assert.equal(await prep.locator('.draft-prep-step').count(),6);
   assert.deepEqual(await prep.locator('.draft-prep-step > small').allTextContents(),['1','2','3','4','5','6']);
   const actual=await prep.locator('.draft-prep-step img').evaluateAll(nodes=>nodes.map(n=>Number(n.getAttribute('src').match(/(\d+)[.]png$/)[1])));
   assert.deepEqual(actual,await page.evaluate(index=>tabVariantFinalSlots(fixture.rows[index],null).filter(Boolean),index));
   const extras=[...new Set([...row.items.complement,...row.items.situational])];
   assert.equal(await prep.locator('.draft-prep-extras .draft-prep-item').count(),extras.length);
   const runePage=await page.evaluate(()=>quickBuildViews.get($('draft-quick-build')).loadoutActions.runePage);
   assert.deepEqual(runePage.selectedPerkIds,row.runes);
   assert.equal(await page.evaluate(()=>calls.filter(x=>typeof x==='object').length),0,'browsing Demo variants never submits a purchase or rune operation');
   assert.equal(await prep.locator('.draft-prep-item').first().evaluate(n=>getComputedStyle(n).width),'32px');
   const selected=prep.locator('[data-draft-variant]').nth(index);assert.equal(await selected.evaluate(n=>n===document.activeElement),true);
  }
  const p15=JSON.parse(fs.readFileSync('offline-data/build-patches/champion-cards-p15.json','utf8'));
  await page.evaluate(card=>{cards[58]=card;renderDraft()}, {...p15.champions[58],id:58,patch:p15.patch});
  for(let index=0;index<fixture.rows.length;index++){
   await prep.locator('[data-draft-variant]').nth(index).click();
   const order=await page.evaluate(index=>{const row=fixture.rows[index],slots=tabVariantFinalSlots(row,cards[58]),route=tabVariantPurchaseRoute(row,cards[58]);return [...new Set([...(route?.purchase_order || []).filter(id=>slots.includes(id)),...slots.filter(Boolean)])].slice(0,6)},index);
   assert.deepEqual(await prep.locator('.draft-prep-step img').evaluateAll(nodes=>nodes.map(n=>Number(n.getAttribute('src').match(/(\d+)[.]png$/)[1]))),order,'actual P15 route/boots/completion for '+fixture.rows[index].name);
   const selectedPage=await page.evaluate(()=>quickBuildViews.get($('draft-quick-build')).loadoutActions.runePage);
   assert.deepEqual(selectedPage.selectedPerkIds,fixture.rows[index].runes);
  }
  await page.evaluate(()=>{quickBuildCatalog.byChampion=indexQuickBuilds(fixture.rows.slice(0,2));renderDraft()});
  assert.equal(await prep.locator('[data-draft-variant]').count(),2,'two variants also work');
  // Four+ variants, a long exact name, absent style and a foreign-role row: fixtures only.
  await page.evaluate(()=>{
   const extra={...fixture.rows[0],id:'contextual-test',name:'Contextual 4 — Uma referência longa para verificar a quebra organizada no painel',style:'',items:{...fixture.rows[0].items,situational:[]}};
   quickBuildCatalog.byChampion=indexQuickBuilds([...fixture.rows,extra,{...extra,id:'wrong-role',role:'MID'}]);renderDraft();
  });
  assert.equal(await prep.locator('[data-draft-variant]').count(),fixture.rows.length+1);
  assert.equal(await prep.getByRole('button',{name:'Contextual 4 — Uma referência longa para verificar a quebra organizada no painel',exact:true}).count(),1);
  await prep.locator('[data-draft-variant="contextual-test"]').click();
  assert.equal(await prep.locator('.draft-prep-style').count(),0,'no invented style when absent');
  assert.ok(await prep.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'four+ variants fit '+width);
  await page.evaluate(()=>{
   const aram=fixture.rows.slice(0,2).map((row,i)=>({...row,id:'aram-'+i,name:'ARAM — '+row.name,mode:'ARAM',role:'ARAM'}));
   quickBuildCatalog.byChampion=indexQuickBuilds([...fixture.rows,...aram]);
   renderDraftQuickPreparation($('draft-quick-build'),{id:58,name:'Renekton',mode:'ARAM',role:'ARAM',self:true,demo:true,session:'isolated-aram-test'});
  });
  assert.deepEqual(await prep.locator('[data-draft-variant]').allTextContents(),fixture.rows.slice(0,2).map(row=>'ARAM — '+row.name),'mode-specific options only');
  await prep.locator('[data-draft-variant]').nth(1).click();
  assert.equal(await page.evaluate(()=>quickBuildViews.get($('draft-quick-build')).loadoutActions.build.mode),'ARAM');
  await page.evaluate(()=>{quickBuildCatalog.byChampion=indexQuickBuilds(fixture.rows);preparationBuildVariants.clear();renderDraft()});
`;
if(!source.includes(marker))throw new Error('D105 fixture insertion point missing');
source=source.replace(marker,checks+'\n'+marker);
const realMarker="  assert.equal(await page.evaluate(()=>calls.find(x=>typeof x==='object').build),fixture.rows[0].id);";
const real=String.raw`
  const before=await page.evaluate(()=>calls.filter(x=>typeof x==='object').length);
  await prep.locator('[data-draft-variant]').nth(1).focus();await page.keyboard.press('Enter');
  assert.equal(await page.evaluate(()=>calls.filter(x=>typeof x==='object').length),before,'real browsing also requires explicit use button');
  assert.equal(await page.evaluate(()=>quickBuildViews.get($('draft-quick-build')).loadoutActions.build.id),fixture.rows[1].id);
  await page.getByRole('button',{name:'Usar em Durante a partida',exact:true}).click();
  assert.equal(await page.evaluate(()=>calls.filter(x=>typeof x==='object').at(-1).build),fixture.rows[1].id);
  assert.equal(await page.evaluate(()=>preparationBuildVariants.get(quickBuildContext(58,'RIFT','TOP',false))),fixture.rows[1].id);
  assert.equal(await prep.getByRole('button',{name:'Enviar runas ao LoL',exact:true}).isDisabled(),true);
  await page.evaluate(()=>{renderDraft();});
  assert.equal(await prep.locator('[aria-pressed="true"]').getAttribute('data-draft-variant'),fixture.rows[1].id,'poll preserves chosen variant');
`;
if(!source.includes(realMarker))throw new Error('Real-action insertion point missing');
source=source.replace(realMarker,realMarker+'\n'+real).replace('PASS D08.5.105:','PASS D08.5.106: 40px portraits, exact dynamic variants/styles, six ordered items/extras, selected rune/guide actions without automatic submission, one collapsed footer plan and keyboard/responsive checks; D105 preserved:');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;test._compile(source,__filename);
