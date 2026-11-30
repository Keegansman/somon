'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const {execFileSync}=require('node:child_process');
const src=fs.readFileSync('web/app.js','utf8'),profiles=JSON.parse(fs.readFileSync('web/champion-profiles.json','utf8'));
const cut=(a,b)=>{const x=src.indexOf(a),y=src.indexOf(b,x);assert(x>=0&&y>x,a);return src.slice(x,y)};
const ctx=vm.createContext({tabChampionProfile:p=>profiles.champions[p?.champion_id],quickItemName:id=>'Item '+id});
vm.runInContext(cut('  function draftComposition(', '  function renderDraftComposition(')+
 cut('  const SITUATIONAL_ITEM_CATEGORIES', '  function plannedQuickSlots(')+
 'globalThis.tags=situationalItemTags;globalThis.needs=situationalEnemyNeeds;globalThis.mark=markSituationalRecommendation;',ctx);
const picks=ids=>ids.map(champion_id=>({champion_id})),keys=ids=>Array.from(ctx.needs(picks(ids)),row=>row.key);
assert.deepEqual(Array.from(ctx.tags(3075),row=>row.key),['ad','heal']);
for(const [id,key] of [[6333,'ad'],[3156,'ap'],[3053,'burst'],[3033,'heal'],[3071,'tank'],[3111,'cc']])assert(ctx.tags(id).some(row=>row.key===key));
for(const [id,key] of [[2520,'shield'],[6695,'shield'],[6610,'sustain'],[3161,'sustain'],[3072,'sustain'],[3074,'sustain'],
 [6698,'clear'],[6676,'clear'],[3142,'clear'],[6699,'slow'],[6694,'slow'],[3116,'slow'],[3033,'tank']])assert(ctx.tags(id).some(row=>row.key===key));
ctx.quickItemName=id=>id===999998 ? 'Oportunidade' : 'Item '+id;
assert(ctx.tags(999998).some(row=>row.key==='clear'),'future catalog name without fabricating an item ID');
assert.equal(ctx.tags(3036).find(row=>row.key==='tank').label,'Anti-tanque / Penetração');
assert.equal(ctx.tags(999999).length,0);
assert(keys([86,122,202,51,23]).includes('ad'));assert(keys([86,122,202,51,23]).includes('aa'));
assert(keys([103,1,61,134,45]).includes('ap'));
assert(keys([54,89,12,99,222]).includes('tank'));assert(keys([54,89,12,99,222]).includes('cc'));
assert.equal(ctx.needs([]).length,0);assert.equal(ctx.needs([{champion_id:86,provisional:true},{champion_id:999999}]).length,0);
assert(!keys([86,122,202,51,23]).includes('heal'));assert(!keys([86,122,202,51,23]).includes('burst'));
const marker=(id,needs)=>{const node={dataset:{},title:'Nome do item',setAttribute(key,value){this[key]=value}};ctx.mark(node,id,needs);return node};
assert.equal(marker(3143,ctx.needs(picks([86,122,202,51,23]))).dataset.situationalRecommended,'true');
assert.equal(marker(3156,ctx.needs(picks([86,122,202,51,23]))).dataset.situationalRecommended,undefined);
assert.match(marker(3110,ctx.needs(picks([86,122,202,51,23]))).title,/Recomendado vs time inimigo:.*AA Alto/);
assert.equal(marker(6673,ctx.needs(picks([86,122,202,51,23]))).dataset.situationalRecommended,undefined);

function runHarness(file,markerText,checks){
 let text=fs.readFileSync(path.join(__dirname,file),'utf8');assert(text.includes(markerText));
 text=text.replace(markerText,checks+'\n'+markerText);
 const runner=`const Module=require('node:module'),fs=require('node:fs');const m=new Module(${JSON.stringify(path.join(__dirname,file))},module);m.filename=${JSON.stringify(path.join(__dirname,file))};m.paths=Module._nodeModulePaths(${JSON.stringify(__dirname)});m._compile(fs.readFileSync(0,'utf8'),m.filename);`;
 const output=execFileSync(process.execPath,['-e',runner],{input:text,encoding:'utf8',timeout:180000,maxBuffer:1024*1024});
 console.log(output.trim());
}
runHarness('test_draft_d085105.cjs',"  await page.locator('#draft-enemies .draft-pick').first().click();",String.raw`
  await page.evaluate(()=>{
    const panel=$('draft-quick-build'),view=quickBuildViews.get(panel),build=quickBuildOptions(view.subject,view).build;
    window.situationSaved={subject:view.subject,build,extras:build.items.situational};
    build.items.situational=[3143,3156,3071,3111,6673,3165];
    renderDraftQuickPreparation(panel,view.subject,[86,122,202,51,23].map(champion_id=>({champion_id})));
  });
  const rec=id=>page.locator('#draft-quick-build [data-situational-item="'+id+'"]');
  assert.equal(await rec(3143).getAttribute('data-situational-recommended'),'true');
  assert.equal(await rec(3143).evaluate(n=>getComputedStyle(n).overflow),'visible');
  assert.ok((await rec(3143).evaluate(n=>getComputedStyle(n,'::after').content)).includes('✓'));
  assert.match(await rec(3143).getAttribute('title'),/Recomendado vs time inimigo:.*AA Alto/);
  assert.equal(await rec(3156).getAttribute('data-situational-recommended'),null);
  assert.equal(await rec(6673).getAttribute('data-situational-recommended'),null);
  assert.equal(await rec(3165).getAttribute('data-situational-recommended'),null);
  await page.evaluate(()=>renderDraftQuickPreparation($('draft-quick-build'),situationSaved.subject,[103,1,61,134,45].map(champion_id=>({champion_id}))));
  assert.equal(await rec(3156).getAttribute('data-situational-recommended'),'true');
  assert.equal(await rec(3143).getAttribute('data-situational-recommended'),null);
  await page.evaluate(()=>renderDraftQuickPreparation($('draft-quick-build'),situationSaved.subject,[54,89,12,99,222].map(champion_id=>({champion_id}))));
  assert.equal(await rec(3071).getAttribute('data-situational-recommended'),'true');
  assert.equal(await rec(3111).getAttribute('data-situational-recommended'),'true');
  await page.evaluate(()=>renderDraftQuickPreparation($('draft-quick-build'),situationSaved.subject,[{champion_id:86,provisional:true}]));
  assert.equal(await page.locator('#draft-quick-build [data-situational-recommended]').count(),0);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.evaluate(()=>{situationSaved.build.items.situational=situationSaved.extras;renderDraft()});
`);
runHarness('test_live_item_duel_d08595.cjs',"  const headings=page.locator('#tab-rosters .d07-team-heading');",String.raw`
  await page.addScriptTag({content:cut('  function draftComposition(', '  function renderDraftComposition(')});
  await page.evaluate(data=>{
    window.previousSituationProfiles=tabChampionProfiles;tabChampionProfiles=validatedChampionProfiles(data);
    window.situationGuide=JSON.stringify(state.purchase_guide);
    window.situationBuild={name:'Principal de prova',variantId:'fixture',planned:[{id:3071,name:'Cutelo Negro'}],
      extras:[3143,3156,3071,3111,6673,3165].map(id=>({id,name:quickItemName(id)}))};
    d07RenderTabBuild(players.ally[0],situationBuild,[86,122,202,51,23].map(champion_id=>({champion_id})));
  },JSON.parse(fs.readFileSync('web/champion-profiles.json','utf8')));
  const liveRec=id=>page.locator('#tab-build .live-build-extras [data-situational-item="'+id+'"]');
  assert.equal(await liveRec(3143).getAttribute('data-situational-recommended'),'true');
  assert.equal(await liveRec(3156).getAttribute('data-situational-recommended'),null);
  assert.equal(await liveRec(6673).getAttribute('data-situational-recommended'),null);
  await page.evaluate(()=>d07RenderTabBuild(players.ally[0],situationBuild,[103,1,61,134,45].map(champion_id=>({champion_id}))));
  assert.equal(await liveRec(3156).getAttribute('data-situational-recommended'),'true');
  assert.equal(await liveRec(3143).getAttribute('data-situational-recommended'),null);
  await page.evaluate(()=>d07RenderTabBuild(players.ally[0],situationBuild,[54,89,12,99,222].map(champion_id=>({champion_id}))));
  assert.equal(await liveRec(3071).getAttribute('data-situational-recommended'),'true');
  assert.equal(await liveRec(3111).getAttribute('data-situational-recommended'),'true');
  await liveRec(3111).click();assert.ok((await page.locator('#live-item-note').textContent()).trim());
  assert.equal(await page.evaluate(()=>JSON.stringify(state.purchase_guide)),await page.evaluate(()=>situationGuide));
  await page.evaluate(()=>d07RenderTabBuild(players.ally[0],situationBuild,[]));
  assert.equal(await page.locator('#tab-build [data-situational-recommended]').count(),0);
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  await page.evaluate(integration=>{
    window.situationCatalog=quickBuildCatalog;
    const original=integration.extra_rows.find(row=>row.champion_id===103 && row.role==='MID');
    const row={...original,items:{...original.items,situational:[3143,3156,3111]}};
    quickBuildCatalog={patch:integration.patch,revision:'situational-fixture',byChampion:indexQuickBuilds([row]),item_names:integration.names,equipment:new Map()};
    window.situationPlayer={champion_id:103,champion:'Ahri',role:'MID'};
    renderTabInstantBuild(situationPlayer,'RIFT',[86,122,202,51,23].map(champion_id=>({champion_id})));
  },integration);
  assert.equal(await page.locator('#tab-instant-build [data-situational-item="3143"]').getAttribute('data-situational-recommended'),'true');
  assert.equal(await page.locator('#tab-instant-build [data-situational-item="3156"]').getAttribute('data-situational-recommended'),null);
  await page.evaluate(()=>renderTabInstantBuild(situationPlayer,'RIFT',[103,1,61,134,45].map(champion_id=>({champion_id}))));
  assert.equal(await page.locator('#tab-instant-build [data-situational-item="3156"]').getAttribute('data-situational-recommended'),'true');
  assert.equal(await page.locator('#tab-instant-build [data-situational-item="3143"]').getAttribute('data-situational-recommended'),null);
  assert.equal(await page.evaluate(()=>JSON.stringify(state.purchase_guide)),await page.evaluate(()=>situationGuide));
  await page.evaluate(()=>{quickBuildCatalog=situationCatalog;renderTabInstantBuild(null,'RIFT')});
  await page.evaluate(()=>{tabChampionProfiles=previousSituationProfiles;d07BuildKey='';renderSmartTab()});
`);
console.log('PASS D08.5.115: category/multi-tag/unknown item rules, kit-only AD/AP/tank/CC/AA signals, Draft and live rendered highlights, stale-state clearing, no automatic build mutation and 1440/800/480.');
