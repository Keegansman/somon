'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
let source=fs.readFileSync(path.join(__dirname,'test_draft_d085105.cjs'),'utf8');
const faceMarker="  assert.equal(await page.locator('.draft-portrait').first().evaluate(n=>getComputedStyle(n).width),'40px');";
const faces=String.raw`
  const recommendationFaces=page.locator('.draft-recommendation .draft-choice-portrait');
  assert.equal(await recommendationFaces.count(),3);
  for(const face of await recommendationFaces.all()){
   assert.deepEqual(await face.evaluate(n=>{const s=getComputedStyle(n);return [s.width,s.height,s.borderRadius]}),['42px','42px','6px']);
   const outer=await face.evaluate(n=>{const f=n.getBoundingClientRect(),b=n.parentElement.getBoundingClientRect();return f.left>=b.left&&f.right<=b.right&&f.top>=b.top&&f.bottom<=b.bottom});assert.ok(outer,'portrait stays inside uniform card '+width);
  }
  assert.equal(await page.locator('.draft-recommendation-name').first().evaluate(n=>getComputedStyle(n).fontSize),'12px');
`;
const marker='  // Every demo scenario still renders five slots per side; exiting selection hides Draft.';
const checks=String.raw`
  const xrays=page.locator('.draft-xray');
  assert.equal(await xrays.count(),2);assert.equal(await page.locator('.draft-comp-metric,.draft-comp-pills').count(),0);
  for(const block of await xrays.all()){
   assert.ok(await block.locator('.draft-comp-tag').count()>=4);
   assert.doesNotMatch(await block.innerText(),/Linha de frente|Controle \(CC\)|Corpo a corpo|À distância/);
   assert.ok(await block.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'composition fits '+width);
  }
  assert.match(await xrays.first().innerText(),/Full AD.*Sem Tanque.*CC: Médio.*AA: Alto \(2\+\)/s);
  const blocks=await xrays.evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom}}));
  if(width===480)assert.ok(blocks[1].y>=blocks[0].bottom);else assert.ok(Math.abs(blocks[0].y-blocks[1].y)<1);
  await page.evaluate(()=>renderDraftComposition({allies:[89,64,103].map(champion_id=>({champion_id})),enemies:[202,51,89].map(champion_id=>({champion_id}))}));
  assert.deepEqual(await xrays.first().locator('.draft-comp-tag').allTextContents(),['✓ 2 Melee · 1 Ranged','✓ 1 Tanque','CC: Médio','AA: Baixo']);
  assert.equal(await xrays.first().locator('.draft-damage-bar').getAttribute('aria-label'),'AD 33% · AP 67%');
  await page.evaluate(()=>{
   globalThis.originalComp20=tabChampionProfiles.champions[20].comp;tabChampionProfiles.champions[20].comp=null;
   renderDraftComposition({allies:[202,51,20].map(champion_id=>({champion_id})),enemies:[{champion_id:24,provisional:true}]});
  });
  assert.equal(await xrays.first().locator('.is-danger').count(),0);
  assert.equal(await xrays.first().getByText(/Sem Tanque/).count(),0);
  assert.match(await xrays.first().innerText(),/2\/3 com perfil/);assert.match(await xrays.last().innerText(),/Aguardando picks/);
  assert.equal(await xrays.last().locator('.draft-comp-tag').count(),0);
  await page.evaluate(()=>{tabChampionProfiles.champions[20].comp=originalComp20;renderDraftComposition(state.client_session.draft)});
`;
if(!source.includes(marker)||!source.includes(faceMarker))throw new Error('D105 fixture insertion point missing');
source=source.replace(faceMarker,faceMarker+'\n'+faces).replace(marker,checks+'\n'+marker).replace('PASS D08.5.105:','PASS D08.5.108: 42px recommendation portraits, 12px names, updated compact composition tags for both teams, preserved damage/thresholds, partial/empty states and 1440/800/480 without overflow; D105 preserved:');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;test._compile(source,__filename);
