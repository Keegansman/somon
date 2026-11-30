'use strict';
// Isolated browser, local catalogs and clipboard fixture. No app, SQLite or network.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const profiles=JSON.parse(fs.readFileSync('web/champion-profiles.json','utf8')).champions;
const cut=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x);assert(x>=0&&y>x);return source.slice(x,y)};
const headers=html.match(/<header class="match-stage-bar"[\s\S]*?<\/header>/)[0]+html.match(/<header class="draft-heading[\s\S]*?<\/header>/)[0];
const bindings=source.split('\n').filter(line=>line.includes('addEventListener("click"') && /\$\("(?:draft|match)-copy-ai"\)/.test(line)).join('\n');
assert.equal(bindings.split('\n').length,2);
(async()=>{
 const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
 try {for(const width of [1440,800,480]){
  const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',error=>errors.push(error.message));
  await page.route('**/*',route=>route.abort());
  await page.setContent(`<section id="view-dashboard">${headers}</section><main id="view-builds"><section id="panel" class="d085-quick-build"></section></main>`);
  await page.addStyleTag({content:css});
  await page.addScriptTag({content:`
   const $=id=>document.getElementById(id),element=(tag,cls='',text='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n};
   const connected=true,stopped=false,d07RoleLabels={TOP:'Topo',JUNGLE:'Caçador',MID:'Meio',ADC:'Atirador',SUPPORT:'Suporte'};
   const profiles=${JSON.stringify(profiles)},quickBuildCatalog={patch:'26.22'},d07DemoPlanScene='matchup';
   let state={app:{mode:'live'}},draftDemoScene=null,finalReading=null;
   const quickBuildChampion=({champion_id})=>profiles[champion_id];
   const tabChampionProfile=({champion_id})=>profiles[champion_id];
   const quickItemName=id=>({1001:'Botas',3071:'Cutelo Negro'}[id] || 'Item '+id);
   const plannedQuickSlots=()=>[],preparationSituationalChoices=()=>[];
   const currentMatchPanel=()=>state.match_panel,retainedMatchReading=()=>finalReading;
   const playersCurrent=()=>Boolean(state.snapshot && !state.app.session_complete);
   const observedPlayers=side=>state.snapshot?.[side==='ally'?'allies':'enemies'] || [];
   function draftPlanSection(label,...children){const n=element('details');n.append(element('summary','',label),...children);return n}
   const roles=['TOP','JUNGLE','MID','ADC','SUPPORT'];
   const roster=(ids,enemy=false)=>ids.map((champion_id,index)=>({champion_id,role:roles[index],observed_role:roles[index],self:!enemy&&index===0,
     champion:'NICK_AS_CHAMPION#BAD',riot_id:'PRIVATE_NICK#BR1',summonerName:'PRIVATE_NAME',puuid:'SECRET_PUUID',token:'SECRET_TOKEN',
     items_available:true,items:[{slot:0,id:1001,count:1,name:'PRIVATE_ITEM_NAME'}],kills:3,deaths:1,assists:4,cs:80}));
   const allies=roster([58,64,103,202,89]),enemies=roster([24,234,238,51,432],true);
   function draftDemoSceneFor(){return {own:{champion_id:58},opponent:{champion_id:24},role:'TOP'}}
   function d07DemoDraftTeam(_pick,side){return side==='allies'?allies:enemies}
   function d07ExampleRoster(side){return side==='ally'?allies:enemies}
   const d07ExampleItems={1001:['Botas',300]};
   Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text}}});
   ${cut('  async function copyQuickBuild(', '  function renderQuickBuild(')}
   ${cut('  function d07EquipmentValue(', '  function d07TeamValue(')}
   ${cut('  function quickBuildExport(', '  const d07TabRoles =')}
   ${bindings}
   const widget=quickBuildExport($('panel'),true);
   window.paint=()=>paintQuickBuildExport(widget,{id:64,mode:'ARAM',preparation:true},
     {build:{id:'test',label:'Principal',items:{starter:[],situational:[]}},role:'JUNGLE'},{runes:[]},false,null);
   window.prompt=()=>{widget.rebuild();return widget.fallback.value};
   window.draft=()=>{state={app:{mode:'live'},client_session:{available:true,fresh:true,phase:'ChampSelect',queue_id:420,draft:{allies,enemies}}};paint()};
   window.match=()=>{state={app:{mode:'live'},client_session:{available:true,fresh:true,phase:'InProgress',queue_id:420},
    match_panel:{fields:{gold:1234},tab:{equipment_prices:{1001:300,3071:3000}}},snapshot:{map_number:11,game_time:600,team_kills:12,enemy_kills:9,
    player:{...allies[0],team:'ORDER',gold:1234},allies,enemies,objective_totals:{'Dragão abatido':{ORDER:2,CHAOS:1},'Vastilarva abatida':{ORDER:3,CHAOS:0},'Arauto abatido':{ORDER:1,CHAOS:0},'Torre destruída':{ORDER:2,CHAOS:1}}}};paint()};
   window.freeze=()=>{finalReading=JSON.parse(JSON.stringify({...state,teams:{ally:allies,enemy:enemies},panel:state.match_panel}));state={app:{mode:'live',session_complete:true}};paint()};
   window.clear=()=>{finalReading=null;state={app:{mode:'live'}};paint()};
   $('draft-copy-ai').hidden=false;$('match-copy-ai').hidden=false;paint();
  `});
  const privateData=/PRIVATE_|SECRET_|NICK_AS_CHAMPION|#BR1|#BAD|puuid|token=/i;
  let prompt=await page.evaluate(()=>window.prompt());assert.match(prompt,/Composição aliada e adversária não informada/);assert.doesNotMatch(prompt,/Estado do jogo ·/);
  await page.evaluate(()=>draft());
  prompt=await page.evaluate(()=>window.prompt());assert.match(prompt,/Raio-X · Aliados:.*% AD.*% AP.*Tanques:.*Melee:.*Ranged:.*CC:.*AA:/);
  assert.match(prompt,/Aliados: Renekton.*Lee Sin.*Ahri.*Jhin.*Leona/);assert.match(prompt,/Adversários: Jax.*Viego.*Zed.*Caitlyn.*Bardo/);assert.doesNotMatch(prompt,privateData);
  assert.doesNotMatch(prompt,/Estado do jogo ·/);assert.equal(await page.locator('[data-session-chip="composition"]').count(),1);
  assert.equal(await page.locator('[data-session-chip="game"]').count(),0);
  await page.locator('#draft-copy-ai').click();assert.match(await page.evaluate(()=>copied),/Raio-X · Adversários/);assert.doesNotMatch(await page.evaluate(()=>copied),privateData);
  assert.equal(await page.locator('#draft-copy-ai').textContent(),'✓ Copiado!');
  await page.evaluate(()=>{state.client_session.draft.enemies=[{...enemies[0],hidden:true},{...enemies[1],provisional:true},enemies[2]]});
  prompt=await page.evaluate(()=>window.prompt());const enemyLine=prompt.split('\n').find(line=>line.startsWith('- Adversários:'));
  assert.match(enemyLine,/Zed.*1\/5/);assert.doesNotMatch(enemyLine,/Jax|Viego/);
  await page.evaluate(()=>match());prompt=await page.evaluate(()=>window.prompt());
  for(const part of [/Tempo de jogo: 10:00/,/12 × 9/,/Dragões: 2 × 1/,/Vastilarvas: 3 × 0/,/Seu KDA: 3 \/ 1 \/ 4/,/Seu CS: 80/,/Ouro na mão: 1234 g/,/Seus itens atuais: Botas/,/1500 g × 1500 g/,/Balança de equipamentos: 0 g/,/Equipamentos · Topo: 0 g/])assert.match(prompt,part);
  assert.doesNotMatch(prompt,privateData);assert.equal(await page.locator('[data-session-chip="game"]').count(),1);
  await page.evaluate(()=>{enemies[0].items_available=false;allies[0].role='SUPPORT';allies[0].observed_role=null});
  prompt=await page.evaluate(()=>window.prompt());assert.match(prompt,/Balança de equipamentos: Indisponível/);
  assert.match(prompt,/Renekton · função não informada/,'personal preference does not confirm played role');
  await page.evaluate(()=>{enemies[0].items_available=true;allies[0].role='TOP';allies[0].observed_role='TOP';state.client_session.queue_id=2400;state.snapshot.map_number=12});
  prompt=await page.evaluate(()=>window.prompt());assert.match(prompt,/Modo \/ fila: ARAM · ARAM: Caos/);assert.doesNotMatch(prompt,/Equipamentos · Topo:/);
  await page.evaluate(()=>{state.client_session.queue_id=420;state.snapshot.map_number=11});
  await page.evaluate(()=>{state.snapshot.allies[0].items=[{slot:0,id:3071,count:1}];state.snapshot.player.items=state.snapshot.allies[0].items});
  await page.locator('#match-copy-ai').click();const matchPrompt=await page.evaluate(()=>copied);assert.match(matchPrompt,/Balança de equipamentos: \+2700 g/);assert.match(matchPrompt,/Equipamentos · Topo: \+2700 g/);
  assert.doesNotMatch(matchPrompt,privateData);
  await page.evaluate(()=>{widget.objective.value='items'});prompt=await page.evaluate(()=>window.prompt());assert.match(prompt,/Estado do jogo ·/,'all objectives include current session');
  await page.evaluate(()=>freeze());prompt=await page.evaluate(()=>window.prompt());assert.match(prompt,/Pós-partida · última leitura congelada/);assert.match(prompt,/1234 g/);assert.doesNotMatch(prompt,privateData);
  await page.locator('#match-copy-ai').click();assert.match(await page.evaluate(()=>copied),/última leitura congelada/);
  await page.evaluate(()=>clear());prompt=await page.evaluate(()=>window.prompt());assert.doesNotMatch(prompt,/Estado do jogo ·|Raio-X ·/);assert.equal(await page.locator('[data-session-chip]').count(),0);
  await page.evaluate(()=>{state={app:{mode:'live'},client_session:{available:true,fresh:false,phase:'ChampSelect',draft:{allies,enemies}}}});
  prompt=await page.evaluate(()=>window.prompt());assert.doesNotMatch(prompt,/Raio-X ·|Estado do jogo ·/,'stale draft is not exported');
  await page.evaluate(()=>{state={app:{mode:'demo'}};draftDemoScene='test';paint()});prompt=await page.evaluate(()=>window.prompt());assert.match(prompt,/Draft · Demonstração/);
  await page.evaluate(()=>{match();state.app.mode='demo';draftDemoScene=null;paint()});prompt=await page.evaluate(()=>window.prompt());assert.match(prompt,/Partida · Demonstração/);assert.doesNotMatch(prompt,privateData);
  await page.evaluate(()=>{navigator.clipboard.writeText=async()=>{throw new Error('clipboard denied fixture')}});
  await page.locator('#match-copy-ai').click();assert.equal(await page.locator('#match-copy-ai').textContent(),'Use Ctrl+C');
  assert.doesNotMatch(await page.locator('.ai-quick-fallback').inputValue(),privateData);
  assert.equal(await page.locator('.ai-quick-fallback').evaluate(n=>document.activeElement===n && n.selectionStart===0 && n.selectionEnd===n.value.length),true);
  await page.getByText('Contexto para IA',{exact:true}).click();
  assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'open context/header overflow '+width);
  await page.getByText('Contexto para IA',{exact:true}).click();assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.deepEqual(errors,[]);await page.close();
 }
 console.log('PASS D08.5.124: isolated/Draft/live/Demo/frozen contexts, two canonical teams and kit estimates, observed objectives/stats/items/equipment by role, current clipboard at click, session chips clearing, privacy and responsive headers in 1440/800/480; no network.');
 } finally {await browser.close()}
})().catch(error=>{console.error(error);process.exitCode=1});
