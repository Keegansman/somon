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
    let selected='p',homeMatchProfile='p',homeQueueSelection='all',homeYearSelection='all',homeExpandedMatch=null,homeDetailsState='ready',homeScoreboard=null,homeScoreboardSerial=0;
    const riotAccounts={},roleNames={JUNGLE:'Selva'};function selectedRiotProfile(){return {id:selected,riot_id:'Self#TEST'}}
    function refreshHomeProfileRole(){}function renderHomeAggregates(){}
    let homeChampionHistoryRequest=null;function showView(view){window.navigation={view,request:homeChampionHistoryRequest}}
    const requests=[];let pending=null,startError=false;
    function api(url,options){requests.push({url,options});if(options?.method==='POST'){if(startError){startError=false;return Promise.resolve({profile_id:'p',state:'error',error:'offline'})}return Promise.resolve({profile_id:'p',state:'ready'})}return new Promise(resolve=>pending={url,resolve})}
    ${cut('  function reliableHomeTimestamp(', '  function homeSituation(')}
    ${cut('  function homeQueueCategory(', '  function homeFilteredSample(')}
    ${cut('  function homeMatchQueue(', '  function syncHomeMatches(')}
    const board={participants:Array.from({length:10},(_,i)=>({team:i<5?100:200,selected:i===7,name:i===7?'Self#TEST':i===5?'Friend#TEST':i===0?'JogadorComNomeMuitoLongoParaConferirTruncamento#TEST':'Player'+i+'#TEST',champion:'Ahri',champion_id:103,win:i>=5,kills:i+1,deaths:2,assists:3,damage:(i+1)*1000,gold:9000+i,lane_cs:100,jungle_cs:12,vision:8,role:'JUNGLE',spells:[4,12],rune:8010,item_slots:[1001,2003,3006,3087,3031,3036],trinket:3340}))};
    function match(id,result,date,queue=420){return {profile_id:'p',match_id:id,completed:true,champion:'Ahri',result,kills:8,deaths:2,assists:3,game_mode:queue===2400?'ARAM':'RIFT',queue_id:queue,created_at:date,duration:1500,item_slots:[777,0,0,0,0,0],trinket:3340,patch:'26.22.1'}}
    let homeMatchData={profile_id:'p',matches:[match('BR1_1','win','2026-11-20T12:00:00Z',2400),match('BR1_2','loss','2026-11-19T12:00:00Z'),match('BR1_3','win','2026-11-18T12:00:00Z')],cached_teammates:{BR1_2:['Friend#TEST'],BR1_3:['Friend#TEST']}};
    let homeDetails={BR1_1:{scoreboard:board}};
    function finishBoard(){const id=decodeURIComponent(pending.url.split('match_id=')[1]);pending.resolve({profile_id:'p',state:'ready',details:{[id]:{scoreboard:board}}})}
    renderHomeMatches();
   `});
   assert.deepEqual(errors,[]);
   assert.equal(await page.locator('#home-match-list > button').count(),3);assert.equal(await page.locator('.match-local-grade').count(),3);
   assert.match(await page.locator('#home-match-list > button').first().innerText(),/ARAM: Caos/);
   assert.match(await page.locator('.match-local-grade').first().getAttribute('title'),/não oficial da Riot/);
   assert.equal(await page.evaluate(()=>requests.length),0);
   assert.equal(await page.locator('.frequent-ally').count(),1);assert.match(await page.locator('.frequent-ally').first().innerText(),/Friend#TEST.*67%.*2V.*1D.*3 jogos/s);
   assert.equal(await page.locator('#home-match-list .dv-duration').count(),0);
   assert.equal(await page.locator('#home-match-list > button').first().locator('.dv-match-team .champion-portrait').count(),10);
   assert.equal(await page.locator('#home-match-list > button').first().locator('.dv-match-team .champion-portrait.is-self').count(),1);
   assert.equal(await page.locator('#home-match-list > button').first().locator('.match-placement').count(),1);
   assert.match(await page.locator('#home-match-list > button').first().getAttribute('aria-label'),/Duração 25:00/);
   assert.equal(await page.locator('#home-match-list > button').nth(1).locator('.dv-match-member').count(),0);assert.equal(await page.locator('#home-match-list > button').nth(1).locator('.dv-match-teams-action').innerText(),'Ver placar →');
   assert.match(await page.locator('#home-match-list > button').first().locator('.dv-match-team .champion-portrait.is-self').getAttribute('title'),/Self#TEST · Ahri/);
   assert.equal(await page.locator('#home-match-list .dv-final-slot').first().evaluate(n=>n.getBoundingClientRect().width),22);
   await page.waitForFunction(()=>document.querySelector('#home-match-list .dv-final-slot img').getAttribute('src').includes('/current/'));

   assert.equal(await page.locator('#home-match-list > button').first().locator('.dv-match-metrics').count(),0);
   for(const node of await page.locator('#home-match-list > button').all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   await page.locator('#home-match-list > button').first().click();
   assert.equal(await page.locator('#home-match-modal .scoreboard-team').count(),2);
   assert.equal(await page.locator('#home-match-modal .scoreboard-player').count(),10);
   assert.match(await page.locator('.scoreboard-team h3').first().innerText(),/Time Aliado · Vitória · Abates: 40/);
   assert.match(await page.locator('.scoreboard-team h3').last().innerText(),/Time Inimigo · Derrota · Abates: 15/);
   assert.equal(await page.locator('.scoreboard-player.is-selected').count(),1);assert.match(await page.locator('.scoreboard-player.is-selected').innerText(),/Você/);assert.equal(await page.locator('.scoreboard-player.is-selected .scoreboard-player-name strong').evaluate(n=>getComputedStyle(n).color),'rgb(41, 211, 255)');
   assert.equal(await page.locator('.scoreboard-player .dv-final-slot').count(),70);
   assert.equal(await page.locator('.scoreboard-icons img').count(),30);
   assert.match(await page.locator('#home-match-modal .dv-final-slot img').first().getAttribute('src'),/match-item\/(?:26\.22|current)\/1001\.png/);
   assert.equal(await page.locator('.scoreboard-damage-track i').first().evaluate(n=>n.style.width),'60%');
   assert.match(await page.locator('.scoreboard-numbers').first().innerText(),/CS 112.*ouro/s);
   assert.equal(await page.locator('#home-match-list .dv-expand-icon').count(),0);
   assert.equal(await page.evaluate(()=>requests.length),0);
   assert.equal(await page.locator('.dv-match-expanded').count(),0);
   assert.equal(await page.locator('#home-match-modal').evaluate(n=>n.open && n.scrollWidth<=n.clientWidth),true);
   assert.equal(await page.locator('#home-match-kills').innerText(),'40 × 15');
   assert.equal(await page.locator('#home-match-result').innerText(),'VITÓRIA');
   assert.match(await page.locator('#home-match-meta').innerText(),/ARAM: Caos/);
   assert.equal(await page.locator('.is-max-damage').count(),1);
   assert.equal(await page.locator('.is-max-damage').evaluate(n=>getComputedStyle(n).color),'rgb(245, 179, 1)');
   for(const node of await page.locator('#home-match-modal .scoreboard-table,#home-match-modal .scoreboard-player').all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   if(width>=800){assert.ok(await page.locator('.scoreboard-player').first().evaluate(n=>n.getBoundingClientRect().height<=45));assert.equal(await page.locator('.dv-final-slot').last().evaluate(n=>n.getBoundingClientRect().width),24)}
   await page.locator('#home-match-close').click();assert.equal(await page.locator('#home-match-list > button').first().evaluate(n=>document.activeElement===n),true);
   await page.locator('#home-match-list > button').first().click();await page.keyboard.press('Escape');assert.equal(await page.locator('#home-match-modal').evaluate(n=>n.open),false);
   assert.equal(await page.locator('#home-match-list > button').first().evaluate(n=>document.activeElement===n),true);
   await page.locator('#home-match-list > button').first().click();await page.mouse.click(1,1);assert.equal(await page.locator('#home-match-modal').evaluate(n=>n.open),false);
   await page.evaluate(()=>{board.participants[0].damage=null;board.participants[0].gold=null;board.participants[0].item_slots=null;board.participants[0].trinket=null;renderHomeMatches();document.querySelector('#home-match-list > button').click()});
   assert.match(await page.locator('.scoreboard-team').last().locator('.scoreboard-damage').first().innerText(),/—/);
   assert.equal(await page.locator('.scoreboard-team').last().locator('.scoreboard-damage-track i').first().evaluate(n=>n.style.width),'0%');
   assert.equal(await page.locator('.scoreboard-team').last().locator('.scoreboard-player').first().locator('.dv-final-slot img').count(),0);

   await page.locator('#home-match-close').click();
   await page.locator('#home-match-list > button').nth(1).focus();await page.keyboard.press('Enter');
   assert.match(await page.locator('.scoreboard-status').innerText(),/Carregando/);
   await page.waitForFunction(()=>pending!==null);assert.equal(await page.evaluate(()=>requests[0].options.body.full),true);
   await page.evaluate(()=>finishBoard());await page.waitForFunction(()=>document.querySelectorAll('#home-match-modal .scoreboard-player').length===10);
   assert.match(await page.locator('#home-match-list > button').nth(1).locator('.match-local-grade').getAttribute('title'),/participação 28%/);
   assert.equal(await page.locator('#home-match-list > button').nth(1).locator('.dv-match-team .champion-portrait').count(),10);
   assert.equal(await page.locator('#home-match-list > button').nth(1).locator('.match-placement').count(),1);
   assert.equal(await page.locator('#home-match-modal .match-placement').count(),10);

   await page.locator('#home-match-history').click();assert.deepEqual(await page.evaluate(()=>navigation),{view:'history',request:{profileId:'p',name:'Ahri',year:'all',queue:'all',matchId:'BR1_2'}});assert.equal(await page.locator('#home-match-modal').evaluate(n=>n.open),false);
   await page.evaluate(()=>{startError=true;pending=null});
   await page.locator('#home-match-list > button').nth(2).click();await page.locator('#home-match-modal .scoreboard-retry').waitFor();
   assert.match(await page.locator('#home-match-modal .scoreboard-status').innerText(),/Falha de rede/);
   await page.locator('#home-match-modal .scoreboard-retry').click();await page.waitForFunction(()=>pending!==null);await page.evaluate(()=>finishBoard());
   await page.waitForFunction(()=>document.querySelectorAll('#home-match-modal .scoreboard-player').length===10);
   await page.evaluate(()=>renderHomeMatches());assert.equal(await page.locator('#home-match-list > button').nth(2).getAttribute('aria-expanded'),'true');
   await page.locator('#home-match-close').click();assert.equal(await page.locator('#home-match-list > button').nth(2).evaluate(n=>document.activeElement===n),true);
   await page.evaluate(()=>{homeQueueSelection='solo';renderHomeMatches()});assert.match(await page.locator('.frequent-ally').first().innerText(),/50%.*1V.*1D.*2 jogos/s);
   await page.evaluate(()=>{homeYearSelection='2025';renderHomeMatches()});assert.equal(await page.locator('.frequent-ally').count(),0);assert.match(await page.locator('.frequent-empty').innerText(),/conforme os detalhes/);
   await page.evaluate(()=>{homeYearSelection='all';homeMatchData.matches.unshift(match('BR1_4','win','2026-11-20T15:00:00Z'));renderHomeMatches();pending=null});
   await page.locator('#home-match-list > button').first().click();await page.waitForFunction(()=>pending!==null);
   await page.evaluate(()=>{selected='other';renderHomeMatches();finishBoard()});
   assert.equal(await page.locator('.scoreboard-player').count(),0);assert.equal(await page.locator('.frequent-ally').count(),0);
   await page.evaluate(()=>{selected='p';homeQueueSelection='all';homeYearSelection='all';homeMatchData.matches=Array.from({length:12},(_,i)=>match('BR1_'+(20+i),'win','2026-11-'+String(i+1).padStart(2,'0')+'T12:00:00Z'));renderHomeMatches()});assert.equal(await page.locator('#home-match-list > button').count(),10);
   await page.emulateMedia({reducedMotion:'reduce'});assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.65 DOM: linhas compactas/dez partidas, times/cache/badges, modal/fechamento/foco/Histórico/max-dano,  filas/notas/chevron, 10 jogadores/2 times/70 slots/feitiços/runas/dano, cache e carga sob clique, aliados/filtros/vazio/resposta antiga e 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
