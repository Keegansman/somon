'use strict';
// D08.5.54: local fixtures, actual DOM/handlers and mocked existing history route.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const markup=html.slice(html.indexOf('<div id="home-real"'),html.indexOf('<div id="home-preview"'));
const modal=html.slice(html.indexOf('<dialog id="home-champions-explorer"'),html.indexOf('</dialog>',html.indexOf('<dialog id="home-champions-explorer"'))+9);
const trendModal=html.slice(html.indexOf('<dialog id="home-trend-explorer"'),html.indexOf('</dialog>',html.indexOf('<dialog id="home-trend-explorer"'))+9);
const historyStart=html.lastIndexOf('<section',html.indexOf('aria-labelledby="official-history-title"'));
const history=html.slice(historyStart,html.indexOf('</section>',historyStart)+10);
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  for(const width of [1440,800,480]) {
   const page=await browser.newPage({viewport:{width,height:1000},timezoneId:'UTC'}),errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',r=>r.request().url()==='http://fixture.local/'?r.fulfill({contentType:'text/html',body:'<!doctype html>'}):r.abort());
   await page.goto('http://fixture.local/');
   await page.setContent('<main id="fixture-home" class="home-view" style="padding:12px;width:100%;box-sizing:border-box">'+markup+'</main>'+modal+trendModal+'<span id="history-count" hidden></span><section id="fixture-history" hidden>'+history+'</section><input id="preparation-champion" type="hidden"><select id="preparation-mode"><option>RIFT</option><option>ARAM</option></select>');
   await page.addStyleTag({content:css});
   await page.addScriptTag({content:`
    const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
    function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
    const catalog={Ahri:103,Jhin:202,Leona:89,Ashe:22,Zed:238,Warwick:19,Nunu:20,Aatrox:266,Caitlyn:51};
    const championNameKey=n=>String(n).normalize('NFD').replace(/[\\u0300-\\u036f]/g,'').toLowerCase();
    const championCatalogEntry=({champion})=>catalog[champion]?{id:catalog[champion],name:champion}:null;
    function championPortrait(player,cls=''){return element('span','champion-portrait '+cls,player.champion.slice(0,2))}
    function selectedRiotProfile(){return {id:selected}}
    let selected='fixture',currentView='home',homeQueueSelection='all',homeYearSelection='2026',homeYearKey='',homeMatchProfile='fixture',homeMatchLoading=false,homeFullHistory=null,homeBackfill=null,riotAccounts={};
    let homeChampionCriterion='most',homeChampionExplorerContext=null,homeChampionHistoryRequest=null;
    let homeRankProfile=null,homeRankData=null,homeRankLoading=false,homeExpandedMatch=null,officialHistory=null,officialTimer=null,homeScoreboard=null,homeScoreboardSerial=0;
    const requests=[],buildSelections=[];let _buildMode='RIFT',preparationCatalog=[],quickBuildChampions=[],state={},connected=true,stopped=false,preparationApplying=false,preparationPlanning=false,preparationFollowClient=true;
    const setTimeout=()=>1,clearTimeout=()=>{};
    function api(path){requests.push(path);if(path==='/api/preparation/catalog?view=item-names')return Promise.resolve({locale:'pt_BR',item_names:{}});if(path==='/api/riot/history')return Promise.resolve({profile_id:selected,matches:homeMatchData.matches,sync:{},lcu_sync:{}});if(path.startsWith('/api/riot/match-details?'))return Promise.resolve({details:{}});throw Error('Unexpected request '+path)}
    function renderHomeRank(){}
    ${cut('  function renderHomeSituation(', '  function renderHomeAggregates()')}
    ${cut('  function aggregateHomeMatches(', '  function clearHomeRank(')}
    ${cut('  function renderHomeAggregates(', '  function clearHomeMatches(')}
    ${cut('  function homePrimaryRole(', '  function closeHomeScoreboard(')}
    ${cut('  function scoreboardTeams(', '  function scoreboardContent(')}
    ${cut('  function homeHasScoreboard(', '  function loadHomeScoreboard(')}
    ${cut('  function homeRecentMetrics(', '  function renderHomeMatchButton(')}
    ${cut('  function animateOfficialHistoryCard(', '  function refreshHistoryWhenIdle(')}
    function loadHomeScoreboard(_row,options){options.status.textContent='Placar completo indisponível no cache de prova'}
    function tabRoleIcon(){return element('span')}const d07RoleLabels={};
    ${cut('  function selectPreparationChampion(', '  function preparationGalleryTile(')}
    ${cut('  function fillPreparationChampions(', '  async function loadPreparationCatalog(')}
    function refreshHomeDetails(){} // Network preparation is covered by the dedicated prefetch tests.
    function renderHomeMatches(){refreshHomeProfileRole();renderHomeAggregates()}
    function loadHomeRank(){}
    function setPreparationFollowing(value){preparationFollowClient=value}
    function preparationMode(){return _buildMode}
    function setPreparationMode(value){_buildMode=value;$('preparation-mode').value=value}
    function manualPreparationSelection(){buildSelections.push({id:Number($('preparation-champion').value),mode:_buildMode})}
    function setPreparationGalleryOpen(){}
    function showView(view){currentView=view;$('fixture-home').hidden=view!=='home';$('fixture-history').hidden=view!=='history';if(view==='history')loadOfficialHistory()}
    ${cut('  function activateHomeQueue(', '  $("home-preview-toggle").addEventListener')}
    ${cut('  $("home-trend-more").addEventListener', '  $("home-champions-criteria").addEventListener')}
    ${cut('  $("home-champions-criteria").addEventListener', '  $("home-refresh").addEventListener')}
    let homeMatchData={profile_id:'fixture',matches:[],sync:{}};
    function add(name,n,wins,queue=420,year=2026){for(let i=0;i<n;i++)homeMatchData.matches.push({profile_id:'fixture',match_id:name+queue+year+i,champion:name,champion_id:catalog[name],game_mode:queue===450?'ARAM':'RIFT',queue_id:queue,completed:true,result:i<wins?'win':'loss',kills:4,deaths:2,assists:8,role:'JUNGLE',duration:1500,created_at:year+'-06-'+String(i%28+1).padStart(2,'0')+'T12:00:00Z'})}
    add('Ahri',12,6);add('Jhin',5,4);add('Leona',3,3);add('Ashe',4,1);add('Zed',1,1);add('Warwick',2,1,450);add('Nunu',1,1,450);add('Aatrox',3,2,430);add('Caitlyn',7,6,420,2025);
    for(const row of homeMatchData.matches)if(row.champion==='Zed'){row.kills=10;row.deaths=1;row.assists=10;}
    homeMatchData.matches.push({...homeMatchData.matches[0],profile_id:'other',champion:'Foreign'});
    renderHomeMatches();
   `});
   assert.deepEqual(errors,[]);
   assert.equal(await page.locator('#home-current-trend linearGradient stop').count(),4);
   assert.equal(await page.locator('#home-current-trend clipPath').count(),2);
   assert.equal(await page.locator('#home-current-trend').getAttribute('preserveAspectRatio'),null);
   assert.equal(await page.locator('#home-current-trend circle').count(),1);
   assert.equal(await page.locator('#home-current-trend circle').evaluate(n=>Math.abs(n.getBoundingClientRect().width-8)<.05),true);
   assert.equal(await page.locator('#home-current-trend-scale .is-zero').textContent(),'50%');
   assert.equal(await page.locator('#home-current-trend circle').evaluate(n=>Math.abs(n.getBoundingClientRect().width-n.getBoundingClientRect().height)<.05),true);
   assert.match(await page.locator('#home-current-trend path').first().getAttribute('d'),/C/);
   assert.equal(await page.locator('#home-current-trend').evaluate(n=>n.getBoundingClientRect().height),140);
   await page.evaluate(()=>{
    for(const result of ['win','loss']){
     const rows=[1,2].map(i=>({profile_id:'fixture',champion:'Ahri',completed:true,result,kills:1,deaths:1,assists:1,queue_id:420,created_at:'2026-01-0'+i+'T12:00:00Z'}));
     renderHomeSituation(aggregateHomeMatches(rows,'fixture'),{id:'fixture'},{matches:rows});
     if($('home-current-balance').textContent!==(result==='win'?'100,0%':'0,0%'))throw Error('Saldo incorreto');
    }
    for(const date of [null,'invalid','2026-01-01T12:00:00Z']){
     const rows=[{profile_id:'fixture',champion:'Ahri',completed:true,result:'win',kills:1,deaths:1,assists:1,queue_id:420,created_at:date}];
     renderHomeSituation(aggregateHomeMatches(rows,'fixture'),{id:'fixture'},{matches:rows});
     if(!$('home-current-trend').hasAttribute('hidden') || $('home-current-trend').querySelector('circle'))throw Error('Estado neutro incorreto');
    }
    renderHomeMatches();
   });
   if(width===480){await page.emulateMedia({reducedMotion:'reduce'});assert.equal(await page.locator('#home-current-trend').evaluate(n=>getComputedStyle(n).animationName),'none');}
   const firstCard=page.locator('#home-champions .hc-podium').first();
   assert.equal(await firstCard.locator('.hc-grade').innerText(),'A');
   assert.equal(await page.locator('#home-champions .hc-podium').evaluateAll(cards=>cards.every(card=>{
    const art=card.querySelector('.dv-champion-art').getBoundingClientRect(),grade=card.querySelector('.hc-grade').getBoundingClientRect(),rank=card.querySelector('.dv-rank').getBoundingClientRect();
    return grade.left>=art.left && grade.right<=art.right && grade.top>=art.top && grade.bottom<=art.bottom && grade.left>=rank.right;
   })),true);
   assert.match(await firstCard.locator('.hc-grade').getAttribute('aria-label'),/local.*não oficial da Riot/);
   assert.equal(await firstCard.locator('.dv-wins').innerText(),'6V');
   assert.equal(await firstCard.locator('.dv-losses').innerText(),'6D');
   assert.equal(await firstCard.locator('.hc-record-separator').evaluate(n=>getComputedStyle(n).borderTopWidth),'0px');
   assert.equal(await firstCard.locator('.hc-record-separator').evaluate(n=>getComputedStyle(n).padding),'0px');
   assert.equal(await firstCard.locator('.dv-total-games').innerText(),'12 partidas');
   assert.equal(await page.locator('#home-champions [data-podium="2"] .dv-rank').evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(110, 130, 150)');
   assert.equal(await page.locator('#home-champions [data-podium="2"]').evaluate(n=>getComputedStyle(n).borderTopColor),'rgba(148, 168, 188, 0.5)');

   assert.equal(await firstCard.locator('.dv-wins').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
   assert.equal(await firstCard.locator('.dv-losses').evaluate(n=>getComputedStyle(n).color),'rgb(250, 140, 150)');
   assert.equal(await firstCard.locator('.dv-progress').evaluate(n=>getComputedStyle(n).backgroundColor),'rgba(250, 140, 150, 0.42)');
   assert.equal(await firstCard.locator('.dv-progress i').evaluate(n=>getComputedStyle(n).backgroundColor),'rgb(83, 217, 172)');
   assert.equal(await firstCard.locator('.dv-progress i').evaluate(n=>Math.round(100*n.getBoundingClientRect().width/n.parentElement.getBoundingClientRect().width)),50);
   assert.equal(await firstCard.locator('.dv-champion-stats strong').first().evaluate(n=>getComputedStyle(n).fontSize),'20px');
   assert.equal(await firstCard.locator('.dv-champion-stats span').first().evaluate(n=>getComputedStyle(n).fontSize),'11.5px');
   assert.equal(await page.locator('#home-champions-open').innerText(),'Ver todos (8) →');
   assert.deepEqual(await page.locator('#home-champions .dv-champion-label strong').allTextContents(),['Ahri','Jhin','Ashe']);
   await page.locator('[data-home-champion-criterion="rate"]').click();
   assert.deepEqual(await page.locator('#home-champions .dv-champion-label strong').allTextContents(),['Jhin','Ahri','Leona']);
   assert.match(await page.locator('#home-champions [data-podium="3"] .dv-champion-label').innerText(),/Amostra de 3/);
   const podium=page.locator('#home-champions [data-podium="1"]');await podium.focus();await page.keyboard.press('Enter');
   assert.equal(await page.locator('#home-champions-explorer').evaluate(n=>n.open),true);
   assert.equal(await page.locator('.hc-row-toggle[aria-expanded="true"] .hc-row-name strong').innerText(),'Jhin');
   assert.match(await page.locator('.hc-row-detail:not([hidden])').innerText(),/Partidas recentes de Jhin/);
   assert.equal(await page.locator('.hc-explorer-row').count(),8);
   assert.equal(await page.locator('.hc-row-record .hc-record-bar').count(),8);
   assert.match(await page.locator('.hc-row-average').first().innerText(),/4,0 \/ 2,0 \/ 8,0/);
   await page.keyboard.press('Escape');assert.equal(await page.locator('#home-champions-explorer').evaluate(n=>n.open),false);
   assert.equal(await podium.evaluate(n=>document.activeElement===n),true);
   await page.keyboard.press('Space');assert.equal(await page.locator('#home-champions-explorer').evaluate(n=>n.open),true);
   await page.locator('#home-champions-explorer-close').click();
   await page.locator('#home-champions-open').click();
   assert.equal(await page.evaluate(()=>document.activeElement.id),'home-champions-search');
   await page.locator('#home-champions-search').fill('leo');assert.equal(await page.locator('.hc-explorer-row').count(),1);
   assert.equal(await page.locator('.hc-row-name strong').innerText(),'Leona');
   await page.locator('#home-champions-search').fill('not-found');assert.equal(await page.locator('.hc-explorer-row').count(),0);
   await page.locator('#home-champions-search').fill('');
   await page.locator('#home-champions-sort').selectOption('name');assert.equal(await page.locator('.hc-row-name strong').first().innerText(),'Aatrox');
   await page.locator('#home-champions-sort').selectOption('most');assert.equal(await page.locator('.hc-row-name strong').first().innerText(),'Ahri');
   await page.locator('#home-champions-sort').selectOption('grade');
   assert.equal(await page.locator('.hc-row-name strong').first().innerText(),'Leona');
   assert.equal(await page.locator('.hc-row-name .hc-grade').count(),8);
   assert.match(await page.locator('.hc-row-name .hc-grade').first().getAttribute('title'),/provisória/);
   assert.equal(await page.locator('.hc-row-record .dv-wins').count(),8);
   assert.equal(await page.locator('.hc-row-record .dv-losses').count(),8);
   assert.equal(await page.locator('.hc-explorer-row').evaluateAll(rows=>rows.every(n=>n.scrollWidth<=n.clientWidth)),true);
   await page.locator('#home-champions-sort').selectOption('kda');assert.equal(await page.locator('.hc-row-name strong').first().innerText(),'Zed');
   assert.equal(await page.locator('#home-champions-explorer').evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   await page.locator('#home-champions-search').fill('Jhin');await page.locator('.hc-history-action').click();
   await page.waitForFunction(()=>document.getElementById('official-champion').value==='Jhin',null,{timeout:2000}).catch(async()=>{throw Error(JSON.stringify({errors,details:await page.evaluate(()=>({status:$('official-history-status').textContent,pending:homeChampionHistoryRequest,requests,view:currentView}))}))});
   assert.equal(await page.locator('#official-queue').inputValue(),'all');assert.equal(await page.locator('#official-year').inputValue(),'2026');
   assert.equal(await page.locator('#official-history-list > details').count(),5);
   await page.evaluate(()=>{showView('home');activateHomeQueue('aram')});
   assert.equal(await page.locator('#home-champions-open').innerText(),'Ver todos (2) →');
   assert.equal(await page.locator('#home-champions [role="button"]').count(),2);
   await page.locator('#home-champions [role="button"]').first().click();
   assert.match(await page.locator('#home-champions-explorer-summary').innerText(),/ARAM.*2026.*2 campeões/);
   await page.locator('.hc-history-action').first().click();
   await page.waitForFunction(()=>document.getElementById('official-queue').value==='aram');
   assert.equal(await page.locator('#official-mode').inputValue(),'ARAM');
   await page.evaluate(()=>{showView('home');renderHomeMatches()});await page.locator('#home-champions [role="button"]').first().click();
   await page.locator('.hc-row-detail:not([hidden]) button').click();
   assert.deepEqual(await page.evaluate(()=>buildSelections.at(-1)),{id:20,mode:'ARAM'});
   assert.equal(await page.evaluate(()=>preparationFollowClient),false);
   await page.evaluate(()=>{showView('home');activateHomeQueue('solo');homeYearSelection='2025';renderHomeMatches()});
   assert.equal(await page.locator('#home-champions-open').innerText(),'Ver todos (1) →');
   await page.locator('#home-champions-open').click();await page.locator('.hc-history-action').click();
   await page.waitForFunction(()=>document.getElementById('official-champion').value==='Caitlyn');
   assert.equal(await page.locator('#official-queue').inputValue(),'solo');assert.equal(await page.locator('#official-year').inputValue(),'2025');assert.equal(await page.locator('#official-history-list > details').count(),7);
   await page.evaluate(()=>{showView('home');renderHomeMatches()});await page.locator('#home-champions-open').click();
   await page.mouse.click(2,2);assert.equal(await page.locator('#home-champions-explorer').evaluate(n=>n.open),false);
   await page.locator('#home-champions-open').click();await page.evaluate(()=>{selected='other';renderHomeChampionsExplorer()});
   assert.equal(await page.locator('#home-champions-explorer').evaluate(n=>n.open),false);
   assert.equal(await page.locator('#home-champions-list').innerText(),'');
   await page.evaluate(()=>{
    selected='fixture';homeQueueSelection='all';homeYearSelection='2026';
    homeMatchData.matches=Array.from({length:173},(_,i)=>({profile_id:'fixture',match_id:'batch'+i,champion:'Campeao '+String(i).padStart(3,'0'),game_mode:'RIFT',queue_id:420,completed:true,result:i%2?'win':'loss',kills:4,deaths:2,assists:8,created_at:'2026-06-01T12:00:00Z'}));renderHomeMatches();
   });
   await page.locator('#home-champions-open').click();assert.equal(await page.locator('.hc-explorer-row').count(),173);
   assert.equal(await page.locator('#home-champions-explorer').evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   await page.locator('#home-champions-explorer-close').click();
   await page.evaluate(()=>{homeMatchData.matches.push({profile_id:'fixture',champion:'Partial',match_id:'partial',game_mode:'RIFT',queue_id:420,completed:true,result:'win',created_at:'2026-06-01T12:00:00Z'});renderHomeMatches()});
   await page.locator('#home-champions-open').click();await page.locator('#home-champions-search').fill('partial');
   assert.equal(await page.locator('.hc-row-name strong').innerText(),'Partial');
   assert.equal(await page.locator('.hc-row-average strong').innerText(),'—');
   assert.equal(await page.locator('.hc-row-name .hc-grade').innerText(),'—');
   assert.match(await page.locator('.hc-row-average small').innerText(),/0\/1 jogos/);
   await page.locator('#home-champions-explorer-close').click();
   await page.evaluate(()=>{
    const now=Date.now();homeYearSelection='all';homeQueueSelection='all';
    homeMatchData.matches=[.2,3,15,45].map((days,i)=>({profile_id:'fixture',match_id:'trend-'+i,champion:'Ahri',game_mode:'RIFT',queue_id:420,completed:true,result:i%2?'loss':'win',kills:4,deaths:2,assists:8,created_at:new Date(now-days*86400000).toISOString()}));renderHomeMatches();
   });
   await page.locator('#home-trend-more').click();
   assert.equal(await page.locator('#home-trend-explorer').evaluate(n=>n.open),true);
   assert.equal(await page.locator('.trend-match-point').count(),4);
   for(const [period,count] of [['day',1],['week',2],['month',3],['season',4]]){
    await page.locator('[data-trend-period="'+period+'"]').click();assert.equal(await page.locator('.trend-match-point').count(),count);
   }
   await page.locator('.trend-match-point').first().hover();assert.match(await page.locator('#home-trend-reading').innerText(),/Ahri.*K\/D\/A.*4\/2\/8/);
   await page.locator('.trend-segment').first().hover();assert.match(await page.locator('#home-trend-reading').innerText(),/p\.p\. de taxa acumulada/);
   await page.locator('.trend-segment').first().focus();assert.match(await page.locator('#home-trend-reading').innerText(),/taxa acumulada/);
   await page.evaluate(()=>{
    const now=Date.now();for(const [days,lp] of [[.3,10],[.25,34]]){const time=now-days*86400000;captureHomeRankSnapshots('fixture',{profile_id:'fixture',state:'ready',has_cache:true,updated_at:new Date(time).toISOString(),entries:{RANKED_SOLO_5x5:{tier:'SILVER',division:'I',lp}}},time);}renderHomeTrendExplorer();
   });
   await page.locator('.trend-segment').last().focus();assert.match(await page.locator('#home-trend-reading').innerText(),/p\.p\. de taxa acumulada/);

   await page.locator('.trend-match-point').last().focus();await page.keyboard.press('Enter');
   await page.waitForFunction(()=>document.querySelector('.official-match.is-focused')?.dataset.matchId==='trend-0');
   assert.equal(await page.locator('.official-match.is-focused').evaluate(n=>n.open),true);
   assert.equal(await page.locator('#official-history-list > details').count(),1);
   await page.evaluate(()=>loadOfficialHistory());assert.equal(await page.locator('#official-history-list > details').count(),1);
   assert.equal(await page.locator('.official-match.is-focused').count(),1);
   await page.evaluate(()=>{showView('home');renderHomeMatches()});await page.locator('#home-trend-more').click();
   await page.locator('.trend-match-point').first().click();
   await page.waitForFunction(()=>document.querySelector('.official-match.is-focused')?.dataset.matchId==='trend-3');
   await page.evaluate(()=>{showView('home');renderHomeMatches()});await page.locator('#home-trend-more').click();
   await page.locator('.trend-match-point').last().focus();await page.keyboard.press('Space');
   await page.waitForFunction(()=>document.querySelector('.official-match.is-focused')?.dataset.matchId==='trend-0');

   await page.evaluate(()=>{showView('home');renderHomeMatches()});await page.locator('#home-trend-more').click();
   await page.keyboard.press('Escape');assert.equal(await page.evaluate(()=>document.activeElement.id),'home-trend-more');
   await page.locator('#home-trend-more').click();await page.mouse.click(2,2);assert.equal(await page.locator('#home-trend-explorer').evaluate(n=>n.open),false);
   await page.evaluate(()=>{
    homeQueueSelection='solo';homeRankProfile='fixture';const now=Date.now();
    window.localStorage.removeItem(homeRankSnapshotKey('fixture','RANKED_SOLO_5x5'));
    homeRankData={state:'ready',has_cache:true,updated_at:new Date(now).toISOString(),entries:{RANKED_SOLO_5x5:{tier:'GOLD',division:'IV',lp:15},RANKED_FLEX_SR:{tier:'SILVER',division:'II',lp:30}}};renderHomeMatches();
   });
   assert.equal(await page.locator('#home-current-trend-heading').innerText(),'Escalada · Solo/Duo');
   assert.equal(await page.locator('#home-current-balance').innerText(),'Ouro IV · 15 PDL');
   // Read connected geometry/styles atomically after ResizeObserver; the renderer replaces these nodes.
   const chartSnapshot=await page.waitForFunction(()=>{
    const svg=document.querySelector('#home-current-trend'),axis=document.querySelector('#home-current-trend-scale'),dot=svg?.querySelector('circle'),zero=axis?.querySelector('.is-zero');
    if(!dot || !zero)return false;
    const box=dot.getBoundingClientRect(),color=getComputedStyle(zero).color;
    if(Math.abs(box.width-8)>=.05 || Math.abs(box.height-8)>=.05 || !color)return false;
    const spans=Array.from(axis.querySelectorAll(':scope > span')),rects=spans.map(n=>n.getBoundingClientRect()).sort((a,b)=>a.top-b.top);
    return {width:box.width,height:box.height,color,nonoverlap:rects.every((r,i)=>!i||r.top>=rects[i-1].bottom),labels:spans.map(n=>n.textContent).join(' '),circles:svg.querySelectorAll('circle').length};
   });
   const chartState=await chartSnapshot.jsonValue();await chartSnapshot.dispose();
   assert.ok(Math.abs(chartState.width-8)<.05 && Math.abs(chartState.height-8)<.05,JSON.stringify(chartState));
   assert.equal(chartState.color,'rgb(245, 179, 1)');assert.equal(chartState.nonoverlap,true);
   assert.match(chartState.labels,/Ouro III.*Ouro IV.*Prata I/);assert.equal(chartState.circles,1);
   await page.locator('#home-trend-more').click();assert.equal(await page.locator('.trend-match-point').count(),1);
   assert.match((await page.locator('#home-trend-axis > span').allTextContents()).join(' '),/Ouro IV/);
   await page.locator('.trend-match-point').focus();assert.match(await page.locator('#home-trend-reading').innerText(),/Ouro IV.*15 PDL.*Sem partida associada/);
   await page.locator('#home-trend-close').click();
   await page.evaluate(()=>{
    const now=Date.now();for(const [hours,tier,division,lp] of [[2,'SILVER','I',90],[1,'GOLD','IV',15]]){const time=now-hours*3600000;captureHomeRankSnapshots('fixture',{profile_id:'fixture',state:'ready',has_cache:true,updated_at:new Date(time).toISOString(),entries:{RANKED_SOLO_5x5:{tier,division,lp}}},time);}
    homeMatchData.matches=[{profile_id:'fixture',match_id:'rank-near',champion:'Ahri',game_mode:'RIFT',queue_id:420,completed:true,result:'win',kills:4,deaths:2,assists:8,duration:1800,created_at:new Date(now-1.5*3600000).toISOString()}];renderHomeMatches();
   });
   assert.equal(await page.locator('#home-current-balance').innerText(),'+25 PDL');
   await page.locator('#home-trend-more').click();assert.equal(await page.locator('.trend-match-point').count(),2);
   await page.locator('.trend-segment').focus();assert.match(await page.locator('#home-trend-reading').innerText(),/\+25 PDL.*Promoção para Ouro IV/);
   await page.locator('.trend-match-point').last().focus();assert.match(await page.locator('#home-trend-reading').innerText(),/Ahri.*associação temporal/);
   await page.keyboard.press('Enter');await page.waitForFunction(()=>document.querySelector('.official-match.is-focused')?.dataset.matchId==='rank-near');
   await page.evaluate(()=>{showView('home');homeQueueSelection='flex';renderHomeMatches()});
   assert.equal(await page.locator('#home-current-trend-heading').innerText(),'Escalada · Flex');
   assert.equal(await page.locator('#home-current-balance').innerText(),'Prata II · 30 PDL');
   await page.evaluate(()=>{homeYearSelection='2025';renderHomeMatches()});await page.locator('#home-trend-more').click();
   assert.equal(await page.locator('#home-trend-axis > span').count(),0);
   assert.match(await page.locator('#home-trend-reading').innerText(),/Sem snapshots/);
   await page.locator('#home-trend-close').click();await page.evaluate(()=>{homeYearSelection='all';renderHomeMatches()});

   for(const queue of ['normal','aram','all']){
    await page.evaluate(queue=>{homeQueueSelection=queue;const id=queue==='aram'?450:queue==='normal'?430:420;homeMatchData.matches=[{profile_id:'fixture',match_id:'wr-a',champion:'Ahri',game_mode:queue==='aram'?'ARAM':'RIFT',queue_id:id,completed:true,result:'win',kills:1,deaths:1,assists:1,created_at:new Date(Date.now()-7200000).toISOString()},{profile_id:'fixture',match_id:'wr-b',champion:'Ahri',game_mode:queue==='aram'?'ARAM':'RIFT',queue_id:id,completed:true,result:'loss',kills:1,deaths:1,assists:1,created_at:new Date(Date.now()-3600000).toISOString()}];renderHomeMatches()},queue);
    assert.deepEqual(await page.locator('#home-current-trend-scale > span').allTextContents(),['100%','50%','0%']);
    await page.locator('#home-trend-more').click();assert.deepEqual(await page.locator('#home-trend-axis > span').allTextContents(),['100%','50%','0%']);
    assert.equal(await page.locator('#home-trend-full clipPath').count(),2);
    await page.locator('#home-trend-close').click();
   }

   await page.evaluate(()=>{
    homeMatchData.matches=Array.from({length:200},(_,i)=>({profile_id:'fixture',match_id:'scale-'+i,champion:'Ahri',game_mode:'RIFT',queue_id:420,completed:true,result:i%2?'loss':'win',kills:1,deaths:1,assists:1,created_at:new Date(Date.now()-(i+1)*3600000).toISOString()}));renderHomeMatches();
   });
   await page.locator('#home-trend-more').click();assert.equal(await page.locator('.trend-match-point').count(),200);
   assert.equal(await page.locator('#home-trend-scroll').evaluate(n=>n.scrollWidth>n.clientWidth),true);
   assert.equal(await page.locator('#home-trend-explorer').evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   await page.locator('#home-trend-close').click();
   await page.locator('#home-trend-more').click();await page.evaluate(()=>{selected='other';renderHomeTrendExplorer()});
   assert.equal(await page.locator('#home-trend-explorer').evaluate(n=>n.open),false);
   assert.equal(await page.locator('#home-trend-full circle').count(),0);
   await page.evaluate(()=>{selected='fixture';renderHomeMatches()});
   await page.setViewportSize({width:width===480?1440:480,height:1000});
   await page.waitForFunction(()=>{const svg=document.getElementById('home-current-trend');return Math.abs(svg.viewBox.baseVal.width-svg.clientWidth)<1});
   assert.equal(await page.locator('#home-current-trend circle').evaluate(n=>Math.abs(n.getBoundingClientRect().width-n.getBoundingClientRect().height)<.05),true);
   await page.setViewportSize({width,height:1000});
   await page.waitForFunction(()=>{const svg=document.getElementById('home-current-trend');return Math.abs(svg.viewBox.baseVal.width-svg.clientWidth)<1});
   await page.evaluate(()=>{homeMatchData.matches=[];renderHomeMatches()});
   assert.equal(await page.locator('#home-champions-open').isDisabled(),true);
   assert.equal(await page.locator('#home-champions [role="button"]').count(),0);
   assert.equal(await page.evaluate(()=>requests.every(p=>p==='/api/riot/history'||p==='/api/preparation/catalog?view=item-names'||p.startsWith('/api/riot/match-details?'))),true);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.60 (Elo/WR, 1/múltiplos snapshots e promoção) + regressões D08.5.54/55/56: curva/clip/círculo, modal/períodos/hover/teclado/Histórico exato/snapshots/rolagem, gráfico de Elo/WR 140px no Perfil, gradiente/zero/pontos V/D/escala/estado neutro, rodapé limpo e prata sóbrio; selos/ordem por nota, V/D colorido, barra proporcional, tipografia e 173 linhas, ordenação/fallback, pódio por teclado, modal/busca/ordens/foco/ESC/backdrop, fila/ano/conta, Histórico filtrado, build ARAM e 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
