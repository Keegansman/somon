'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
let source=fs.readFileSync(path.join(__dirname,'test_live_cleanup_d085102.cjs'),'utf8');
const marker="   const coach=page.locator('.coach-panel');";
const checks=String.raw`
   assert.equal(await page.locator('.live-left-column > .coach-panel').count(),1);
   assert.equal(await page.locator('.coach-panel').evaluate(n=>n.previousElementSibling.id),'tab-rosters','Coach immediately follows both teams');
   assert.deepEqual(await page.locator('.live-action-column > section').evaluateAll(nodes=>nodes.map(n=>n.id)),['tab-own-purchase','tab-comparison','tab-plan']);
   assert.equal(await page.locator('.live-action-column .coach-panel,.live-action-column .session-bottom').count(),0,'right column only combat/build cards');
   assert.equal(await page.locator('#alert-feed,#coach-title,#finish-session').count(),3,'existing IDs stay unique');
   const tableBox=await page.locator('#tab-rosters').boundingBox(),enemyBox=await page.locator('#tab-rosters .d07-team-enemy').boundingBox(),coachBox=await page.locator('.coach-panel').boundingBox();
   assert.ok(Math.abs(coachBox.y-enemyBox.y-enemyBox.height-10)<2,'10px gap after enemy team '+width);
   assert.equal(coachBox.x,tableBox.x);assert.equal(coachBox.width,tableBox.width,'Coach fills table column');
   const columns=await page.locator('.live-left-column,.live-action-column').evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,right:r.right,y:r.y,bottom:r.bottom}}));
   if(width>960){assert.ok(columns[0].right<=columns[1].x,'desktop columns do not overlap');assert.equal(columns[0].y,columns[1].y);}
   else assert.ok(columns[1].y>=columns[0].bottom,'stacked column contains Coach before build');
   await page.locator('.coach-panel > summary').click();assert.equal(await page.locator('.coach-panel').evaluate(n=>n.open),false);
   assert.equal((await page.locator('.coach-panel').boundingBox()).width,tableBox.width,'collapsed card stays full column width');
   await page.locator('.coach-panel > summary').click();assert.equal(await page.locator('.coach-panel').evaluate(n=>n.open),true);
`;
if(!source.includes(marker))throw new Error('D102 fixture insertion point missing');
source=source.replace(marker,checks+'\n'+marker).replace('PASS D08.5.102:','PASS D08.5.104: Coach immediately below enemy team, unchanged full-width compact card, three combat cards at right and responsive stacking in 1440/800/480; D102 preserved:');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;test._compile(source,__filename);
