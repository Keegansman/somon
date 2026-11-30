'use strict';
// Actual DOM clicks and existing renderers. All state is synthetic and network blocked.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const markup=html.slice(html.indexOf('<div id="home-real"'),html.indexOf('<div id="home-preview"'));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  for(const width of [1440,800,480]) {
   const page=await browser.newPage({viewport:{width,height:1300},timezoneId:'UTC'}),errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',r=>r.abort());await page.setContent('<main class="home-view" style="padding:12px;width:100%;box-sizing:border-box">'+markup+'</main>');await page.addStyleTag({content:css});
   await page.addScriptTag({content:`
    const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
    function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
    const championNameKey=name=>name.toLowerCase(),championCatalogEntry=()=>null,championPortrait=()=>element('span','champion-portrait');
    function selectedRiotProfile(){return {id:'fixture'}}
    const roleNames={JUNGLE:'Selva',TOP:'Topo',MIDDLE:'Meio'};
    let homeQueueSelection='all',homeYearSelection='all',homeYearKey='',homeMatchProfile='fixture',homeMatchLoading=false,homeFullHistory=null,homeBackfill=null;
    let riotAccounts={},homeExpandedMatch=null,homeScoreboard=null,homeScoreboardSerial=0,homeDetails={},homeDetailsState='',requests=0;
    let homeRankProfile='fixture',homeRankData={state:'ready',has_cache:true,entries:{RANKED_SOLO_5x5:{tier:'SILVER',division:'I',lp:90},RANKED_FLEX_SR:{tier:'GOLD',division:'IV',lp:22}}};
    let homeRankLoading=false,homeRankSerial=0,homeRankTimer=null,homeRankNextCheck=0;
    function api(){requests++;throw new Error('Unexpected API call')}
    const prefetchCalls=[];function refreshHomeDetails(id,rows,start){prefetchCalls.push({id,ids:rows.map(row=>row.match_id),start})}
    ${cut('  function aggregateHomeMatches(', '  function clearHomeRank(')}
    ${cut('  function clearHomeRank(', '  function renderHomeAggregates(')}
    ${cut('  function renderHomeAggregates(', '  function clearHomeMatches(')}
    ${cut('  function homePrimaryRole(', '  function closeHomeScoreboard(')}
    ${cut('  function renderHomeMatches(', '  function syncHomeMatches(')}
    function loadHomeRank(){renderHomeProfileRank({id:'fixture'})}
    ${cut('  function activateHomeQueue(', '  $("home-preview-toggle").addEventListener')}
    const row=(id,queue,role,k,d,a,result,year=2026)=>({match_id:id,profile_id:'fixture',champion:'Ahri',game_mode:queue===450?'ARAM':'RIFT',queue_id:queue,role,kills:k,deaths:d,assists:a,result,completed:true,created_at:year+'-06-01T12:00:00Z',duration:1200,item_slots:[1001,0,0,0,0,0],trinket:3340});
    let homeMatchData={profile_id:'fixture',matches:[],sync:{},lcu_sync:{message:'fixture'}};
    for(let i=0;i<3;i++) {
     homeMatchData.matches.push(row('solo'+i,420,'JUNGLE',5,2,7,i<2?'win':'loss'));
     homeMatchData.matches.push(row('flex'+i,440,'TOP',2,4,2,i===0?'win':'loss'));
     homeMatchData.matches.push(row('normal'+i,[400,430,490][i],'MIDDLE',6,3,3,i<2?'win':'loss'));
     homeMatchData.matches.push(row('aram'+i,450,null,8,4,12,'win'));
     homeMatchData.matches.push(row('caos'+i,2400,null,4,2,6,i<2?'win':'loss'));
    }
    homeMatchData.matches.push(row('other',1700,null,1,2,0,'loss'),row('past',420,'TOP',1,1,0,'loss',2025));
    $('home-profile-name').textContent='Nome da Conta';$('home-profile-tag').textContent='#TAG';$('home-profile-region').textContent='BR1';$('home-profile-level').hidden=false;$('home-profile-level').textContent='958';
    renderHomeMatches();
   `});
   assert.deepEqual(errors,[]);
   assert.deepEqual(await page.locator('#home-queue-tabs button').allTextContents(),['Geral (Tudo)','Solo/Duo','Flex','Normal','ARAM']);
   assert.equal(await page.locator('.dv-current-real .dv-situation-performance').count(),0);
   assert.equal(await page.locator('#home-total').innerText(),'17');
   assert.equal(await page.locator('#home-profile-status').isVisible(),false);
   assert.deepEqual(await page.locator('#home-stats-matrix .dv-kpi-label').allTextContents(),['Taxa de vitória','KDA agregado','Volume de partidas','Posição / Modo']);
   await page.locator('[data-home-year="2026"]').click();
   assert.equal(await page.evaluate(()=>prefetchCalls.at(-1).start),true);
   assert.deepEqual(await page.evaluate(()=>prefetchCalls.at(-1).ids),await page.evaluate(()=>homeMatchRows(homeMatchData.matches,'fixture').map(row=>row.match_id)));
   assert.equal(await page.evaluate(()=>prefetchCalls.at(-1).ids.includes('past')),false);
   for(const [queue,total,wr,kda,average,position,rank] of [
    ['solo',3,'67%','6,00','5,0 / 2,0 / 7,0','Selva','Prata I · 90 PDL'],
    ['flex',3,'33%','1,00','2,0 / 4,0 / 2,0','Topo','Ouro IV · 22 PDL'],
    ['normal',3,'67%','3,00','6,0 / 3,0 / 3,0','Meio','Prata I · 90 PDL'],
    ['aram',6,'83%','5,00','6,0 / 3,0 / 9,0','Howling Abyss · ARAM','Prata I · 90 PDL']]) {
     const beforePrefetch=await page.evaluate(()=>prefetchCalls.length);
     await page.locator('#home-tab-'+queue).click();
     assert.equal(await page.evaluate(()=>prefetchCalls.length),beforePrefetch+1);
     assert.equal(await page.evaluate(()=>prefetchCalls.at(-1).id),'fixture');
     assert.equal(await page.evaluate(()=>prefetchCalls.at(-1).start),true);
     assert.deepEqual(await page.evaluate(()=>prefetchCalls.at(-1).ids),await page.evaluate(()=>homeMatchRows(homeMatchData.matches,'fixture').map(row=>row.match_id)));
     assert.equal(await page.locator('#home-tab-'+queue).getAttribute('aria-selected'),'true');
     assert.equal(await page.locator('#home-total').innerText(),String(total));
     assert.equal(await page.locator('#home-win-rate').innerText(),wr);
     assert.equal(await page.locator('#home-kda').innerText(),kda);
     assert.equal((await page.locator('#home-kda-bars .dv-mini-value').allTextContents()).join(' / '),average);
     assert.equal(await page.locator('#home-role-name').innerText(),position);
     assert.equal(await page.locator('#home-profile-rank-label').innerText(),rank);
     assert.equal(await page.locator('#home-match-list > .dv-match').count(),total);
     assert.equal(await page.locator('#home-profile-level').innerText(),'958');
     if(queue==='aram')assert.doesNotMatch(await page.locator('#home-role-sample').innerText(),/posição|rota|insuficiente/);
     if(queue==='aram'){const labels=await page.locator('#home-match-list .dv-result>span').allTextContents();assert.equal(labels.filter(x=>x==='ARAM').length,3);assert.equal(labels.filter(x=>x==='ARAM: Caos').length,3);}
   }
   await page.locator('#home-tab-all').click();assert.equal(await page.locator('#home-total').innerText(),'16');
   assert.match(await page.locator('#home-win-caption').innerText(),/10V.*6D/);
   assert.equal(await page.locator('#home-win-caption .dv-record-win').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
   assert.equal(await page.locator('#home-win-caption .dv-record-loss').evaluate(n=>getComputedStyle(n).color),'rgb(250, 140, 150)');
   await page.locator('#home-tab-all').focus();await page.keyboard.press('ArrowRight');
   assert.equal(await page.evaluate(()=>document.activeElement.id),'home-tab-solo');
   await page.locator('[data-home-year="2025"]').click();
   assert.deepEqual(await page.evaluate(()=>prefetchCalls.at(-1).ids),['past']);
   assert.equal(await page.locator('#home-total').innerText(),'1');assert.equal(await page.locator('#home-win-rate').innerText(),'0%');
   await page.locator('#home-tab-aram').click();assert.equal(await page.locator('#home-total').innerText(),'—');
   assert.equal(await page.locator('#home-match-list > .dv-match').count(),0);
   assert.deepEqual(await page.evaluate(()=>prefetchCalls.at(-1).ids),[],'recorte vazio não reaproveita partidas anteriores');
   assert.equal(await page.evaluate(()=>requests),0);
   // Full SQLite-derived aggregates must not be replaced by the small trend sample.
   await page.evaluate(()=>{
    homeYearSelection='all';const empty={count:0,wins:0,kills:0,deaths:0,assists:0,sample:[],favorites:[],best:[],kda:null,winRate:null};
    const solo={...empty,count:120,wins:60,kills:600,deaths:240,assists:840,kda:6,winRate:50,sample:[{profile_id:'fixture',queue_id:420,created_at:'2026-06-01T12:00:00Z',result:'win'}]};
    homeFullHistory={profile_id:'fixture',stored_count:120,groups:{all:{...solo,queueCounts:{'Ranqueada Solo/Duo':120}},solo,flex:empty,normal:empty,aram:empty,other:empty}};
    activateHomeQueue('solo');
   });
   assert.equal(await page.locator('#home-total').innerText(),'120');assert.equal(await page.locator('#home-kda').innerText(),'6,00');
   assert.equal((await page.locator('#home-kda-bars .dv-mini-value').allTextContents()).join(' / '),'5,0 / 2,0 / 7,0');
   await page.evaluate(()=>{delete homeRankData.entries.RANKED_FLEX_SR;activateHomeQueue('flex')});
   assert.equal(await page.locator('#home-profile-rank-label').innerText(),'Não ranqueado');
   assert.equal(await page.locator('#home-rank-progress-track').count(),0);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   for(const card of await page.locator('#home-stats-matrix > article').all())assert.equal(await card.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.51: cliques/teclado reais, cinco modos, ano + fila, KPIs/médias/lista/posição, ARAM sem lane, Flex, resumo completo/cache e 1440/800/480px; zero chamadas de API.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
