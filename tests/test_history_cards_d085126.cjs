'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const check128=process.env.HISTORY_MOTION_D128==='1';
const check127=process.env.HISTORY_KIT_D127==='1';
const src=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>{const x=src.indexOf(a),y=src.indexOf(b,x);assert(x>=0&&y>x,a);return src.slice(x,y)};
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:1100}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.route('**/*',route=>{
  const url=route.request().url();if(/match-(?:item|spell)\/26[.]22\//.test(url))return route.fulfill({status:404,body:''});
  return route.fulfill({contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jxO8AAAAASUVORK5CYII=','base64')});
 });
 await page.setContent('<base href="http://fixture.invalid/">'+html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));await page.addStyleTag({content:css});
 await page.addScriptTag({content:`
 const $=id=>document.getElementById(id),element=(tag,cls='',text='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n},setText=(id,text)=>$(id).textContent=text;
 let currentView='history',selected='p1',homeMatchProfile='p1',homeScoreboard=null,homeScoreboardSerial=0,riotAccounts={},quickBuildCatalog={rune_names:{8010:'Conquistador'}};
 const selectedRiotProfile=()=>({id:selected}),d07RoleLabels={JUNGLE:'Selva',TOP:'Topo',MID:'Meio',ADC:'Atirador',SUPPORT:'Suporte'};
 const icon=()=>document.createElementNS('http://www.w3.org/2000/svg','svg');
 function championPortrait(p){const n=element('span','champion-portrait'),img=element('img');img.src='/assets/game/champion/'+p.champion_id+'.png';img.alt=p.champion;n.append(img);return n}
 const championCatalogEntry=({champion_id})=>{const names={64:'Lee Sin',103:'Ahri',202:'Jhin',89:'Leona',58:'Renekton',24:'Jax',234:'Viego',238:'Zed',51:'Caitlyn',432:'Bardo'};return names[champion_id]?{id:champion_id,name:names[champion_id]}:null};
 const homeQueueCategory=row=>row.queue_id===420?'solo':row.queue_id===440?'flex':[450,2400].includes(row.queue_id)?'aram':'normal';
 const officialSyncMessage=()=>'',updateOfficialSyncButton=()=>{},renderRiotSyncProgress=()=>{};
 const requests=[],held=[];let hold=false,interactive=false,failOnce=true,remoteReady=false,loadingNext=false;
 const players=Array.from({length:10},(_,i)=>({team:i<5?100:200,selected:i===0,champion_id:[64,103,202,89,58,24,234,238,51,432][i],champion:['Lee Sin','Ahri','Jhin','Leona','Renekton','Jax','Viego','Zed','Caitlyn','Bardo'][i],name:i===0?'Você#BR1':'Nick muito longo '+i+'#TESTE',win:i<5,kills:i===0?20:2,deaths:i===0?0:4,assists:8,damage:i===0?40000:10000,level:18,vision:15,lane_cs:140,jungle_cs:40,cs:180,gold:15000,role:'JUNGLE',spells:[4,12],rune:8010,item_slots:[3071,3111,3053,0,0,0],trinket:2052}));
 const board={participants:players,...${JSON.stringify(check128 ? {team_objectives:JSON.parse(process.env.HISTORY_OBJECTIVES_D128)} : {})}};
 const scrollCalls=[];const nativeScroll=Element.prototype.scrollIntoView;
 if(${check128})Element.prototype.scrollIntoView=function(options){if(this.matches('details.official-match'))scrollCalls.push(options);else nativeScroll.call(this,options)};
 const historyAnimations=[],nativeAnimate=Element.prototype.animate;
 if(${check128})Element.prototype.animate=function(frames,options){if(this.matches('.official-match-expanded'))historyAnimations.push({frames,options,openAtStart:this.parentElement.open,closing:this.parentElement.dataset.historyClosing});return nativeAnimate.call(this,frames,options)};
 const rows=Array.from({length:25},(_,i)=>({profile_id:'p1',match_id:'BR1_'+(i+1),queue_id:i%3===0?420:i%3===1?440:2400,game_mode:i%3===2?'ARAM':'RIFT',champion:i%2?'Jhin':'Lee Sin',champion_id:i%2?202:64,result:i%2?'loss':'win',kills:i%2?2:20,deaths:i%2?4:0,assists:8,cs_per_min:6,duration:1800,role:'JUNGLE',patch:'26.22',created_at:'2026-11-'+String(i+1).padStart(2,'0')+'T15:00:00Z',season:'2026.3',official_schema:2,item_slots:[3071,3111,3053,0,0,0],trinket:2052}));
 let officialHistory={profile_id:'p1',matches:rows,sync:{},stored:{}};
 function api(url,options={}){
  requests.push({url,options,profile:selected});
  if(url==='/api/preparation/catalog?view=item-names')return Promise.resolve({locale:'pt_BR',complete:true,item_names:{3071:'Cutelo Negro',3111:'Passos de Mercúrio',3053:'Sinal de Sterak',2052:'Biscoito de Poro'}});
  if(!url.startsWith('/api/riot/match-details'))throw Error('Unexpected API '+url);
  if(options.method && options.method!=='GET'){if(!interactive)throw Error('No background download allowed');if(loadingNext){loadingNext=false;return Promise.resolve({profile_id:selected,state:'loading'})}if(failOnce){failOnce=false;return Promise.resolve({profile_id:selected,state:'error',error:'offline'})}remoteReady=true;return Promise.resolve({profile_id:selected,state:'ready'});}
  const ids=new URL(url,'http://fixture.invalid').searchParams.getAll('match_id'),profile_id=selected;
  const result={profile_id,details:Object.fromEntries(ids.filter(id=>remoteReady || Number(id.split('_')[1])%3!==0).map(id=>[id,{scoreboard:board,item_slots:players[0].item_slots,trinket:2052,damage:40000,gold:15000}]))};
  if(hold)return new Promise(resolve=>held.push({resolve,result,signal:options.signal}));return Promise.resolve(result);
 }
 ${cut('  function homeMatchQueue(', '  function frequentTeammates(')}
 ${cut('  function matchPlacementRank(', '  function homeMatchTeams(')}
 ${cut('  function homeMatchKda(', '  function closeHomeScoreboard(')}
 ${cut('  function scoreboardTeams(', '  function scoreboardContent(')}
 ${cut('  function scoreboardFailure(', '  function refreshHomeDetails(')}
 ${cut('  async function copyQuickBuild(', '  function renderQuickBuild(')}
 ${cut('  function homeRecentMetrics(', '  function renderHomeMatchButton(')}
 ${cut('  function tabRoleIcon(', '  function tabGroupIcon(')}
 ${cut('  function tabObjectiveIcon(', '  function d07TabTeam(')}
 ${cut('  function animateOfficialHistoryCard(', '  async function loadOfficialHistory(')}
 Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text}}});
 for(const n of document.querySelectorAll('.view'))n.hidden=n.id!=='view-history';
 $('official-limit').value='all';renderOfficialHistory();
 window.requests=requests;window.held=held;
 `});
 await page.waitForFunction(()=>document.querySelector('.official-match .official-history-member'));
 const cards=page.locator('#official-history-list>.official-match');assert.equal(await cards.count(),20);
 const first=cards.first();assert.equal(await first.locator('summary>div:not(.official-match-achievements)').count(),5);
 assert.equal(await first.locator('.official-history-member').count(),10);assert.equal(await first.locator('.official-history-team').count(),2);
 assert.match(await first.locator('.official-history-member.is-self').getAttribute('title'),/Você#BR1 · Lee Sin/);
 assert.equal(await first.locator('.official-history-member.is-self').evaluate(n=>getComputedStyle(n).color),'rgb(41, 211, 255)');
 assert.equal(await first.locator('.official-history-avatar>.champion-portrait').evaluate(n=>n.getBoundingClientRect().width),46);
 assert.equal(await first.locator('.dv-final-slot').count(),7);assert.equal(await first.locator('.dv-final-slot').first().getAttribute('title'),'Slot 1: Cutelo Negro');
 assert.equal(await first.locator('.dv-final-slot').first().evaluate(n=>n.getBoundingClientRect().width),24);
 assert.equal(await first.locator('.hc-grade').getAttribute('data-grade'),'S+');assert.match(await first.locator('.match-placement').textContent(),/MVP/);
 assert.equal(await first.locator('.official-kda-ratio').evaluate(n=>getComputedStyle(n).color),'rgb(245, 179, 1)');
 assert.match(await first.locator('.official-match-kda').textContent(),/180 CS · 6,0\/min/);
 assert.match(await cards.nth(2).locator('.official-match-teams').textContent(),/Ver placar ▾/);assert.equal(await cards.nth(2).locator('.official-history-member').count(),0);
 await page.waitForFunction(()=>document.querySelector('.official-history-loadout img')?.src.includes('/current/') && document.querySelector('.dv-final-slot img')?.src.includes('/current/'));
 let requests=await page.evaluate(()=>requests.filter(r=>r.url.startsWith('/api/riot/match-details')));
 assert.deepEqual(requests.map(r=>new URL(r.url,'http://fixture.invalid').searchParams.getAll('match_id').length),[7,7,6]);assert.ok(requests.every(r=>!r.options.method));
 const form=await page.locator('.official-match-main').first().boundingBox();assert.ok(form.width<=width);
 for(const n of await first.locator('summary,summary>div,.official-history-member').all())assert.ok(await n.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'component overflow '+width);
 await first.locator('summary').click();assert.equal(await first.evaluate(n=>n.open),true);
 if(check128){
  await page.waitForFunction(()=>historyAnimations.length>0);
  const opening=await page.evaluate(()=>historyAnimations.at(-1));assert.equal(opening.options.duration,220,'opening animates');
  assert.equal(opening.frames[0].height,'0px');
  await page.waitForFunction(()=>!document.querySelector('.official-match')._historyAnimation);
  assert.equal(await first.evaluate(n=>getComputedStyle(n).borderTopColor),'rgb(41, 211, 255)');
  assert.notEqual(await first.evaluate(n=>getComputedStyle(n).boxShadow),'none');
  assert.equal(await first.evaluate(n=>getComputedStyle(n).scrollMarginTop),'12px');
  assert.deepEqual(await page.evaluate(()=>scrollCalls.at(-1)),{behavior:'smooth',block:'start'});
  assert.equal(await first.locator('.official-match-expanded>h3').count(),0,'no redundant kit title');
  assert.equal(await first.locator('.history-kit-objective').count(),10);
  assert.match(await first.locator('.history-kit-objective[title^="Barões"]').first().textContent(),/1/);
  assert.match(await first.locator('.history-kit-objective[title^="Barões"]').last().textContent(),/0/,'explicit zero retained');
  assert.equal(await first.locator('.history-kit-objective svg use').count(),0);
  assert.equal(await first.locator('.history-kit-objective .d07-objective-dragon').first().innerHTML(),await page.evaluate(()=>tabObjectiveIcon('dragon').innerHTML));
  if(width===1440){await page.setViewportSize({width,height:900});assert.ok((await first.boundingBox()).height<=876,'whole cached ten-player card fits 900px desktop');for(const tr of await first.locator('.history-kit-table tbody tr').all())assert.ok((await tr.boundingBox()).height<=48,'compact player row');await page.setViewportSize({width,height:1100});}
  await page.evaluate(()=>{window.savedObjectives=board.team_objectives;delete board.team_objectives;refreshOfficialHistoryCache.cache.entries.get('BR1_1')()});
  assert.equal(await first.locator('.history-kit-objective').count(),0,'old cached boards do not invent objectives');
  await page.evaluate(()=>{board.team_objectives=savedObjectives;refreshOfficialHistoryCache.cache.entries.get('BR1_1')()});
  await first.locator('summary').click();const closing=await page.evaluate(()=>historyAnimations.at(-1));assert.equal(closing.openAtStart,true,'details stays open when closing starts');
  assert.equal(closing.closing,'true');assert.equal(closing.options.duration,180);assert.equal(closing.frames.at(-1).height,'0px');await page.waitForFunction(()=>!document.querySelector('.official-match').open);
  await page.emulateMedia({reducedMotion:'reduce'});await first.locator('summary').focus();await page.keyboard.press('Enter');await page.waitForFunction(()=>document.querySelector('.official-match').open);
  assert.equal(await first.evaluate(n=>Boolean(n._historyAnimation)),false);assert.ok(await first.evaluate(n=>parseFloat(getComputedStyle(n).transitionDuration)<.001));
  assert.deepEqual(await page.evaluate(()=>scrollCalls.at(-1)),{behavior:'auto',block:'start'});
  await first.locator('summary').focus();await page.keyboard.press('Space');assert.equal(await first.evaluate(n=>n.open),false,'reduced motion closes immediately by keyboard');
  await page.emulateMedia({reducedMotion:'no-preference'});await first.locator('summary').click();await page.waitForFunction(()=>!document.querySelector('.official-match')._historyAnimation);
  await first.evaluate(n=>{n.querySelector('summary').click();n.querySelector('summary').click()});await page.waitForTimeout(250);assert.equal(await first.evaluate(n=>n.open),true,'rapid reversal preserves open state');
 }
 await page.waitForFunction(()=>document.querySelectorAll('.history-kit-table tbody tr').length===10);
 assert.match(await first.locator('.history-kit-damage').first().textContent(),/40.000/);
 assert.equal(await first.locator('[role=tab]').count(),3);
 await page.evaluate(()=>renderOfficialHistory());assert.equal(await first.evaluate(n=>n.open),true,'cache painting preserves expanded card');
 if(check127){
  assert.ok((await page.locator('#official-history-list').boundingBox()).width<=1120);
  const grade=await first.locator('summary .hc-grade').boundingBox(),place=await first.locator('summary .match-placement').boundingBox();
  assert.ok(Math.abs(grade.x+grade.width/2-place.x-place.width/2)<1,'grade and placement centers aligned '+JSON.stringify({grade,place,width}));
  const tabs=first.locator('[role=tab]');assert.deepEqual(await tabs.allTextContents(),['Placar Geral','Gráficos','Resumo & IA']);
  assert.equal(await tabs.first().getAttribute('aria-selected'),'true');
  assert.equal(await first.locator('.history-kit-table tbody tr').count(),10);
  assert.equal(await first.locator('.history-kit-table tbody tr.is-self').count(),1);
  assert.equal(await first.locator('.history-kit-table .hc-grade').count(),10);
  assert.equal(await first.locator('.history-kit-table .match-placement').count(),10);
  for(const rating of await first.locator('.history-kit-table .scoreboard-rating').all()){
   const [a,b]=await rating.evaluate(n=>[...n.querySelectorAll('.hc-grade,.match-placement')].map(b=>({height:b.getBoundingClientRect().height,y:b.getBoundingClientRect().y})));
   assert.equal(a.height,22);assert.equal(b.height,22);assert.ok(Math.abs(a.y-b.y)<.1,'Nota and placement share baseline');
   assert.equal(await rating.evaluate(n=>getComputedStyle(n).gap),'5px');
  }
  assert.ok(await first.locator('summary .scoreboard-highlight').count()<=4);
  assert.match(await first.locator('summary .official-match-achievements').textContent(),/Máquina de Dano/);
  assert.equal(await first.locator('.history-kit-table .scoreboard-highlights').count(),10,'cached metrics supply highlights immediately');
  assert.equal(await first.locator('.history-kit-name').first().locator('.scoreboard-highlight').count(),3,'two labels and overflow tooltip');
  assert.match(await first.locator('.history-kit-table .scoreboard-highlights').first().getAttribute('title'),/Máquina de Dano.*Mestre do Farm.*Cofre Cheio/s);
  assert.equal(await first.locator('.scoreboard-assets-content').count(),1,'grouped history scoreboard');
  assert.match(await first.locator('.history-kit-team h4').first().textContent(),/Time Aliado.*abates.*75.000 ouro/);
  assert.equal(await first.locator('.history-kit-face>.champion-portrait').first().evaluate(n=>n.getBoundingClientRect().width),32);
  assert.equal(await first.locator('.history-kit-damage.is-max').count(),1);
  assert.equal(await first.locator('.history-kit-damage.is-max').evaluate(n=>getComputedStyle(n).color),'rgb(245, 179, 1)');
  assert.match(await first.locator('.history-kit-cs').first().textContent(),/180 CS6\/min/);
  assert.equal(await first.locator('.history-kit-items .dv-final-slot').count(),70);
  await tabs.nth(1).click();assert.equal(await first.locator('.history-kit-chart').count(),2);
  assert.equal(await first.locator('.history-kit-bar').count(),20);assert.equal(await first.locator('.history-kit-bar.is-self').count(),2);
  assert.equal(await first.locator('.history-kit-bar.is-ally').count(),10);assert.equal(await first.locator('.history-kit-bar.is-enemy').count(),10);
  assert.equal(await first.locator('.history-kit-bar .history-kit-track>i').first().evaluate(n=>n.style.width),'100%');
  await tabs.nth(2).click();assert.equal(await first.locator('.history-kit-summary>div').count(),6);
  assert.equal(await first.locator('.history-kit-achievements h4').textContent(),'Conquistas da Partida');
  assert.match(await first.locator('.history-kit-achievements').textContent(),/Máquina de Dano.*40.000.*Intocável.*Caçador/s);
  assert.ok(await first.locator('.history-kit-achievements li').count()>=5);
  assert.match(await first.locator('.history-kit-build-names').textContent(),/Cutelo Negro.*Passos de Mercúrio/);
  await first.locator('.history-kit-copy').click();assert.equal(await first.locator('.history-kit-copy').textContent(),'✓ Copiado!');
  const prompt=await page.evaluate(()=>copied);assert.match(prompt,/Time Aliado.*\nLee Sin.*KDA/s);assert.match(prompt,/Time Inimigo.*Bardo/s);
  assert.doesNotMatch(prompt,/Você#BR1|Nick muito longo|BR1_1|\bp1\b/);
  // Cached real numbers drive both the four-tag footer and the full achievement list.
  await page.evaluate(()=>{window.savedOwn={...players[0]};Object.assign(players[0],{deaths:10,vision:1,cs:60});refreshOfficialHistoryCache.cache.entries.get('BR1_1')()});
  assert.match(await first.locator('summary .official-match-achievements').textContent(),/Sem Visão.*Alvo Fácil.*Farm Baixo/s);
  assert.equal(await first.locator('summary .scoreboard-highlight.is-alert').first().evaluate(n=>getComputedStyle(n).color),'rgb(250, 140, 150)');
  assert.ok(await first.locator('summary .scoreboard-highlight').count()<=4);
  assert.match(await first.locator('.history-kit-achievements').textContent(),/Sem Visão.*1 de visão.*Alvo Fácil.*10 mortes.*Farm Baixo.*60 CS/s);
  await page.evaluate(()=>{Object.assign(players[0],savedOwn);refreshOfficialHistoryCache.cache.entries.get('BR1_1')()});
  // Missing metrics on another participant must never borrow the user's CS/build.
  await page.evaluate(()=>{for(const key of ['cs','lane_cs','jungle_cs','item_slots','trinket'])delete players[9][key];refreshOfficialHistoryCache.cache.entries.get('BR1_1')()});
  assert.match(await first.locator('.history-kit-cs').last().textContent(),/— CS/);
  assert.equal(await first.locator('.history-kit-items').last().locator('img').count(),0);
  await first.locator('.history-kit-copy').click();assert.match((await page.evaluate(()=>copied)).split('\n').find(line=>line.startsWith('Bardo')),/CS —.*Itens: Indisponível/);
  await tabs.nth(2).focus();await page.keyboard.press('Home');assert.equal(await tabs.first().getAttribute('aria-selected'),'true');
  await page.keyboard.press('End');assert.equal(await tabs.nth(2).getAttribute('aria-selected'),'true');
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'kit tab overflow '+width);
  await first.locator('summary').click();await first.locator('summary').click();await page.waitForFunction(()=>document.querySelector('.history-kit-tabs button')?.getAttribute('aria-selected')==='true');
  const missing=cards.nth(2);await page.evaluate(()=>{interactive=true});await missing.locator('summary').click();
  await missing.locator('.scoreboard-retry').waitFor({state:'visible',timeout:3000}).catch(async()=>{throw Error(JSON.stringify({errors,status:await missing.locator('.history-kit-status').textContent(),requests:await page.evaluate(()=>requests.slice(-3))}))});assert.match(await missing.locator('.history-kit-status').textContent(),/Falha de rede/);
  await missing.locator('.scoreboard-retry').click();await page.waitForFunction(()=>document.querySelectorAll('.official-match')[2].querySelectorAll('.history-kit-table tbody tr').length===10);
  assert.equal(await missing.locator('summary .official-history-member').count(),10,'manual full response updates closed header');
  const posts=await page.evaluate(()=>requests.filter(r=>r.options.method==='POST'));assert.equal(posts.length,2);assert.ok(posts.every(r=>r.options.body.full===true && r.options.body.match_ids.length===1));
  await missing.locator('[role=tab]').nth(2).click();
  await page.evaluate(()=>{navigator.clipboard.writeText=async()=>{throw Error('clipboard denied fixture')}});
  await missing.locator('.history-kit-copy').click();assert.equal(await missing.locator('.history-kit-copy').textContent(),'Use Ctrl+C');
  assert.equal(await missing.locator('.history-kit-copy-fallback').evaluate(n=>document.activeElement===n && n.selectionEnd===n.value.length),true);
  assert.doesNotMatch(await missing.locator('.history-kit-copy-fallback').inputValue(),/Nick muito longo|Você#BR1/);
  const pendingCard=cards.nth(5);await page.evaluate(()=>{loadingNext=true});await pendingCard.locator('summary').click();
  await pendingCard.locator('.history-kit-status').filter({hasText:'Carregando'}).waitFor();await pendingCard.locator('summary').click();
  const requestCount=await page.evaluate(()=>requests.length);await page.waitForTimeout(1100);
  assert.equal(await page.evaluate(()=>requests.length),requestCount,'closing cancels scheduled polling');
  if(width===1440){await page.setViewportSize({width:1920,height:1100});assert.ok((await page.locator('#official-history-list').boundingBox()).width<=1120);await page.setViewportSize({width,height:1100});}
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'expanded kit overflow '+width);
 }
 await page.locator('.official-history-more').click();await page.waitForFunction(()=>document.querySelectorAll('.official-match').length===25);
 await page.waitForFunction(()=>requests.filter(r=>r.url.startsWith('/api/riot/match-details')).length>=4);
 requests=await page.evaluate(()=>requests.filter(r=>r.url.startsWith('/api/riot/match-details')));assert.ok(requests.every(r=>new URL(r.url,'http://fixture.invalid').searchParams.getAll('match_id').length<=7));
 await page.evaluate(()=>{$('official-queue').value='aram';renderOfficialHistory()});assert.equal(await cards.count(),8);assert.match(await cards.first().locator('.official-match-queue').textContent(),/ARAM: Caos/);
 assert.equal(await cards.first().locator('.official-history-role').count(),0);
 await page.evaluate(()=>{$('official-queue').value='all';$('official-champion').value='Jhin';renderOfficialHistory()});assert.equal(await cards.count(),12);
 await page.evaluate(()=>{hold=true;refreshOfficialHistoryCache.cache.checked.clear();$('official-champion').value='';renderOfficialHistory.signature=null;renderOfficialHistory()});
 await page.waitForFunction(()=>held.length>0);
 assert.ok(await page.evaluate(()=>new URL(requests.at(-1).url,'http://fixture.invalid').searchParams.getAll('match_id').every(id=>Number(id.split('_')[1])%3===0)),'complete in-memory scoreboards are not queried again');
 await page.evaluate(()=>{selected='p2';officialHistory={profile_id:'p2',matches:rows.slice(0,1).map(r=>({...r,profile_id:'p2'})),sync:{}};renderOfficialHistory()});
 assert.equal(await page.evaluate(()=>held[0].signal.aborted),true);
 await page.evaluate(()=>held[0].resolve(held[0].result));assert.equal(await cards.first().locator('.official-history-member').count(),0,'old account response ignored');
 await page.evaluate(()=>{currentView='home';refreshOfficialHistoryCache.cancel()});assert.equal(await page.evaluate(()=>held.at(-1).signal.aborted),true);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'page overflow '+width);
 assert.deepEqual(errors,[]);await page.close();
 }
 console.log(check128 ? 'PASS D08.5.128: animated opening/closing/reversal, reduced motion, cyan open highlight, scroll options, compact ten-player desktop fit, Python-extracted goals/shared TAB icons and absent legacy data; full kit regressions in 1440/800/480.' : check127 ? 'PASS D08.5.127: 1120px list/centered badges, three accessible tabs, ten-player scoreboard/grades/placement/damage/CS/economy/builds, charts, private AI copy/manual fallback, full lazy load/error/retry and 1440/800/480 without overflow.' : 'PASS D08.5.126: five-block history rows, actual grades/placement/CS, named two-team cache, PT-BR items/current fallback, GET-only 7-ID batches, pagination/filters/expansion/account cancellation, 1440/800/480 without overflow or console errors.');
}finally{await browser.close()}})().catch(error=>{console.error(error);process.exitCode=1});
