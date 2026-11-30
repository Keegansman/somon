'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
let source=fs.readFileSync(path.join(__dirname,'test_champion_profiles_d08599.cjs'),'utf8');
const marker="   for(const n of await panel.locator('.tab-profile-columns,.tab-profile-side,.tab-profile-spikes').all())";
const checks=String.raw`
   assert.equal(await panel.evaluate(n=>getComputedStyle(n).padding),'14px 16px');
   const header=panel.locator(':scope > .tab-profile-heading');assert.equal(await header.count(),1);
   assert.equal(await header.locator('h4').innerText(),'Plano de Confronto');
   const pace=header.locator('.tab-profile-pace');assert.equal(await pace.count(),1);
   assert.equal(await pace.getAttribute('title'),'Leitura por perfis dos campeões · sem estatísticas de confronto.');
   assert.match(await pace.getAttribute('aria-label'),/sem estatísticas/);assert.equal(await pace.getAttribute('tabindex'),'0');
   assert.doesNotMatch(await header.innerText(),/Leitura por perfis/);
   const bounds=await panel.boundingBox(),head=await header.boundingBox(),pill=await pace.boundingBox();
   assert.ok(head.x>=bounds.x+16&&head.x+head.width<=bounds.x+bounds.width-15,'header padding '+width);
   if(width>600){const title=await header.locator('h4').boundingBox();assert.ok(title.x+title.width<=pill.x);assert.ok(title.y<pill.y+pill.height&&pill.y<title.y+title.height,'single header row');}
   if(index!==0){
    const columns=panel.locator('.tab-profile-side');
    assert.deepEqual(await columns.evaluateAll(nodes=>nodes.map(n=>n.dataset.side)),['ally','enemy']);
    const ids=[[58,24],[64,234],[103,238],[202,51],[89,432]][index];
    for(let side=0;side<2;side++){
     const column=columns.nth(side),face=column.locator('.tab-profile-portrait');
     assert.equal(await face.evaluate(n=>getComputedStyle(n).width),'22px');assert.equal(await face.evaluate(n=>getComputedStyle(n).height),'22px');
     assert.match(await face.locator('img').getAttribute('src'),new RegExp('/champion/'+ids[side]+'[.]png'));
     assert.equal(await column.locator('h5').innerText(),side===0?'Seu jogo · '+pairs[index][0]:'Contra '+pairs[index][1]);
     const power=column.locator(':scope > footer.tab-profile-power');assert.equal(await power.count(),1);
     assert.equal(await power.locator('strong').innerText(),'Pico de poder');assert.equal(await power.locator('strong').evaluate(n=>getComputedStyle(n).color),'rgb(245, 179, 1)');
     assert.equal(await column.evaluate(n=>getComputedStyle(n).borderLeftColor),side===0?'rgb(41, 211, 255)':'rgb(250, 140, 150)');
     const c=await column.boundingBox(),p=await power.boundingBox();assert.ok(Math.abs(c.y+c.height-p.y-p.height-11)<2,'integrated footer at card base');
    }
    const left=await columns.first().boundingBox(),right=await columns.last().boundingBox();
    if(width>600){assert.ok(left.x+left.width<=right.x);assert.equal(left.y,right.y);assert.equal(left.height,right.height);}else assert.ok(right.y>=left.y+left.height,'stacked narrow cards');
    assert.equal(await panel.locator(':scope > .tab-profile-spikes,.tab-profile-plan > .tab-profile-spikes').count(),0,'no detached power pills');
    assert.equal(await panel.locator('.tab-plan-footer,.tab-profile-guides').count(),0,'redundant guide footer removed');
   }
`;
if(!source.includes(marker))throw new Error('D99 layout fixture insertion point missing');
source=source.replace(marker,checks+'\n'+marker).replace('PASS D08.5.99:','PASS D08.5.101: padded shared header, provenance tooltip, ally/enemy order, 22px portraits, integrated gold power footers, no redundant guide footer in 1440/800/480; D99 preserved:');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;test._compile(source,__filename);
