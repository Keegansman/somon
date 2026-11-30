'use strict';
const fs=require('node:fs'),Module=require('node:module'),path=require('node:path');
const source=fs.readFileSync(path.join(__dirname,'test_live_equipment_time_d08596.cjs'),'utf8');
const marker="  await page.getByRole('button',{name:'Ouro no tempo',exact:true}).click();";
const before=String.raw`
  const geometry=()=>page.locator('#tab-equipment,.d07-equipment-context,.d07-equipment-chart,#tab-rosters').evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {height:r.height,top:r.top+window.scrollY}}));
  const balanceGeometry=await geometry();
`;
const after=String.raw`
  const graphGeometry=await geometry();
  assert.deepEqual(graphGeometry,balanceGeometry,'switch keeps band, both panels and TAB document position identical at '+width);
  assert.equal(graphGeometry[1].height,graphGeometry[2].height,'equal panel heights at '+width);
  assert.ok(await page.locator('.d07-equipment-time svg').evaluate(n=>{const h=n.getBoundingClientRect().height;return h>=78&&h<=110}));
  for(const panel of await page.locator('#tab-equipment,.d07-equipment-context,.d07-equipment-chart,.d07-equipment-time').all())assert.equal(await panel.evaluate(n=>n.scrollWidth<=n.clientWidth&&n.scrollHeight<=n.clientHeight),true,'no equipment clipping at '+width);
  await page.getByRole('button',{name:'Balança',exact:true}).click();assert.deepEqual(await geometry(),balanceGeometry);
  await page.getByRole('button',{name:'Ouro no tempo',exact:true}).click();assert.deepEqual(await geometry(),balanceGeometry);
  for(const sample of [[],[[100,300]],[[0,-800],[300,1000]]]){
   await page.evaluate(points=>{d07OverviewKey='';d07TabEquipment({ally:players.ally,enemy:players.enemy},tabPanel.tab.equipment_prices,true,points,false)},sample);
   assert.deepEqual(await geometry(),balanceGeometry,'empty/single/multi-point keeps band geometry '+width);
   for(const panel of await page.locator('.d07-equipment-context,.d07-equipment-time').all())assert.equal(await panel.evaluate(n=>n.scrollHeight<=n.clientHeight+1),true,'empty/single/multi-point fits '+width);
  }
  await page.evaluate(()=>{d07OverviewKey='';d07TabEquipment({ally:players.ally,enemy:players.enemy},{},true,[],false)});
  assert.deepEqual(await geometry(),balanceGeometry,'missing-price notice does not expand band '+width);
  assert.equal(await page.locator('.d07-equipment-context').evaluate(n=>n.scrollHeight<=n.clientHeight),true,'missing-price notice fits');
  await page.evaluate(()=>{d07OverviewKey='';tick()});
`;
if(!source.includes(marker))throw new Error('D96 insertion point missing');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;
test._compile(source.replace(marker,before+marker+after).replace('PASS D08.5.96:','PASS D08.5.97: equal panel heights, compact 78–110px SVG and unchanged TAB position in 1440/800/480; D96 preserved:'),__filename);
