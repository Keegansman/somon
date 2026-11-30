'use strict';
// Offline DOM fixture only: no application, credentials, personal history or Riot traffic.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),css=fs.readFileSync('web/style.css','utf8'),html=fs.readFileSync('web/index.html','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const markup=html.slice(html.indexOf('<div id="home-real"'),html.indexOf('<div id="home-preview"'));
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  try {
    for(const width of [1440,800,480]) {
      const page=await browser.newPage({viewport:{width,height:1100},timezoneId:'America/Sao_Paulo'});
      const errors=[];page.on('pageerror',error=>errors.push(error.message));
      await page.route('**/*',route=>route.abort());
      await page.setContent('<main class="home-view" style="padding:12px;width:100%;box-sizing:border-box">'+markup+'</main>');
      await page.addStyleTag({content:css});
      await page.addScriptTag({content:`
        const $=id=>document.getElementById(id);
        const setText=(id,text)=>$(id).textContent=text;
        function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n;}
        const championNameKey=name=>name.toLowerCase();
        const championCatalogEntry=()=>null;
        const championPortrait=()=>element('span','champion-portrait');
        const roleNames={MIDDLE:'Meio'};
        function selectedRiotProfile(){return {id:'fixture'};}
        function refreshHomeProfileRole(){}
        function renderHomeSituation(){}
        let detailRequests=0;function refreshHomeDetails(){detailRequests++;}
        let homeYearSelection='all',homeYearKey='',homeExpandedMatch=null,homeScoreboard=null,homeScoreboardSerial=0,homeDetails={},homeDetailsState='';
        let homeMatchProfile='fixture',homeMatchLoading=false,homeFullHistory=null;
        const riotAccounts={};
        const row=(id,date,champion,result,kills,deaths,assists)=>({match_id:id,profile_id:'fixture',created_at:date,
          completed:true,champion,result,kills,deaths,assists,queue_id:420,duration:1500,patch:'26.22.1',
          items:[1001,3020,3089,0,0,0,3340]});
        const homeMatchData={matches:[row('one','2026-02-01T12:00:00Z','Ahri','win',6,2,4),
          row('two','2025-07-01T12:00:00Z','Jhin','loss',2,4,2),row('three','2025-03-01T12:00:00Z','Jhin','win',10,2,4),
          row('four','2024-01-01T12:00:00Z','Leona','loss',1,5,8)],sync:{}};
      `+cut('  function homePrimaryRole(', '  function refreshHomeProfileRole(')+cut('  function aggregateHomeMatches(', '  function clearHomeRank(')+
        cut('  function renderHomeAggregates(', '  function clearHomeMatches(')+
        cut('  function homeMatchQueue(', '  function closeHomeScoreboard(')+
        cut('  function renderHomeMatches(', '  function syncHomeMatches(')+`
        window.checkYear=year=>aggregateHomeMatches(homeMatchData.matches,'fixture',year);
        window.detailRequestCount=()=>detailRequests;
        window.progress=sync=>{homeMatchData.profile_id='fixture';homeMatchData.sync=sync;renderHomeMatches();};
        window.partialInventory=()=>homeMatchBuild({patch:'26.22.1',items:[1001,3020,0,0,0,0,3340]},
          {item_slots:[null,null,0,0,0,0]}).querySelectorAll('img').length;
        window.unknownDate=()=>aggregateHomeMatches([{profile_id:'fixture',completed:true,champion:'Ahri',result:'win',
          kills:1,deaths:1,assists:1,created_at:'bad-date'}],'fixture','2025').count;
        window.yearBoundary=()=>aggregateHomeMatches([{profile_id:'fixture',completed:true,champion:'Ahri',result:'win',
          kills:1,deaths:1,assists:1,created_at:'2026-01-01T01:00:00Z'}],'fixture','2025').count;
        renderHomeMatches();
      `});
      assert.deepEqual(errors,[]);
      assert.deepEqual(await page.locator('[data-home-year]').allTextContents(),['Geralzão (Tudo)','2026','2025','2024']);
      assert.equal(await page.locator('#home-total').textContent(),'4');
      assert.equal(await page.locator('#home-win-rate').textContent(),'50%');
      assert.equal(await page.locator('#home-match-list>.dv-match').count(),4);
      assert.equal(await page.locator('#home-match-list .dv-final-slot img').count(),16);
      assert.match(await page.locator('.dv-final-slot img').first().getAttribute('src'),/match-item\/(?:26\.22|current)\/1001\.png(?:\?retry=\d+)?$/);
      assert.equal(await page.getByText('Função indisponível',{exact:true}).count(),0);
      await page.locator('[data-home-year="2025"]').click();
      assert.equal(await page.locator('#home-total').textContent(),'2');
      assert.equal(await page.locator('#home-kda').textContent(),'3,00');
      assert.equal(await page.locator('#home-champions .dv-champion-label strong').first().textContent(),'Jhin');
      assert.equal(await page.locator('#home-match-list>.dv-match').count(),2);
      assert.equal(await page.locator('[data-home-year="2025"]').getAttribute('aria-pressed'),'true');
      await page.locator('[data-home-year="2026"]').click();
      assert.equal(await page.locator('#home-win-rate').textContent(),'100%');
      assert.equal(await page.locator('#home-match-list>.dv-match').count(),1);
      assert.equal(await page.locator('.dv-match-detail .dv-final-items').first().isVisible(),true);
      const empty=await page.evaluate(()=>checkYear('2023'));
      assert.equal(empty.count,0);assert.equal(empty.winRate,null);
      assert.equal(await page.evaluate(()=>partialInventory()),3);
      assert.equal(await page.evaluate(()=>unknownDate()),0);
      assert.equal(await page.evaluate(()=>yearBoundary()),1);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      const slots=page.locator('.dv-final-items').first();
      const box=await slots.boundingBox();assert(box.width>0);
      await page.locator('[data-home-year="all"]').click();
      assert.equal(await page.locator('#home-total').textContent(),'4');
      assert.equal(await page.evaluate(()=>detailRequestCount()),3,'Cada troca de ano agenda o pré-carregamento dos placares visíveis (D08.5.71), sem nova sincronização de histórico');
      await page.evaluate(()=>progress({profile_id:'fixture',running:true,examined:205,current_year:2024,waiting:true}));
      assert.match(await page.locator('#home-match-status').textContent(),/205 partidas analisadas \(ano 2024\).*Aguardando o limite/);
      await page.evaluate(()=>progress({profile_id:'fixture',running:true,examined:205,current_year:2026,current_date:'2026-01-01T01:00:00Z'}));
      assert.match(await page.locator('#home-match-status').textContent(),/ano 2025/);
      await page.evaluate(()=>progress({profile_id:'fixture',running:false,state:'complete',stored_count:4}));
      assert.equal(await page.locator('#home-match-status').textContent(),'Sincronização concluída: 4 partidas armazenadas localmente.');
      await page.close();
    }
    console.log('PASS D08.5.38 DOM: anos, contagem/vitórias/KDA/campeões, inventário final, função ausente e 1440/800/480 px.');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
