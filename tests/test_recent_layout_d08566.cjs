'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const modal=html.slice(html.indexOf('<dialog id="home-match-modal"'),html.indexOf('</dialog>',html.indexOf('<dialog id="home-match-modal"'))+9);
const markup=html.slice(html.indexOf('<div id="home-real"'),html.indexOf('<div id="home-preview"'));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{
  for(const width of [1440,800,480]){
   const page=await browser.newPage({viewport:{width,height:1100}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>r.abort());
   await page.setContent('<main class="home-view" style="padding:12px;width:100%;box-sizing:border-box">'+markup+'</main>'+modal);await page.addStyleTag({content:css});
   await page.addScriptTag({content:`
    const $=id=>document.getElementById(id),setText=(id,text)=>$(id).textContent=text;
    function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
    function championPortrait(p){const n=element('span','champion-portrait'),img=element('img');img.src='/assets/game/champion/103.png';img.alt=p.champion||'';n.append(img);return n}
    let selected='p',homeMatchProfile='p',homeQueueSelection='all',homeYearSelection='all',homeExpandedMatch=null,homeDetailsState='ready',homeDetailsSerial=0,homeDetailsRequested='',homeDetailsTimer=null,homeScoreboard=null,homeScoreboardSerial=0;
    const riotAccounts={},roleNames={JUNGLE:'Selva'};function selectedRiotProfile(){return {id:selected,riot_id:'Self#TEST'}}
    function refreshHomeProfileRole(){}function renderHomeAggregates(){}
    let homeChampionHistoryRequest=null;function showView(view){window.navigation={view,request:homeChampionHistoryRequest}}
    const requests=[];let pending=null,startError=false;
    function api(url,options){requests.push({url,options});if(options?.method==='POST')return Promise.resolve({profile_id:'p',state:'loading'});if((url.match(/match_id=/g)||[]).length>1)return Promise.resolve({profile_id:'p',state:'ready',details:{BR1_1:{scoreboard:board}}});return new Promise(resolve=>pending={url,resolve})}
    const nativeTimer=window.setTimeout.bind(window);const setTimeout=(fn,delay)=>nativeTimer(fn,Math.min(20,delay));
    ${cut('  function reliableHomeTimestamp(', '  function homeSituation(')}
    ${cut('  function homeQueueCategory(', '  function homeFilteredSample(')}
    ${cut('  function homeMatchQueue(', '  function syncHomeMatches(')}
    const board={participants:Array.from({length:10},(_,i)=>({team:i<5?100:200,selected:i===7,name:i===7?'Self#TEST':i===5?'Friend#TEST':i===0?'JogadorComNomeMuitoLongoParaConferirTruncamento#TEST':'Player'+i+'#TEST',champion:'Ahri',champion_id:103,win:i>=5,kills:i+1,deaths:2,assists:3,damage:i===7?15000:(i+1)*1000,gold:9000+i,lane_cs:100,jungle_cs:12,vision:8,role:'JUNGLE',spells:[4,12],rune:8010,item_slots:[1001,2003,3006,3087,3031,3036],trinket:3340}))};
    function match(id,result,date,queue=420){return {profile_id:'p',match_id:id,completed:true,official_schema:2,champion:'Ahri',result,kills:8,deaths:2,assists:3,game_mode:queue===2400?'ARAM':'RIFT',queue_id:queue,created_at:date,duration:1500,item_slots:[777,0,0,0,0,0],trinket:3340,patch:'26.22.1'}}
    let homeMatchData={profile_id:'p',matches:[match('BR1_1','win','2026-11-20T12:00:00Z',2400),match('BR1_2','loss','2026-11-19T12:00:00Z'),match('BR1_3','win','2026-11-18T12:00:00Z')],cached_teammates:{BR1_2:['Friend#TEST'],BR1_3:['Friend#TEST']}};
    let homeDetails={BR1_1:{scoreboard:board}};
    function finishBoard(){const id=decodeURIComponent(pending.url.split('match_id=')[1]);pending.resolve({profile_id:'p',state:'ready',details:{[id]:{scoreboard:board}}})}
    homeMatchData.matches[1].cs_per_min=6;renderHomeMatches();
   `});

   assert.deepEqual(errors,[]);
   const first=page.locator('#home-match-list > button').first();
   assert.equal(await first.evaluate(n=>n.children.length),5);
   assert.equal(await first.evaluate(n=>getComputedStyle(n).display),'flex');
   assert.equal(await first.evaluate(n=>getComputedStyle(n).justifyContent),'space-between');
   assert.equal(await first.evaluate(n=>getComputedStyle(n).gap),'10px');
   assert.equal(await first.evaluate(n=>getComputedStyle(n).borderRadius),'8px');
   assert.equal(await first.evaluate(n=>getComputedStyle(n).borderLeftWidth),'4px');
   assert.equal(await page.locator('#home-match-list').evaluate(n=>getComputedStyle(n).gap),'6px');

   assert.equal(await first.locator('.dv-result small').innerText(),'20/11');
   assert.match(await first.getAttribute('title'),/Duração 25:00/);
   assert.equal(await first.locator('.dv-match-metrics,.dv-recent-icons,.dv-expand-icon').count(),0);
   assert.equal(await first.locator('.dv-match-champion>.champion-portrait').evaluate(n=>n.getBoundingClientRect().width),42);
   assert.equal(await first.evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(4, 29, 28)');
   assert.equal(await first.evaluate(n=>getComputedStyle(n).borderLeftColor),'rgb(83, 217, 172)');
   assert.equal(await page.locator('#home-match-list > button').nth(1).evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(33, 13, 19)');
   assert.equal(await first.locator('.dv-match-team').count(),2);
   for(const strip of await first.locator('.dv-match-team').all()){assert.equal(await strip.locator('.dv-match-member').count(),5);assert.equal(await strip.evaluate(n=>getComputedStyle(n).flexDirection),'row');}
   const itemRects=await first.locator('.dv-final-slot').evaluateAll(nodes=>nodes.map(n=>({y:n.getBoundingClientRect().y,w:n.getBoundingClientRect().width})));
   assert.equal(itemRects.length,7);assert.ok(itemRects.every(r=>r.w===22&&r.y===itemRects[0].y));
   assert.equal(await first.locator('.is-trinket').evaluate(n=>getComputedStyle(n).borderRadius),'50%');
   assert.equal(await first.locator('.is-trinket').evaluate(n=>getComputedStyle(n).marginLeft),'4px');
   const unavailable=page.locator('#home-match-list > button').nth(1).locator('.dv-match-teams');
   assert.equal(await unavailable.locator('.dv-match-member,.dv-match-team,img').count(),0);
   assert.equal(await unavailable.locator('.dv-match-teams-duration').innerText(),'25:00');
   assert.equal(await unavailable.locator('.dv-match-teams-action').innerText(),'Ver placar →');
   assert.ok(['flex-end','flow-end'].includes(await unavailable.evaluate(n=>getComputedStyle(n).alignItems)));
   assert.equal(await unavailable.evaluate(n=>getComputedStyle(n).textAlign),'right');
   assert.equal(await page.evaluate(()=>homeMatchTeams({participants:board.participants.slice(0,9)},false,'',1276).textContent),'21:16Ver placar →');
   assert.equal(await page.evaluate(()=>homeMatchTeams(null,false,'',null).querySelector('.dv-match-teams-duration')),null);
   for(const node of await page.locator('#home-match-list,#home-match-list > button').all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true);

   assert.equal(await page.locator('#home-match-list > button').nth(1).locator('.dv-match-teams').getAttribute('title'),'Clique para carregar o placar dos 2 times');
   await page.evaluate(()=>refreshHomeDetails('p',homeMatchData.matches,true));
   await page.waitForFunction(()=>pending!==null);
   assert.equal(await page.locator('#home-match-list > button').nth(1).locator('.dv-match-teams').getAttribute('aria-label'),'Carregando times');
   assert.equal(await unavailable.locator('.dv-match-teams-action').innerText(),'Carregando…');
   assert.equal(await unavailable.locator('.dv-match-member,img').count(),0);
   assert.equal(await page.evaluate(()=>requests.filter(r=>r.options).length),1);
   assert.deepEqual(await page.evaluate(()=>requests.find(r=>r.options).options.body),{profile_id:'p',match_ids:['BR1_2'],full:true});
   await page.evaluate(()=>{finishBoard();pending=null});
   await page.waitForFunction(()=>document.querySelectorAll('#home-match-list > button:nth-child(2) .dv-match-member:not(.is-pending)').length===10);
   await page.waitForFunction(()=>pending!==null);await page.evaluate(()=>{finishBoard();pending=null});
   await page.waitForFunction(()=>document.querySelectorAll('#home-match-list .dv-match-member:not(.is-pending)').length===30);
   assert.equal(await page.locator('#home-match-list .match-placement').count(),3);assert.equal(await first.locator('.dv-match-role').count(),0);assert.equal(await page.locator('#home-match-list > button').nth(1).locator('.dv-match-role').innerText(),'Selva');
   assert.equal(await page.locator('#home-match-list .dv-match-member.is-self').count(),3);
   const count=await page.evaluate(()=>requests.filter(r=>r.options).length);assert.equal(count,2);
   await page.evaluate(()=>refreshHomeDetails('p',homeMatchData.matches,true));await page.waitForFunction(()=>!refreshHomeDetails.task.running);
   assert.equal(await page.evaluate(()=>requests.filter(r=>r.options).length),count);
   for(const node of await page.locator('#home-match-list,#home-match-list > button').all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   assert.equal(await first.locator('.dv-match-member-name').count(),0);
   assert.equal(await first.locator('.dv-match-badges').evaluate(n=>getComputedStyle(n).flexDirection),'row');
   assert.equal(await first.locator('.dv-match-team .champion-portrait').first().evaluate(n=>n.getBoundingClientRect().width),18);
   if(width>=800)assert.ok(await first.evaluate(n=>n.getBoundingClientRect().height<=60));
   await page.locator('#home-match-list > button').nth(1).click();assert.equal(await page.locator('#home-match-modal .scoreboard-player').count(),10);await page.keyboard.press('Escape');
   assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.67 DOM: pré-carregamento sem clique, estados/cache/atualização, 5 blocos flex, cores/rotas, itens horizontais/trinket redondo, 2 fileiras completas ou duração/ação sem placeholders e 1440/800/480px (D08.5.70).');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
