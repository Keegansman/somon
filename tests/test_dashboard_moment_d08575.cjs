'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const markup=html.slice(html.indexOf('<div id="home-real"'),html.indexOf('<div id="home-preview"'));
const modal=html.slice(html.indexOf('<dialog id="evolution-explorer"'),html.indexOf('</dialog>',html.indexOf('<dialog id="evolution-explorer"'))+9);
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try{for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1000},timezoneId:'UTC'}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>r.abort());
  await page.setContent('<main class="home-view" style="padding:12px;width:100%;box-sizing:border-box">'+markup+'</main>'+modal);await page.addStyleTag({content:css});
  await page.addScriptTag({content:`
   const $=id=>document.getElementById(id),setText=(id,text)=>$(id).textContent=text;
   function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
   let selected='p',riotAccounts={},homeMatchProfile='p',homeFullHistory=null,homeQueueSelection='all',homeYearSelection='all';
   let evolutionSerial=0,evolutionQueue='all',evolutionPeriod=10,evolutionData=null,evolutionProfile=null,evolutionKey='',evolutionLoading=false;
   let evoExplorerProfile=null,evoExplorerData=null,opened=0,holdSolo=false,releaseSolo=null;
   const requests=[],prefetch=[];
   function selectedRiotProfile(){return {id:selected}}
   function renderHomeMatches(){}function loadHomeRank(){}function refreshHomeDetails(id,rows,start){prefetch.push({id,start})}function homeMatchRows(rows){return rows}
   function homeMatchDate(v){return new Date(v).toLocaleDateString('pt-BR')}
   ${cut('  function reliableHomeTimestamp(', '  function homeSituation(')}
   ${cut('  function homeQueueCategory(', '  function homeFilteredSample(')}
   const pattern=['win','win','win','win','loss','win','win','win','loss','loss'];
   let homeMatchData={matches:pattern.map((result,i)=>({profile_id:'p',match_id:'BR1_'+i,champion:'Ahri',completed:true,queue_id:420,result,created_at:'2026-11-'+String(i+1).padStart(2,'0')+'T12:00:00Z'}))};
   function sample(queue,period){return {profile_id:'p',queue,period,current:{count:period,wins:period*.7,losses:period*.3,win_rate:70,kda_available:true,kda:3.5,deaths:10},previous:{count:period,win_rate:50},results:Array.from({length:period},(_,i)=>({result:pattern[i%10],created_at:new Date(Date.UTC(2026,9,1+i)).toISOString()})),streak:{result:'loss',count:2},longest:{result:'loss',count:12},analyzed_for_streak:100}}
   function api(url){requests.push(url);const args=new URLSearchParams(url.split('?')[1]),queue=args.get('queue'),period=Number(args.get('period'));if(holdSolo&&queue==='solo')return new Promise(resolve=>releaseSolo=()=>resolve(sample(queue,period)));return Promise.resolve(sample(queue,period))}
   function evolutionExplorerTab(tab){$('evo-overview').hidden=tab!=='overview'}function loadEvolutionExplorer(){opened++}
   ${cut('  function openEvolutionExplorer(', '  function homeVictoryRecord(')}
   ${cut('  function homeVictoryRecord(', '  function changeHomeBackfill(')}
   ${cut('  function activateHomeQueue(', '  $("home-preview-toggle").addEventListener')}
   ${cut('  document.querySelectorAll("[data-evolution-period]")', '  $("home-mastery-open").addEventListener')}
   $('evolution-explorer-open').addEventListener('click',openEvolutionExplorer);$('evo-close').addEventListener('click',()=>{$('evolution-explorer').close();$('evolution-explorer-open').focus()});
   loadHomeEvolution();
  `});
  await page.waitForFunction(()=>!evolutionLoading&&evolutionData!==null);
  assert.equal(await page.locator('.home-moment h2').innerText(),'Seu momento atual');
  assert.equal(await page.locator('.home-moment select').count(),0);
  assert.equal(await page.locator('.home-moment #evolution-chart').count(),0);
  assert.equal(await page.locator('#evolution-record').innerText(),'7V – 3D');
  assert.equal(await page.locator('#evolution-compare').innerText(),'↑ +20% vs. 10 anteriores');
  assert.equal(await page.locator('#evolution-record-bar i').evaluate(n=>n.style.width),'70%');
  assert.equal(await page.locator('#evolution-win').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
  assert.equal(await page.locator('#evolution-kda').evaluate(n=>getComputedStyle(n).color),'rgb(245, 179, 1)');
  assert.deepEqual(await page.locator('#evolution-segments > span').allTextContents(),['V','V','V','V','D','V','V','V','D','D']);
  assert.match(await page.locator('#evolution-segments > span').first().getAttribute('title'),/Vitória.*01\/10\/2026/);
  assert.equal(await page.locator('#evolution-current').innerText(),'2 derrotas seguidas');
  assert.equal(await page.locator('#evolution-longest').innerText(),'🏆 4 vitórias seguidas','recorde não transforma maior série de derrotas em vitórias');
  const proof=await page.evaluate(()=>{const input=homeMatchData.matches.slice().reverse(),before=JSON.stringify(input),record=homeVictoryRecord([...input,{...input[0],profile_id:'other',result:'win'}],'p','solo');return {record,unchanged:before===JSON.stringify(input),empty:homeVictoryRecord(input,'p','aram')}});
  assert.deepEqual(proof,{record:{count:4,total:10},unchanged:true,empty:{count:0,total:0}});

  for(const queue of ['solo','flex','normal','aram','all']){
   await page.locator('#home-tab-'+queue).click();await page.waitForFunction(q=>!evolutionLoading&&evolutionData?.queue===q,queue);
   assert.match(await page.evaluate(()=>requests.at(-1)),new RegExp('queue='+queue+'&period=10'));
  }
  for(const period of [20,50,10]){
   await page.locator('[data-evolution-period="'+period+'"]').click();await page.waitForFunction(p=>!evolutionLoading&&evolutionData?.period===p,period);
   assert.equal(await page.locator('[data-evolution-period="'+period+'"]').getAttribute('aria-pressed'),'true');
   assert.equal(await page.locator('#evolution-results-title').innerText(),'Últimas '+period+' partidas');
   assert.equal(await page.locator('#evolution-segments > span').count(),period);
   for(const node of await page.locator('.home-moment,.home-moment .evolution-card,#evolution-segments').all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
  }
  assert.equal(await page.locator('.home-moment .evolution-grid').evaluate(n=>getComputedStyle(n).gridTemplateColumns.split(' ').length),width>860?2:1);
  await page.evaluate(()=>{holdSolo=true});await page.locator('#home-tab-solo').click();await page.waitForFunction(()=>releaseSolo!==null);
  assert.equal(await page.locator('#evolution-win').innerText(),'—','sem dados antigos durante troca');
  await page.locator('#home-tab-flex').click();await page.waitForFunction(()=>!evolutionLoading&&evolutionData?.queue==='flex');await page.evaluate(()=>releaseSolo());
  assert.equal(await page.evaluate(()=>evolutionData.queue),'flex');
  await page.locator('#evolution-explorer-open').focus();await page.keyboard.press('Enter');
  assert.equal(await page.locator('#evolution-explorer').evaluate(n=>n.open),true);assert.equal(await page.locator('#evo-queue').inputValue(),'flex');assert.equal(await page.evaluate(()=>opened),1);
  await page.locator('#evo-close').click();assert.equal(await page.evaluate(()=>document.activeElement.id),'evolution-explorer-open');
  await page.evaluate(()=>{evolutionData.previous.win_rate=90;renderHomeEvolution()});assert.equal(await page.locator('#evolution-compare').innerText(),'↓ -20% vs. 10 anteriores');
  await page.evaluate(()=>{evolutionData.previous.win_rate=70;renderHomeEvolution()});assert.equal(await page.locator('#evolution-compare').innerText(),'Estável vs. 10 anteriores');
  await page.evaluate(()=>{evolutionData.current={count:0,wins:0,losses:0,win_rate:null};evolutionData.results=[];evolutionData.previous=null;renderHomeEvolution()});
  assert.match(await page.locator('#evolution-segments').innerText(),/Nenhuma partida/);assert.equal(await page.locator('#evolution-win').innerText(),'—');
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.75: fila global/10-20-50, leitura V-D/KDA/tendência/barra, recorde de vitórias, modal/teclado, resposta antiga, vazio e 1440/800/480px.');
 }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
