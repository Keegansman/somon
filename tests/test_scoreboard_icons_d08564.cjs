'use strict';
// Real DOM + intercepted image responses only. No app/server/Riot/user storage.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const modal=html.slice(html.indexOf('<dialog id="home-match-modal"'),html.indexOf('</dialog>',html.indexOf('<dialog id="home-match-modal"'))+9);
const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aD1sAAAAASUVORK5CYII=','base64');
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{
  for(const width of [1440,800,480]){
   const page=await browser.newPage({viewport:{width,height:900}}),errors=[],requests=[];
   page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',async route=>{
    const url=new URL(route.request().url());requests.push(url.pathname+url.search);
    const retry=Number(url.searchParams.get('retry'));
    const item=url.pathname.match(/match-item\/([^/]+)\/(\d+)\.png/),spell=url.pathname.match(/match-spell\/([^/]+)\/(\d+)\.png/);
    let fail=false;
    if(item)fail=(item[2]==='1001'&&item[1]!=='current') || (item[2]==='3031'&&(item[1]!=='current'||retry<2)) || item[2]==='3006';
    if(spell)fail=spell[1]!=='current'||retry<1;
    if(url.pathname.includes('/perk/')||url.pathname.includes('/champion/'))fail=retry<1;
    if(!url.pathname.startsWith('/assets/game/'))return route.abort();
    await route.fulfill({status:fail?404:200,contentType:fail?'text/plain':'image/png',body:fail?'pending':png});
   });
   await page.setContent('<base href="http://fixture.test"><button id="trigger">Abrir partida</button><div id="home-match-list"></div>'+modal);
   await page.addStyleTag({content:css});
   await page.addScriptTag({content:`
    const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
    function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
    const gameAsset=url=>url,numeric=v=>typeof v==='number'?v:null;
    let state={champion_icons:{version:'26.22',available:true,ready:1,champions:[{id:103,name:'Ahri',key:'Ahri',icon:'/assets/game/champion/103.png'}]}};
    let homeMatchProfile='p',homeScoreboard=null,homeScoreboardSerial=0,riotAccounts={},homeQueueSelection='all',homeYearSelection='all',homeChampionHistoryRequest=null;
    const roleNames={MIDDLE:'Meio'};function selectedRiotProfile(){return {id:'p'}}function renderFrequentTeammates(){}function showView(){}
    let timerId=0,timers=[];const setTimeout=(fn,delay)=>{const task={id:++timerId,fn,delay,cancelled:false};timers.push(task);return task.id},clearTimeout=id=>{const task=timers.find(t=>t.id===id);if(task)task.cancelled=true};
    function api(){throw Error('Unexpected API call')}
    ${cut('  function championNameKey(', '  function renderOwnChampionPortrait(')}
    ${cut('  function gameIcon(', '  function purchaseOverlayControls(')}
    ${cut('  function homeMatchQueue(', '  function renderFrequentTeammates(')}
    ${cut('  function matchPlacementRank(', '  function refreshHomeDetails(')}
    const row={match_id:'BR1_1',champion:'Ahri',champion_id:103,result:'win',queue_id:420,patch:'26.22.1',created_at:'2026-11-19T12:00:00Z',duration:1910,kills:10,deaths:2,assists:0};
    const board={participants:Array.from({length:10},(_,i)=>({team:i<5?100:200,selected:i===0,name:'Player'+i+'#TEST',champion:'Ahri',champion_id:103,role:'MIDDLE',win:i<5,kills:i===1?5:i===2?2:i===4?null:10,deaths:i===2?3:i===3?0:2,assists:i===1?1:0,damage:1000*(i+1),lane_cs:100,jungle_cs:5,gold:13400,vision:8,spells:[4,12],rune:8010,item_slots:[1001,3031,3006,0,2003,null],trinket:3340}))};
    // Unknown kills prevent invented totals; the known enemy total remains displayed.
    let homeDetails={BR1_1:{scoreboard:board}};
    window.begin=()=>openHomeScoreboard(row,{trigger:$('trigger')});
    window.flush=()=>{const batch=timers.filter(t=>!t.cancelled);for(const t of batch){t.cancelled=true;t.fn()}};
    $('trigger').addEventListener('click',begin);
   `});
   await page.locator('#trigger').click();
   const items=page.locator('.scoreboard-player').first().locator('.scoreboard-items img');
   await page.waitForFunction(()=>timers.some(t=>!t.cancelled&&t.delay===1500));
   await page.waitForFunction(()=>[...document.querySelectorAll('.scoreboard-items img')].filter(n=>n.src.includes('/1001.png')).every(n=>n.naturalWidth>0));
   assert.equal(await items.first().getAttribute('src'),'/assets/game/match-item/current/1001.png');
   assert.equal(await items.nth(1).evaluate(n=>n.style.visibility),'hidden');
   await page.waitForFunction(()=>document.querySelectorAll('.scoreboard-items img[src*="/current/3006.png"]').length===10);
   await page.evaluate(()=>flush());
   await page.waitForFunction(()=>timers.some(t=>!t.cancelled&&t.delay===3500));
   await page.waitForFunction(()=>[...document.querySelectorAll('.scoreboard-spell img')].every(n=>n.naturalWidth>0));
   await page.evaluate(()=>flush());
   await page.waitForFunction(()=>[...document.querySelectorAll('.scoreboard-items img')].filter(n=>n.src.includes('/3031.png')).every(n=>n.naturalWidth>0));
   assert.match(await items.nth(1).getAttribute('src'),/current\/3031.png\?retry=2$/);
   assert.equal(await items.nth(1).evaluate(n=>!n.hidden&&n.style.visibility===''),true);
   await page.waitForFunction(()=>[...document.querySelectorAll('.scoreboard-spell img,.scoreboard-rune img,.champion-portrait img')].every(n=>n.naturalWidth>0&&!n.hidden&&n.style.visibility===''));
   await page.waitForFunction(()=>document.querySelector('.scoreboard-items img[src*="3006.png?retry=2"]').complete);
   assert.equal(await page.evaluate(()=>timers.filter(t=>!t.cancelled).length),0);
   assert.equal(await items.nth(2).evaluate(n=>n.style.visibility),'hidden');
   assert.equal(await page.locator('.scoreboard-player').first().locator('.is-empty').count(),1);
   assert.equal(await page.locator('.scoreboard-player').first().locator('.dv-final-slot').count(),7);
   const scores=page.locator('.scoreboard-score');
   assert.equal(await scores.nth(0).locator('small').evaluate(n=>getComputedStyle(n).color),'rgb(245, 179, 1)');
   assert.equal(await scores.nth(1).locator('small').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
   assert.equal(await scores.nth(2).evaluate(n=>n.className),'scoreboard-score');
   assert.match(await scores.nth(3).getAttribute('class'),/is-kda-gold/);
   assert.equal(await scores.nth(4).getAttribute('class'),'scoreboard-score');
   assert.equal(await page.locator('#home-match-kills .is-win').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
   assert.equal(await page.locator('#home-match-kills .is-loss').evaluate(n=>getComputedStyle(n).color),'rgb(250, 140, 150)');
   assert.equal(await page.locator('#home-match-meta').innerText(),'Solo/Duo · 31:50 · 19/11/2026');
   assert.equal(await page.locator('#home-match-portrait .champion-portrait').count(),1);
   assert.equal(await page.locator('.scoreboard-highlights').count(),10);
   assert.match(await page.locator('.scoreboard-highlights').last().getAttribute('title'),/Máquina de Dano.*Mestre do Farm.*Cofre Cheio/s);
   assert.equal(await page.locator('.scoreboard-assets-content').count(),1,'modal groups both teams');
   assert.equal(await page.locator('.scoreboard-rating').count(),10);
   assert.equal(await page.locator('.scoreboard-performance .hc-grade').count(),10);
   assert.equal(await page.locator('.scoreboard-performance .match-placement').count(),0,'unknown kills do not invent placement');
   assert.ok(await page.locator('.scoreboard-highlight').first().evaluate(n=>parseFloat(getComputedStyle(n).fontSize)===10.5));
   assert.match(await page.locator('.scoreboard-damage-track i').first().evaluate(n=>getComputedStyle(n).backgroundImage),/linear-gradient/);
   for(const selector of ['#home-match-modal','.scoreboard-table','.scoreboard-player'])for(const node of await page.locator(selector).all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   if(width>=800)assert.ok(await page.locator('.scoreboard-player').first().evaluate(n=>n.getBoundingClientRect().height<=45));
   const before=requests.length;await page.evaluate(()=>flush());assert.equal(requests.length,before);
   await page.evaluate(()=>{board.participants[4].kills=1;begin()});
   assert.equal(await page.locator('.scoreboard-performance .match-placement').count(),10);
   for(const rating of await page.locator('.scoreboard-rating').all()){
    const [a,b]=await rating.evaluate(n=>[...n.querySelectorAll('.hc-grade,.match-placement')].map(b=>({height:b.getBoundingClientRect().height,y:b.getBoundingClientRect().y})));
    assert.equal(a.height,22);assert.equal(b.height,22);assert.ok(Math.abs(a.y-b.y)<.1,'including ACE alignment');
   }
   assert.equal(await page.locator('.scoreboard-performance .match-placement.is-neutral').first().evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(7, 30, 48)');
   await page.locator('#home-match-close').click();await page.locator('#trigger').click();
   await page.waitForFunction(()=>timers.some(t=>!t.cancelled));
   await page.locator('#home-match-close').click();
   assert.equal(await page.evaluate(()=>timers.filter(t=>!t.cancelled).length),0);
   const closedCount=requests.length;await page.evaluate(()=>flush());assert.equal(requests.length,closedCount);
   assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.64: imagens patch/current, retries 1,5s/3,5s limitados, recuperação load, runas/retratos reais, cancelamento, KDA/abates/slots e 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
