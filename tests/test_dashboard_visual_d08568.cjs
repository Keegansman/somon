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
   const page=await browser.newPage({viewport:{width,height:1100}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>{const u=new URL(r.request().url());if(u.pathname.startsWith('/assets/game/champion/')&&u.searchParams.has('retry'))return r.fulfill({status:200,contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aD1sAAAAASUVORK5CYII=','base64')});return r.abort()});
   await page.setContent('<base href="http://fixture.test"><div id="home-champions-explorer"></div><main class="home-view" style="padding:12px;width:100%;box-sizing:border-box">'+markup+'</main>'+modal);await page.addStyleTag({content:css});
   await page.addScriptTag({content:`
    const $=id=>document.getElementById(id),setText=(id,text)=>$(id).textContent=text;
    function element(tag,cls='',text=''){const n=document.createElement(tag);n.className=cls;n.textContent=text;return n}
    const gameAsset=url=>url,numeric=value=>typeof value==='number'?value:null;
    let state={champion_icons:{version:'16.23.1',available:false,ready:0,champions:[]}};
    ${cut('  function championNameKey(', '  function renderOwnChampionPortrait(')}
    ${cut('  function gameIcon(', '  function purchaseOverlayControls(')}
    ${cut('  function championPerformanceGrade(', '  function homeChampionOrder(')}
    let selected='p',homeMatchProfile='p',homeQueueSelection='all',homeYearSelection='all',homeExpandedMatch=null,homeDetailsState='ready',homeDetailsSerial=0,homeDetailsRequested='',homeDetailsTimer=null,homeScoreboard=null,homeScoreboardSerial=0;
    const riotAccounts={},roleNames={JUNGLE:'Selva'};function selectedRiotProfile(){return {id:selected,riot_id:'Self#TEST'}}
    function refreshHomeProfileRole(){}function renderHomeAggregates(){}
    let homeChampionHistoryRequest=null;function showView(view){window.navigation={view,request:homeChampionHistoryRequest}}
    const requests=[];let pending=null,startError=false;
    function api(url,options){requests.push({url,options});if(url.includes('view=item-names'))return Promise.resolve({locale:'pt_BR',item_names:{3111:'Passos de Mercúrio',2052:'Nome PT-BR de prova 2052',220013:'Nome PT-BR de prova 220013'}});if(options?.method==='POST')return Promise.resolve({profile_id:'p',state:'loading'});if((url.match(/match_id=/g)||[]).length>1)return Promise.resolve({profile_id:'p',state:'ready',details:{BR1_1:{scoreboard:board}}});return new Promise(resolve=>pending={url,resolve})}
    const nativeTimer=window.setTimeout.bind(window);const setTimeout=(fn,delay)=>nativeTimer(fn,Math.min(20,delay));
    ${cut('  function reliableHomeTimestamp(', '  function homeSituation(')}
    ${cut('  function homeQueueCategory(', '  function homeFilteredSample(')}
    ${cut('  function homeMatchQueue(', '  function syncHomeMatches(')}
    const board={participants:Array.from({length:10},(_,i)=>({team:i<5?100:200,selected:i===7,name:i===7?'Self#TEST':i===5?'Friend#TEST':i===0?'JogadorComNomeMuitoLongoParaConferirTruncamento#TEST':'Player'+i+'#TEST',champion:'Ahri',champion_id:103,win:i>=5,kills:i+1,deaths:2,assists:3,damage:i===7?15000:(i+1)*1000,gold:9000+i,lane_cs:100,jungle_cs:12,vision:8,role:'JUNGLE',spells:[4,12],rune:8010,item_slots:[1001,2003,3006,3087,3031,3036],trinket:3340}))};
    function match(id,result,date,queue=420){return {profile_id:'p',match_id:id,completed:true,official_schema:2,champion:'Ahri',result,kills:8,deaths:2,assists:3,game_mode:queue===2400?'ARAM':'RIFT',queue_id:queue,created_at:date,duration:1500,item_slots:[777,0,0,0,0,0],trinket:3340,patch:'26.22.1'}}
    let homeMatchData={profile_id:'p',matches:[match('BR1_1','win','2026-11-20T12:00:00Z',2400),match('BR1_2','loss','2026-11-19T12:00:00Z'),match('BR1_3','win','2026-11-18T12:00:00Z')],cached_teammates:{BR1_2:['Friend#TEST'],BR1_3:['Friend#TEST']}};
    let homeDetails={BR1_1:{scoreboard:board}};
    function finishBoard(){const id=decodeURIComponent(pending.url.split('match_id=')[1]);pending.resolve({profile_id:'p',state:'ready',details:{[id]:{scoreboard:board}}})}
    board.participants[7].item_slots=[3111,2052,220013,9999999,0,null];board.participants[7].trinket=220013;renderHomeMatches();
   `});


   assert.deepEqual(errors,[]);
   const first=page.locator('#home-match-list > button').first();
   assert.equal(await first.locator('.dv-match-team .champion-portrait').count(),10);
   assert.equal(await first.locator('.dv-match-team img').count(),0);
   await page.evaluate(()=>{state.champion_icons={version:'16.23.1',available:true,ready:173,champions:[{id:103,name:'Ahri',key:'Ahri',icon:'/assets/game/champion/103.png'}]};refreshChampionPortraits()});
   await page.waitForFunction(()=>[...document.querySelectorAll('#home-match-list > button:first-child .dv-match-team img')].length===10 && [...document.querySelectorAll('#home-match-list > button:first-child .dv-match-team img')].every(n=>n.naturalWidth>0&&!n.hidden&&n.style.visibility!=="hidden"));
   assert.equal(await first.locator('.dv-match-team .champion-portrait.is-self').getAttribute('title'),'Self#TEST · Ahri');
   assert.equal(await first.locator('.dv-match-team .champion-portrait.is-self').evaluate(n=>getComputedStyle(n).borderColor),'rgb(41, 211, 255)');
   assert.match(await first.locator('.dv-final-slot').first().getAttribute('title'),/Item 3111/);
   await page.evaluate(()=>loadHomeItemNames());await page.waitForFunction(()=>loadHomeItemNames.catalog?.['3111']);
   assert.equal(await first.locator('.dv-final-slot').first().getAttribute('title'),'Slot 1: Passos de Mercúrio');
   assert.equal(await first.locator('.is-trinket').getAttribute('title'),'Amuleto: Nome PT-BR de prova 220013');
   assert.equal(await first.locator('.dv-final-slot').nth(1).getAttribute('title'),'Slot 2: Nome PT-BR de prova 2052');
   assert.equal(await first.locator('.dv-final-slot').nth(3).getAttribute('title'),'Slot 4: Item 9999999');
   assert.match(await first.locator('.dv-final-slot').nth(4).getAttribute('title'),/vazio/);
   await page.evaluate(()=>loadHomeItemNames());assert.equal(await page.evaluate(()=>requests.filter(r=>r.url.includes('item-names')).length),1);
   await first.click();assert.equal(await page.locator('#home-match-modal .scoreboard-player.is-selected .dv-final-slot').first().getAttribute('title'),'Slot 1: Passos de Mercúrio');
   await page.keyboard.press('Escape');
   await page.evaluate(()=>{
    for(const id of ['home-champions','home-champions-explorer','home-match-list','home-match-modal']){
     const probe=document.createElement('div');probe.className='tag-probes';
     for(const [grade,tier] of [['S+','s'],['S','s'],['S-','s'],['A+','a'],['A','a'],['A-','a'],['B+','b'],['B','b'],['B-','b'],['C','c'],['D','d']]){const n=element('span','hc-grade hc-grade-'+tier,grade);n.setAttribute('data-grade',grade);probe.append(n)}
     if(id.includes('match')){probe.append(matchPlacementBadge({tier:'mvp',label:'MVP',tooltip:'Prova isolada'}),matchPlacementBadge({tier:'ace',label:'ACE',tooltip:'Prova isolada'}));}
     document.getElementById(id).append(probe);
    }
    window.realGrade=homeChampionGradeBadge({count:30,wins:30,winRate:100,kills:300,deaths:10,assists:300,kda:60}).getAttribute('data-grade');
   });
   assert.equal(await page.evaluate(()=>realGrade),'S+');
   for(const id of ['home-champions','home-champions-explorer','home-match-list','home-match-modal']){
    if(id==='home-match-modal')await page.locator('#home-match-modal').evaluate(n=>n.showModal());
    const styles=await page.locator('#'+id+' .tag-probes .hc-grade').evaluateAll(nodes=>nodes.map(n=>({grade:n.dataset.grade,color:getComputedStyle(n).color,bg:getComputedStyle(n).backgroundImage,weight:getComputedStyle(n).fontWeight,style:getComputedStyle(n).fontStyle,transform:getComputedStyle(n).transform,radius:getComputedStyle(n).borderRadius,shadow:getComputedStyle(n).boxShadow})));
    assert.ok(styles.every(n=>n.weight==='900'&&n.style==='italic'&&n.transform.startsWith('matrix(1, 0, -0.176')&&n.radius==='4px'),JSON.stringify({id,styles}));
    assert.equal(styles[0].color,'rgb(22, 13, 0)');assert.match(styles[0].bg,/255, 224, 102/);assert.match(styles[0].shadow,/12px/);
    assert.match(styles[1].bg,/217, 149, 0/);assert.equal(styles[3].color,'rgb(2, 28, 21)');assert.equal(styles[6].color,'rgb(255, 255, 255)');assert.equal(styles[9].color,'rgb(184, 206, 222)');assert.equal(styles[10].color,'rgb(250, 140, 150)');
   }
   assert.equal(await page.locator('#home-match-list .tag-probes .is-mvp').evaluate(n=>getComputedStyle(n).color),'rgb(18, 11, 0)');
   assert.equal(await page.locator('#home-match-list .tag-probes .is-ace').evaluate(n=>getComputedStyle(n).color),'rgb(255, 255, 255)');
   await page.locator('#home-match-modal').evaluate(n=>n.close());
   await page.locator('.tag-probes').evaluateAll(nodes=>nodes.forEach(n=>n.remove()));
   for(const node of await page.locator('#home-match-list,#home-match-list > button').all())assert.equal(await node.evaluate(n=>n.scrollWidth<=n.clientWidth),true);
   assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);await page.evaluate(()=>{refreshHomeDetails.task={id:'p',running:true,pending:new Set(),issues:new Map([['BR1_2','rate_limit']])};renderHomeMatches()});assert.match(await page.locator('#home-match-list > button').nth(1).locator('.dv-match-teams').getAttribute('title'),/limite temporário/);assert.deepEqual(errors,[]);await page.close();
  }
  console.log('PASS D08.5.68 DOM: catálogo atrasado/mini-retratos reais com falha e recuperação, nick, tooltip PT-BR/ARAM/amuleto/ausente, tags nos 4 locais e 1440/800/480px.');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
