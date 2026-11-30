'use strict';
// Style C uses real DOM and synthetic local state only; all network is blocked.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const markup=html.slice(html.indexOf('<div id="home-real"'),html.indexOf('<div id="home-preview"'));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {
  for(const width of [1440,800,480]) {
   const page=await browser.newPage({viewport:{width,height:1200},timezoneId:'UTC'}),errors=[];page.on('pageerror',e=>errors.push(e.message));
   await page.route('**/*',r=>r.abort());await page.setContent('<main class="home-view" style="padding:12px;width:100%;box-sizing:border-box">'+markup+'</main>');await page.addStyleTag({content:css});
   await page.addScriptTag({content:`
    const $=id=>document.getElementById(id),setText=(id,t)=>$(id).textContent=t;
    function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
    const championNameKey=name=>name.toLowerCase(),championCatalogEntry=p=>Number.isSafeInteger(p.champion_id)?{id:p.champion_id,name:'Campeão '+p.champion_id}:null,championPortrait=()=>element('span','champion-portrait');
    const selectedRiotProfile=()=>({id:'fixture'}),homeMatchDate=date=>date.slice(0,10);
    let riotAccounts={},homeMatchProfile='fixture',homeMatchLoading=false,homeFullHistory=null,homeYearSelection='all',homeYearKey='';
    let homeBackfill=null,homeDetails={},homeMatchSerial=0,homeMasteryProfile='fixture',homeMasteryData=null;const recoveryCalls=[];function api(url,options){recoveryCalls.push({url,options});return Promise.resolve({})}function syncHomeMatches(){}
    let homeQueueSelection='all';let homeRankProfile='fixture',homeRankLoading=false,homeRankData=null;
    const match=(id,year,role,result)=>({profile_id:'fixture',match_id:id,completed:true,champion:'Ahri',queue_id:420,role,result,kills:4,deaths:2,assists:2,created_at:year+'-06-01T12:00:00Z'});
    let homeMatchData={matches:[match('a',2026,'JUNGLE','win'),match('b',2026,'JUNGLE','win'),match('c',2026,'JUNGLE','loss'),match('d',2025,'TOP','win'),match('e',2025,'TOP','loss'),match('f',2025,'TOP','loss')]};
    ${cut('  function renderHomeRank(', '  function renderHomeAggregates()')}
    ${cut('  function aggregateHomeMatches(', '  function clearHomeRank(')}
    ${cut('  function renderHomeAggregates(', '  function clearHomeMatches(')}
    ${cut('  function homePrimaryRole(', '  function homeMatchQueue(')}
    ${cut('  function homeMatchQueue(', '  function homeMatchKda(')}
    ${cut('  function renderHomeMastery(', '  function loadHomeMastery(')}
    ${cut('  function changeHomeBackfill(', '  function selectedRiotProfile(')}
    $('home-backfill-action').addEventListener('click',changeHomeBackfill);
    function rank(tier,division,lp){homeRankData={state:'ready',has_cache:true,entries:{RANKED_SOLO_5x5:{tier,division,lp}}};renderHomeProfileRank({id:'fixture'})}
    function paint(year){homeYearSelection=year;renderHomeAggregates();refreshHomeProfileRole();renderHomeSituation(homeDashboardData(homeMatchData.matches,"fixture",null),{id:"fixture"},homeMatchData)}
    rank('SILVER','I',90);paint('all');
    $('home-profile-name').textContent='Nome de perfil longo para leitura';$('home-profile-tag').textContent='#TAG';$('home-profile-region').textContent='BR1';$('home-profile-level').hidden=false;$('home-profile-level').textContent='958';
   `});
   assert.deepEqual(errors,[]);
   assert.equal(await page.locator('#home-real .dv-summary-master > *').count(),2);
   assert.equal(await page.locator('#home-stats-matrix > article').count(),4);
   assert.equal(await page.locator('#home-profile-card #home-current-trend').count(),1);
   assert.equal(await page.locator('#home-profile-favorite').count(),0);
   assert.equal(await page.locator('#home-profile-card').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),width>800?2:1);
   const left=await page.locator('.dv-profile-left').boundingBox(),right=await page.locator('.dv-profile-performance').boundingBox();
   if(width>800){assert(right.x>=left.x+left.width+11);assert(Math.abs(left.height-right.height)<1);}
   else assert(right.y>=left.y+left.height+11);

   assert.equal(await page.locator('.dv-current-real .dv-situation-performance').count(),0);
   assert.equal(await page.locator('#home-real .dv-current-real').count(),0);
   assert.equal(await page.locator('#home-real .home-secondary-grid > section').count(),2);
   assert.equal(await page.locator('#home-real .home-secondary-grid').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),width>1050?2:1);
   assert.equal(await page.locator('#home-profile-card #home-backfill-action').count(),1);
   assert.equal(await page.locator('#home-profile-card #home-current-last').count(),1);
   assert.equal(await page.locator('#home-real .dv-profile-compat').isVisible(),false);
   assert.equal(await page.locator('#home-profile-card .dv-profile-account').evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   assert.equal(await page.locator('#home-current-trend').evaluate(n=>n.getBoundingClientRect().height),140);
   assert.equal(await page.locator('#home-profile-rank-fallback').evaluate(n=>n.getBoundingClientRect().width),72);
   assert.equal(await page.locator('#home-profile-card').evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   assert.equal(await page.locator('#home-queue-panel').evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   const bounds=await page.locator('#home-profile-card').boundingBox(),lower=await page.locator('#home-queue-panel').boundingBox();
   assert(lower.y>=bounds.y && lower.y+lower.height<=bounds.y+bounds.height);
   assert.equal(await page.locator('#home-current-trend circle').count(),1);
   // D08.5.73: actual existing mastery/duo renderers in their new containers.
   await page.evaluate(()=>{
    homeMasteryData={has_cache:true,state:'ready',entries:[1,2,3].map(id=>({champion_id:id,level:10+id,points:10000*id,points_to_next:id===1?500:id===2?0:null,last_played:id===1?1795176000000:null}))};renderHomeMastery();
    homeMatchData.cached_teammates={a:['Parceiro#TEST'],b:['Parceiro#TEST'],c:['Parceiro#TEST']};renderFrequentTeammates();
    homeMatchData.stored={last_success:'2026-11-20T12:00:00Z'};
    homeFullHistory={groups:Object.fromEntries(['all','solo','flex','normal','aram','other'].map(q=>[q,aggregateHomeMatches(homeMatchData.matches.filter(row=>q==='all'||homeQueueCategory(row)===q),'fixture')])),profile_id:'fixture',stored_count:545,oldest:'2024-01-01T12:00:00Z',latest:'2026-11-20T12:00:00Z'};
    homeBackfill={profile_id:'fixture',state:'idle',stored_count:545,oldest:homeFullHistory.oldest,latest:homeFullHistory.latest};paint('all');
   });
   assert.equal(await page.locator('#home-profile-sync-summary').innerText(),'✓ Sincronizado · 545 jogos');
   assert.match(await page.locator('#home-profile-coverage').innerText(),/01\/01\/2024.*20\/11\/2026/);
   assert.equal(await page.locator('#home-current-last').innerText(),'20/11/2026');
   assert.equal(await page.locator('.home-secondary-grid .dv-mastery-card').count(),3);
   for(const card of await page.locator('#home-mastery-cards .dv-mastery-card').all()){
    assert.equal(await card.evaluate(n=>getComputedStyle(n).borderRadius),'10px');
    assert.ok((await card.boundingBox()).height>=220);
    assert.equal(await card.locator('.dv-mastery-name').evaluate(n=>getComputedStyle(n).fontSize),'16px');
    assert.equal(await card.locator('.dv-mastery-points').evaluate(n=>getComputedStyle(n).fontSize),'13.5px');
    assert.equal(await card.locator('.dv-mastery-level-value').evaluate(n=>getComputedStyle(n).fontSize),'16px');
    assert.equal(await card.locator('.dv-mastery-level-value').evaluate(n=>getComputedStyle(n).fontWeight),'900');
    assert.equal(await card.locator('.dv-mastery-level-caption').innerText(),'NV');
    assert.match(await card.locator('.dv-mastery-medallion').evaluate(n=>getComputedStyle(n).clipPath),/polygon/);
    assert.equal(await card.locator('.dv-mastery-art img').count(),1);
    assert.match(await card.locator('.dv-mastery-art img').getAttribute('src'),/assets\/game\/champion-portrait\/[123]\.jpg$/);
    assert.equal(await card.locator('.dv-mastery-art img').evaluate(n=>getComputedStyle(n).objectFit),'cover');
    assert.equal(await card.locator('.dv-mastery-art img').evaluate(n=>getComputedStyle(n).objectPosition),'50% 20%');
    assert.match(await card.locator('.dv-mastery-art').evaluate(n=>getComputedStyle(n,'::after').backgroundImage),/linear-gradient/);
    assert.equal(await card.locator('.dv-mastery-art').evaluate(n=>getComputedStyle(n).position),'absolute');
    assert.equal(await card.locator('.dv-mastery-last').evaluate(n=>getComputedStyle(n).borderTopWidth),'1px');
   }
   assert.equal(await page.locator('#home-mastery-cards .dv-mastery-position').allTextContents().then(x=>x.join(',')),'#1,#2,#3');
   assert.equal(await page.locator('#home-mastery-cards .dv-mastery-card').first().evaluate(n=>getComputedStyle(n).borderColor),'rgba(245, 179, 1, 0.55)');
   assert.deepEqual(await page.locator('#home-mastery-cards .dv-mastery-progress-labels span:first-child').allTextContents(),['Faltam 500 pts','Faltam 0 pts','Progresso indisponível']);
   assert.equal(await page.locator('#home-mastery-cards [aria-valuenow]').count(),0,'sem percentual inventado');
   await page.locator('#home-mastery-cards .dv-mastery-art img').first().dispatchEvent('error');assert.equal(await page.locator('#home-mastery-cards .dv-mastery-art img').first().evaluate(n=>n.hidden),true,'falha de arte usa fundo local neutro e preserva os dados');
   assert.match(await page.locator('#home-mastery-cards .dv-mastery-last').first().innerText(),/Última partida:/);
   await page.evaluate(()=>{const list=$('home-frequent-list');for(let i=0;i<4;i++)list.append(list.firstElementChild.cloneNode(true));});
   const gridBox=await page.locator('#home-mastery-cards').boundingBox(),panelBox=await page.locator('.home-secondary-grid .dv-mastery').boundingBox();
   assert.ok(Math.abs(gridBox.y+gridBox.height-(panelBox.y+panelBox.height-17))<2,'grid preenche a base do painel');
   if(width>1050)for(const card of await page.locator('#home-mastery-cards .dv-mastery-card').all())assert.ok(Math.abs((await card.boundingBox()).height-gridBox.height)<1,'cards ocupam a altura disponível ao lado dos duos');
   await page.evaluate(()=>renderFrequentTeammates());

   assert.equal(await page.locator('.home-secondary-grid .frequent-ally').count(),1);
   assert.match(await page.locator('.home-secondary-grid .frequent-ally').innerText(),/2V.*1D.*3 jogos/s);
   assert.equal(await page.locator('.home-secondary-grid .frequent-record-bar i').evaluate(n=>Math.round(parseFloat(n.style.width))),67);
   const structure=await page.evaluate(()=>{const a=document.querySelector('.home-content-grid'),b=document.querySelector('.home-secondary-grid'),c=document.querySelector('#home-real .evolution-section');return {before:a.compareDocumentPosition(b)&Node.DOCUMENT_POSITION_FOLLOWING,after:b.compareDocumentPosition(c)&Node.DOCUMENT_POSITION_FOLLOWING}});
   assert.ok(structure.before&&structure.after);
   const mastery=await page.locator('.home-secondary-grid .dv-mastery').boundingBox(),frequent=await page.locator('.home-secondary-grid .dv-frequent-panel').boundingBox();
   if(width>1050){assert.ok(Math.abs(mastery.width/frequent.width-1.65)<.02);assert.ok(Math.abs(mastery.y-frequent.y)<1);}else assert.ok(frequent.y>=mastery.y+mastery.height);
   await page.locator('#home-backfill-action').click();
   assert.equal(await page.evaluate(()=>recoveryCalls.at(-1).url),'/api/riot/history-backfill');
   assert.deepEqual(await page.evaluate(()=>recoveryCalls.at(-1).options.body),{profile_id:'fixture',action:'start'});
   await page.evaluate(()=>{homeBackfill.state='running';paint('all')});
   await page.locator('#home-backfill-action').click();assert.equal(await page.evaluate(()=>recoveryCalls.at(-1).options.body.action),'pause');
   await page.evaluate(()=>{homeMatchData.sync={profile_id:'fixture',running:true,examined:123};paint('all')});
   assert.equal(await page.locator('#home-profile-sync-summary').innerText(),'Sincronizando · 123 analisadas');
   await page.evaluate(()=>renderRiotSyncProgress({profile_id:'fixture',sync:{profile_id:'fixture',running:true,processed:321}}));
   assert.equal(await page.locator('#home-profile-sync-summary').innerText(),'Sincronizando · 321 analisadas');
   assert.equal(await page.locator('#home-profile-card #home-riot-progress').isVisible(),true);
   await page.evaluate(()=>renderRiotSyncProgress({profile_id:'fixture',sync:{profile_id:'fixture',running:false,state:'complete',stored_count:546}}));
   assert.equal(await page.locator('#home-profile-sync-summary').innerText(),'✓ Sincronizado · 546 jogos');

   await page.evaluate(()=>{homeMatchData.sync={};homeMatchData.stored={last_error:'offline'};paint('all')});
   assert.equal(await page.locator('#home-profile-sync-summary').innerText(),'Sincronização indisponível');
   await page.locator('.dv-profile-sync-details summary').click();assert.match(await page.locator('#home-current-sync-detail').innerText(),/Riot indisponível/);
   for(const node of await page.locator('#home-profile-card,.home-secondary-grid,.dv-mastery-card,.dv-frequent-panel,#home-real .evolution-section').all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   const ids=await page.locator('[id]').evaluateAll(nodes=>nodes.map(n=>n.id));assert.equal(new Set(ids).size,ids.length,'IDs movidos não são duplicados');
   await page.evaluate(()=>{homeBackfill=null;homeFullHistory=null;homeMatchData.stored={};homeMatchData.sync={}});


   assert.deepEqual(await page.locator('#home-stats-matrix .dv-kpi-label').allTextContents(),['Taxa de vitória','KDA agregado','Volume de partidas','Posição / Modo']);
   assert.equal(await page.locator('#home-rank-current-label').innerText(),'Prata I · 90 PDL');
   assert.equal(await page.locator('#home-rank-target-label').innerText(),'Faltam 10 PDL para Ouro IV');
   assert.equal(await page.locator('#home-rank-progress-track').count(),0);
   const profile=await page.locator('#home-profile-card').boundingBox(),matrix=await page.locator('#home-stats-matrix').boundingBox();
   if(width>1100){assert(matrix.x>=profile.x+profile.width+13);assert(Math.abs(matrix.y-profile.y)<1);assert(Math.abs(matrix.height-profile.height)<1)}
   else assert(matrix.y>=profile.y+profile.height+13);
   const cells=await page.locator('#home-stats-matrix > article').evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height}}));
   assert(Math.abs(cells[0].y-cells[1].y)<1&&Math.abs(cells[2].y-cells[3].y)<1);
   assert(Math.abs(cells[0].w-cells[1].w)<1&&Math.abs(cells[0].h-cells[2].h)<1);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   await page.evaluate(()=>paint('2026'));
   assert.equal(await page.locator('#home-total').innerText(),'3');assert.equal(await page.locator('#home-win-rate').innerText(),'67%');assert.equal(await page.locator('#home-kda').innerText(),'3,00');
   assert.equal(await page.locator('#home-role-name').innerText(),'Selva');assert.match(await page.locator('#home-role-sample').innerText(),/100% · 3 partidas/);
   await page.evaluate(()=>paint('2025'));
   assert.equal(await page.locator('#home-total').innerText(),'3');assert.equal(await page.locator('#home-win-rate').innerText(),'33%');assert.equal(await page.locator('#home-role-name').innerText(),'Topo');
   assert.match(await page.locator('#home-rank-progression-source').innerText(),/Solo\/Duo · Riot/);
   assert.equal(await page.locator('#home-profile-level').innerText(),'958');
   for(const [tier,division,lp,target,percent] of [
    ['IRON','IV',0,'Faltam 100 PDL para Ferro III',0],['BRONZE','III',25,'Faltam 75 PDL para Bronze II',25],
    ['SILVER','II',51,'Faltam 49 PDL para Prata I',51],['GOLD','I',99,'Faltam 1 PDL para Platina IV',99],
    ['EMERALD','I',100,'Faltam 100 PDL para Diamante IV',0],['DIAMOND','I',90,'Faltam 10 PDL para Mestre',90],
    ['MASTER',null,450,'Liga Mestre (450 PDL acumulados)',0],['GRANDMASTER',null,700,'Liga Grão-Mestre (700 PDL acumulados)',0],
    ['CHALLENGER',null,900,'Liga Desafiante (900 PDL acumulados)',0]]) {
     await page.evaluate(args=>rank(...args),[tier,division,lp]);
     assert.equal(await page.locator('#home-rank-target-label').innerText(),target);
     assert.equal(await page.locator('#home-rank-progress-track').count(),0);
   }
   await page.evaluate(()=>{homeRankData={state:'ready',has_cache:true,entries:{RANKED_FLEX_SR:{tier:'SILVER',division:'I',lp:90}}};renderHomeProfileRank({id:'fixture'})});
   assert.match(await page.locator('#home-rank-progression-source').innerText(),/Flex/);
   await page.evaluate(()=>{homeRankData={state:'ready',has_cache:true,entries:{}};renderHomeProfileRank({id:'fixture'})});
   assert.equal(await page.locator('#home-rank-progress-fill').count(),0);
   assert.equal(await page.locator('#home-profile-rank-label').innerText(),'Não ranqueado');
   await page.evaluate(()=>renderHomeProfileRank({id:'other'}));assert.equal(await page.locator('#home-rank-target-label').innerText(),'Progressão indisponível');
   await page.evaluate(()=>{homeMatchData={matches:[]};paint('all');renderHomeProfileRank(null)});
   assert.equal(await page.locator('#home-rank-progress-fill').count(),0);assert.equal(await page.locator('#home-total').innerText(),'—');
   // Verify the same structure in the explicitly labelled preview, without live IDs.
   await page.evaluate(content=>{const doc=new DOMParser().parseFromString(content,'text/html'),preview=doc.getElementById('home-preview');preview.hidden=false;document.querySelector('main').append(preview)},html);
   assert.equal(await page.locator('#home-preview .dv-summary-master > *').count(),2);
   assert.equal(await page.locator('#home-preview .dv-kpi-matrix > article').count(),4);
   assert.equal(await page.locator('#home-preview #home-total').count(),0);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
   assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.50/D08.5.57: brasão de 72px/gráfico de saldo no Perfil em 2/1 colunas, sem barra/duplicação, contexto no Perfil e Maestria/duplas em 2/1 colunas (D08.5.73), dois blocos/2x2, real/prévia, ranking Solo/Flex/divisões/Mestre+/neutro, quatro KPIs por ano, nível preservado e 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
