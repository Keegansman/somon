'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x);assert(x>=0&&y>x);return source.slice(x,y)};
const binding=source.split('\n').find(line=>line.includes('document.querySelectorAll("[data-view]").forEach((button) => button.addEventListener'));
assert(binding);assert(!/nav-draft-intelligent|Abrir guias de matchups/.test(source));
assert(!/data-(?:go|view)="matchups"/.test(html));
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/*',route=>route.abort());
  await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));await page.addStyleTag({content:css});
  await page.addScriptTag({content:`
   const $=id=>document.getElementById(id);let currentView='home',homeScoreboard=null,matchupGuideRequest=null,matchupChampionEntry=null,draftBrowseOpen=false,draftManualChampion=null,homeChampionHistoryRequest=null;
   const quickBuildViews=new WeakMap(),calls=[];
   function closeHomeScoreboard(){}function clearPreparationPersonal(){}function closeEvolutionExplorer(){}function closeMasteryExplorer(){}function closeHomeChampionsExplorer(){}function closeHomeTrendExplorer(){}
   const syncHomeMatches=()=>calls.push('home'),openPreparation=()=>calls.push('builds'),loadRiotAccounts=()=>calls.push('profile'),loadRiotConnection=()=>calls.push('settings'),loadOfficialHistory=()=>calls.push('history');
   function renderOfficialHistory(){}function stopPreparationPolling(){}function syncPlayerProfiles(){}function renderPlayers(){}
   const renderDraft=()=>calls.push('draft'),renderSmartTab=()=>calls.push('tab'),renderMatchStage=()=>calls.push('stage');
   const clearMatchupStatistics=()=>calls.push('clear-old');
   ${cut('  function showView(', '  async function loadMatchupCatalog(')}
   ${binding}
   window.oldRoute=()=>showView('matchups',{focus:true,matchup:{champion_id:58}});
   window.fromOldRoute=()=>{currentView='matchups';matchupGuideRequest={abort:()=>calls.push('abort-old')};showView('history',{focus:true})};
   window.current=()=>currentView;window.calls=calls;
  `});
  const buttons=page.locator('.sidebar .navigation [data-view]');assert.equal(await buttons.count(),5);
  const routes=['home','dashboard','builds','history','settings'];
  assert.deepEqual(await buttons.evaluateAll(nodes=>nodes.map(n=>n.dataset.view)),routes);
  assert.deepEqual(await buttons.evaluateAll(nodes=>nodes.map(n=>n.querySelector('span').textContent)),['Dashboard','Durante a partida','Campeões','Histórico','Configurações']);
  assert.equal(await page.locator('#nav-draft-intelligent').count(),0);
  for(const route of routes){
   const button=page.locator('.sidebar [data-view="'+route+'"]');await button.click();
   assert.equal(await page.evaluate(()=>current()),route);assert.equal(await button.getAttribute('aria-current'),'page');
   assert.equal(await page.locator('.sidebar [aria-current="page"]').count(),1);
   assert.equal(await page.locator('#view-'+route).isVisible(),true);assert.equal(await page.locator('#view-matchups').isVisible(),false);
   assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'page overflow '+width+' '+route);
  }
  await page.evaluate(()=>oldRoute());assert.equal(await page.evaluate(()=>current()),'dashboard');
  assert.equal(await page.locator('.sidebar [data-view="dashboard"]').getAttribute('aria-current'),'page');
  assert.equal(await page.locator('#dashboard-title').evaluate(n=>document.activeElement===n),true);
  assert.ok((await page.evaluate(()=>calls)).includes('draft') && (await page.evaluate(()=>calls)).includes('tab'));
  await page.evaluate(()=>fromOldRoute());assert.equal(await page.evaluate(()=>current()),'history');
  assert.ok((await page.evaluate(()=>calls)).includes('abort-old') && (await page.evaluate(()=>calls)).includes('clear-old'));
  await page.locator('.sidebar [data-view="home"]').focus();await page.keyboard.press('Enter');assert.equal(await page.evaluate(()=>current()),'home');
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.125: five sidebar destinations in order, click/keyboard/current state, legacy route redirect/focus/cleanup, Draft/TAB entry, no obsolete targets, 1440/800/480 without console errors or overflow.');
 }finally{await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
