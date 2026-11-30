'use strict';
const fs=require('node:fs'),path=require('node:path'),Module=require('node:module');
let source=fs.readFileSync(path.join(__dirname,'test_draft_d085105.cjs'),'utf8');
const marker="  await page.locator('#draft-enemies .draft-pick').first().click();";
const checks=String.raw`
  const own=page.locator('#draft-allies .draft-slot').first(),line=own.locator('.draft-name-line');
  assert.equal(await line.locator(':scope > .draft-self').innerText(),'Você');
  assert.equal(await line.evaluate(n=>getComputedStyle(n).gap),'6px'); // flex items blockify inline-flex in computed style
  const nameBox=await line.locator('.draft-name').boundingBox(),selfBox=await line.locator('.draft-self').boundingBox();
  assert.ok(Math.abs(selfBox.x-nameBox.x-nameBox.width-6)<1,'You immediately follows actual name width '+width);
  assert.ok(selfBox.y<nameBox.y+nameBox.height&&nameBox.y<selfBox.y+selfBox.height);
  const tags=await own.locator('.draft-row-tags').boundingBox(),button=await own.locator('.draft-pick').boundingBox();
  assert.ok(tags.x>=selfBox.x+selfBox.width,'personal badge stays before right metadata');
  assert.ok(Math.abs(button.x+button.width-tags.x-tags.width-(width<=540?6:8))<2,'metadata stays aligned at the right edge');
  assert.equal(await page.locator('#draft-panel .tab-group-icon').count(),0,'Demo never imports real friends');
  await page.evaluate(()=>{
   globalThis.d111Saved=structuredClone(state);state.app.mode='live';draftDemoScene=null;draftProfilePick=null;
   state.client_session={available:true,fresh:true,phase:'ChampSelect',queue_id:420,party_size:3,draft:{allies:[{champion_id:58,role:'TOP',self:true},{champion_id:64,role:'JUNGLE'}],enemies:[{champion_id:24,role:'TOP'}]}};
   state.friend_highlights={available:false,fresh:false,players:[]};renderDraft();
  });
  const friendRow=page.locator('#draft-allies .draft-slot').nth(1),badge=friendRow.locator('.tab-group-icon');
  assert.equal(await badge.count(),0,'party size alone cannot identify a member');
  await page.evaluate(()=>{
   globalThis.friendProof={team:'ally',self:false,friend:true,champion:'Lee Sin',champion_id:64};
   state.friend_highlights={available:true,fresh:true,players:[friendProof,{...friendProof,team:'enemy',champion:'Jax',champion_id:24},{team:'ally',self:true,friend:true,champion:'Renekton',champion_id:58}]};renderDraft();
  });
  assert.equal(await badge.count(),1,'current individual confirmation paints otherwise unchanged row');
  assert.equal(await page.locator('#draft-enemies .tab-group-icon,#draft-allies .is-self .tab-group-icon').count(),0);
  assert.equal(await badge.locator('use').getAttribute('href'),'#i-people','exact existing TAB glyph');
  assert.equal(await badge.locator('svg').count(),1);
  assert.equal(await badge.evaluate(n=>getComputedStyle(n).width),'15px');assert.equal(await badge.evaluate(n=>getComputedStyle(n).color),'rgb(41, 211, 255)');
  assert.equal(await badge.getAttribute('title'),'Amigo confirmado pelo cliente');assert.match(await badge.getAttribute('aria-label'),/lobby não informada/);
  const friendName=await friendRow.locator('.draft-name').boundingBox(),friendBadge=await badge.boundingBox();assert.ok(Math.abs(friendBadge.x-friendName.x-friendName.width-6)<1);
  assert.doesNotMatch(await friendRow.getAttribute('class'),/is-locking/,'friend confirmation does not pretend a champion lock');
  await page.evaluate(()=>{globalThis.unchangedFriendNode=$('draft-allies').children[1];renderDraft()});
  assert.equal(await friendRow.evaluate(n=>n===unchangedFriendNode),true,'stable confirmation does not rebuild row');
  for(const invalid of ['stale','unavailable','wrong-id','no-id','wrong-name','ambiguous','enemy-only','not-friend','provisional','duplicate-champion','stale-client']){
   await page.evaluate(kind=>{
    state.client_session.fresh=true;state.client_session.draft.allies=[{champion_id:58,role:'TOP',self:true},{champion_id:64,role:'JUNGLE'}];
    state.friend_highlights={available:true,fresh:true,players:[{...friendProof}]};
    if(kind==='stale')state.friend_highlights.fresh=false;
    if(kind==='unavailable')state.friend_highlights.available=false;
    if(kind==='wrong-id')state.friend_highlights.players[0].champion_id=999;
    if(kind==='no-id')delete state.friend_highlights.players[0].champion_id;
    if(kind==='wrong-name')state.friend_highlights.players[0].champion='Ahri';
    if(kind==='ambiguous')state.friend_highlights.players.push({...friendProof});
    if(kind==='enemy-only')state.friend_highlights.players[0].team='enemy';
    if(kind==='not-friend')state.friend_highlights.players[0].friend=false;
    if(kind==='provisional')state.client_session.draft.allies[1].provisional=true;
    if(kind==='duplicate-champion')state.client_session.draft.allies.push({champion_id:64,role:'TOP'});
    if(kind==='stale-client')state.client_session.fresh=false;
    renderDraft();
   },invalid);
   assert.equal(await page.locator('#draft-panel .tab-group-icon').count(),0,'no inferred friendship: '+invalid);
  }
  await page.evaluate(()=>{
   state=d111Saved;calls.length=0;pending.length=0;draftProfilePick=null;draftProfileKey='';draftDemoScene='matchup';renderDraft();
  });
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'page overflow '+width);
  for(const row of await page.locator('#draft-teams .draft-slot').all())assert.ok(await row.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'row overflow '+width);
`;
if(!source.includes(marker))throw new Error('D105 fixture insertion point missing');
source=source.replace(marker,checks+'\n'+marker).replace('PASS D08.5.105:','PASS D08.5.111: You badge adjacent by 6px, right metadata alignment, shared 15px people SVG, conservative current/individual friend matching and stale/ambiguous/Demo rejection in 1440/800/480 without overflow; D105 preserved:');
const test=new Module(__filename,module);test.filename=__filename;test.paths=module.paths;test._compile(source,__filename);
