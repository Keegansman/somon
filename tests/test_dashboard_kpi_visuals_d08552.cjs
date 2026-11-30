'use strict';
// Rich KPI graphs: isolated DOM, dated fixtures and blocked external traffic.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a))),markup=html.slice(html.indexOf('<div id="home-real"'),html.indexOf('<div id="home-preview"'));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  for(const width of [1440,800,480]) {
   const page=await browser.newPage({viewport:{width,height:1400},timezoneId:'UTC'}),errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',r=>r.abort());await page.setContent('<main class="home-view" style="padding:12px;width:100%;box-sizing:border-box">'+markup+'</main>');await page.addStyleTag({content:css});
   await page.addScriptTag({content:`
    const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
    function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
    const championNameKey=n=>n.toLowerCase(),championCatalogEntry=()=>null,championPortrait=()=>element('span');
    function selectedRiotProfile(){return {id:'fixture'}}function homeMatchDate(value){return value.slice(0,10)}
    let homeYearSelection='2026',homeYearKey='',homeQueueSelection='all',homeMatchProfile='fixture',homeMatchLoading=false,homeFullHistory=null,riotAccounts={},homeRankProfile=null,homeRankData=null,homeRankLoading=false;
    function renderHomeSituation(data,profile){renderHomeProfileRank(profile)}
    ${cut('  function aggregateHomeMatches(', '  function clearHomeRank(')}
    ${cut('  function renderHomeAggregates(', '  function clearHomeMatches(')}
    ${cut('  function homePrimaryRole(', '  function homeMatchQueue(')}
    ${cut('  function homePeriodMatches(', '  // Bounded recovery for modal assets only')}
    function refreshHomeDetails(){} // Network preparation is covered by the dedicated prefetch tests.
    function renderHomeMatches(){refreshHomeProfileRole();renderHomeAggregates()}
    function loadHomeRank(){}
    ${cut('  function activateHomeQueue(', '  $("home-preview-toggle").addEventListener')}
    const row=(id,queue,role,result,day=1,year=2026)=>({match_id:id,profile_id:'fixture',champion:'Ahri',champion_id:103,completed:true,queue_id:queue,role,result,kills:2,deaths:1,assists:4,duration:0,created_at:year+'-06-'+String(day).padStart(2,'0')+'T12:00:00Z'});
    const roles=['TOP','TOP','TOP','JUNGLE','JUNGLE','JUNGLE','JUNGLE','JUNGLE','MIDDLE','MIDDLE','BOTTOM','UTILITY'];
    let homeMatchData={matches:roles.map((role,i)=>row('solo'+i,420,role,i<7||i>=10?'win':'loss',i+1))};
    homeMatchData.matches[0].duration=1200;homeMatchData.matches[1].duration=1500;
    for(let i=0;i<3;i++){const r=row('aram'+i,450,'TOP',i<2?'win':'loss',i+13);r.champion=i<2?'Annie':'Ahri';r.champion_id=i<2?1:103;homeMatchData.matches.push(r)}
    homeMatchData.matches.push(row('flex0',440,'TOP','win',16),row('flex1',440,'TOP','loss',17),row('normal',430,'UTILITY','win',18),row('other',1700,'TOP','loss',19),row('past',420,'TOP','win',20,2025));
    const foreign=row('foreign',420,'UTILITY','win');foreign.profile_id='other';homeMatchData.matches.push(foreign);
    renderHomeMatches();
   `});
   const noOverflow=async()=>{
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
    assert.deepEqual(await page.locator('#home-stats-matrix > article,#home-stats-matrix .dv-mini-row').evaluateAll(ns=>ns.filter(n=>n.scrollWidth>n.clientWidth).map(n=>n.textContent)),[]);
   };
   assert.deepEqual(errors,[]);await noOverflow();
   assert.equal(await page.locator('#home-total').innerText(),'19');
   assert.equal(await page.locator('#home-volume-chart .dv-mini-row').count(),4);
   assert.equal(await page.locator('#home-volume-chart .dv-mini-label').last().innerText(),'Outros');
   const shares=await page.locator('#home-volume-chart .dv-mini-fill').evaluateAll(nodes=>nodes.map(n=>parseFloat(n.style.width)));
   assert(Math.abs(shares.reduce((a,b)=>a+b,0)-100)<.001);
   await page.locator('#home-tab-solo').click();
   await noOverflow();
   assert.equal(await page.locator('#home-win-rate').innerText(),'75%');
   assert.deepEqual((await page.locator('#home-win-arc').getAttribute('stroke-dasharray')).split(' ').map(Number),[75,25]);
   assert.equal(await page.locator('#home-win-arc').getAttribute('pathLength'),'100');
   assert.equal(await page.locator('#home-recent-form .dv-form-pill').count(),10);
   assert.equal(await page.locator('#home-recent-form .is-win').count(),7);
   assert.equal(await page.locator('#home-recent-form .is-loss').count(),3);
   assert.deepEqual(await page.locator('#home-kda-bars .dv-mini-value').allTextContents(),['2,0','1,0','4,0']);
   assert.deepEqual(await page.locator('#home-kda-bars .dv-mini-fill').evaluateAll(nodes=>nodes.map(n=>parseFloat(n.style.width))),[50,25,100]);
   assert.equal(await page.locator('#home-total-caption').innerText(),'~23 min/jogo');
   assert.match(await page.locator('#home-total-caption').getAttribute('title'),/2 partidas/);
   assert.equal(await page.locator('#home-volume-chart .dv-volume-share').innerText(),'12 de 19 jogos');
   assert.equal(await page.locator('#home-volume-chart .dv-volume-streak').innerText(),'Maior série: 7V');
   assert.deepEqual(await page.locator('#home-lane-chart .dv-mini-label').allTextContents(),['Topo','Selva','Meio','Atirador','Suporte']);
   assert.deepEqual(await page.locator('#home-lane-chart .dv-mini-value').allTextContents(),['3 · 25%','5 · 42%','2 · 17%','1 · 8%','1 · 8%']);
   assert.equal(await page.locator('#home-lane-chart .is-primary .dv-mini-label').innerText(),'Selva');
   assert(Math.abs(parseFloat(await page.locator('#home-lane-chart .is-primary .dv-mini-fill').evaluate(n=>n.style.width))-100*5/12)<.001);
   await page.evaluate(()=>{homeMatchData.matches.find(row=>row.match_id==='aram0').champion_id=null});
   await page.locator('#home-tab-aram').click();
   assert.equal(await page.locator('#home-role-name').innerText(),'Howling Abyss · ARAM');
   assert.equal(await page.locator('#home-lane-chart').isVisible(),false);
   assert.match(await page.locator('#home-aram-detail').innerText(),/2 campeões.*2V · 1D.*KDA 6,00/s);
   await noOverflow();
   const rate=(await page.locator('#home-win-arc').getAttribute('stroke-dasharray')).split(' ').map(Number);
   assert(Math.abs(rate[0]-200/3)<1e-10); // Exact fraction, not rounded display percentage.
   await page.locator('#home-tab-solo').click();
   await page.evaluate(()=>{homeMatchData.matches.push({...homeMatchData.matches[0],match_id:'undated',created_at:'missing',duration:-1});homeYearSelection='all';renderHomeMatches()});
   assert.equal(await page.locator('#home-recent-form .dv-form-pill').count(),10);
   assert.equal(await page.locator('#home-volume-chart .dv-volume-streak').innerText(),'Sequência indisponível');
   await page.evaluate(()=>{homeYearSelection='2024';renderHomeMatches()});
   assert.equal(await page.locator('#home-win-arc').getAttribute('stroke-dasharray'),'0 100');
   assert.equal(await page.locator('#home-recent-form .dv-form-pill').count(),0);
   assert.deepEqual(await page.locator('#home-kda-bars .dv-mini-fill').evaluateAll(nodes=>nodes.map(n=>n.style.width)),['0%','0%','0%']);
   assert.equal(await page.locator('#home-total-caption').innerText(),'Duração indisponível');
   // Truncated raw rows must never be presented as full-cache duration/streak coverage.
   await page.evaluate(()=>{
    homeYearSelection='all';homeMatchData.matches=homeMatchData.matches.filter(row=>row.match_id.startsWith('solo'));const empty={count:0,wins:0,kills:0,deaths:0,assists:0,sample:[],favorites:[],best:[],kda:null,winRate:null};
    const solo={...empty,count:120,wins:60,kills:240,deaths:120,assists:480,kda:6,winRate:50};
    homeFullHistory={profile_id:'fixture',groups:{all:{...solo,queueCounts:{}},solo,flex:empty,normal:empty,aram:empty,other:empty}};renderHomeMatches();
   });
   assert.equal(await page.locator('#home-total').innerText(),'120');assert.equal(await page.locator('#home-win-arc').getAttribute('stroke-dasharray'),'50 50');
   assert.equal(await page.locator('#home-volume-coverage').innerText(),'Amostra: 12/120');
   assert.equal(await page.locator('#home-lane-coverage').innerText(),'Amostra: 12/120');
   const boxes=await page.locator('#home-stats-matrix > article').evaluateAll(ns=>ns.map(n=>({h:n.getBoundingClientRect().height,overflow:n.scrollWidth>n.clientWidth})));
   assert(boxes.every(b=>Math.abs(b.h-boxes[0].h)<1&&!b.overflow));
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   await page.emulateMedia({reducedMotion:'reduce'});assert.equal(await page.locator('#home-win-arc').evaluate(n=>getComputedStyle(n).animationName),'none');
   assert.deepEqual(await page.locator('#home-win-ring').evaluate(n=>{const r=n.getBoundingClientRect();return [r.width,r.height]}),[94,94]);
   assert.equal(await page.locator('#home-win-rate').evaluate(n=>getComputedStyle(n).fontSize),'24px');
   assert.equal(await page.locator('#home-win-rate').evaluate(n=>getComputedStyle(n).fontWeight),'700');
   assert.equal(await page.locator('#home-kda-bars .dv-mini-row').first().evaluate(n=>getComputedStyle(n).fontSize),'12px');
   assert.equal(await page.locator('#home-lane-chart .dv-mini-row').first().evaluate(n=>getComputedStyle(n).fontSize),'11.5px');
   assert.equal(await page.locator('.dv-mini-value').first().evaluate(n=>getComputedStyle(n).fontWeight),'600');
   assert.equal(await page.locator('.dv-mini-track').first().evaluate(n=>getComputedStyle(n).height),'5px');
   assert.equal(await page.locator('#home-total-caption').evaluate(n=>getComputedStyle(n).fontSize),'11.5px');
   assert.equal(await page.locator('#home-recent-form .dv-form-pill').first().evaluate(n=>getComputedStyle(n).height),'14px');
   // Layout stress with three-digit lane counts, not just tiny fixtures.
   await page.evaluate(()=>{
    homeFullHistory=null;homeMatchData.matches=Array.from({length:533},(_,i)=>({...row('large'+i,420,'JUNGLE',i%2?'win':'loss'),created_at:new Date(Date.UTC(2026,0,1)+i*3600000).toISOString()}));renderHomeMatches();
   });
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   const overflowing=await page.locator('#home-stats-matrix .dv-mini-row,#home-stats-matrix > article').evaluateAll(ns=>ns.filter(n=>n.scrollWidth>n.clientWidth).map(n=>({cls:n.className,text:n.textContent})));
   assert.deepEqual(overflowing,[]);
   assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.52/D08.5.53: fontes e donut ampliados, contagem 533, donut exato 0/50/75/66,66%, forma 10, barras KDA, duração/filas/série, cinco rotas, ARAM, datas ausentes/cache parcial, alturas e 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
