'use strict';
// Real markup, renderers and event handlers; mocked API, no application/user storage.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>{const x=source.indexOf(a),y=source.indexOf(b,x);assert(x>=0&&y>x,a);return source.slice(x,y)};
const go=source.split('\n').find(line=>line.includes('document.querySelectorAll("[data-go]").forEach'));
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',route=>route.abort());
 await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));await page.addStyleTag({content:css});
 await page.addScriptTag({content:`
 const $=id=>document.getElementById(id),element=(tag,cls='',text='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n},setText=(id,t)=>$(id).textContent=t;
 let currentView='settings',riotEditing=null,riotDetected=null,nativeRiotIdentityLoaded=false;
 let riotAccounts={profiles:[{id:'one',riot_id:'Conta principal#TEST',region:'BR1'},{id:'two',riot_id:'Conta secundária#TEST',region:'NA1'}],main_id:'one',selected_id:'one',auto_sync:false};
 const calls=[],confirms=[],toasts=[];let confirmResult=true,connection={configured:true,available:true},detectFailure=false;
 window.confirm=message=>{confirms.push(message);return confirmResult};
 const publishNativeHeaderIdentity=()=>{},applyRiotSyncTopbar=()=>{},toast=(message)=>toasts.push(message);
 function selectedRiotProfile(){return riotAccounts.profiles.find(p=>p.id===riotAccounts.selected_id)}
 function showView(view){calls.push({view});currentView=view}
 async function api(url,options={}){calls.push({url,options});if(url==='/api/riot/connection'){if(connection.fail)throw Error('fixture offline');return connection}if(url==='/api/riot-profiles/detect'){if(detectFailure)throw Error('Cliente LoL fechado');return {riot_id:'Detectada#TEST',has_puuid:true,confirmation_token:'fixture-confirmation'}}if(url==='/api/riot/mastery?all=1')return {profile_id:riotAccounts.selected_id,complete:true,state:'ready',entries:[]};throw Error('Unexpected API '+url)}
 async function requestRiotAccounts(options={}){calls.push({url:'/api/riot-profiles',options});const b=options.body;if(!b)return true;
 if(b.action==='create')riotAccounts.profiles.push({id:'new',riot_id:b.riot_id,region:b.region});
 if(b.action==='edit')Object.assign(riotAccounts.profiles.find(p=>p.id===b.id),{riot_id:b.riot_id,region:b.region});
 if(b.action==='select')riotAccounts.selected_id=b.id;if(b.action==='main')riotAccounts.main_id=b.id;
 if(b.action==='remove')riotAccounts.profiles=riotAccounts.profiles.filter(p=>p.id!==b.id);
 if(b.action==='auto_sync')riotAccounts.auto_sync=b.enabled;return true}
 ${cut('  function resetRiotForm()', '  $("riot-key-form").addEventListener(')}
 ${cut('  $("riot-profile-cancel").addEventListener(', '  function activateHomeQueue(')}
 let masteryExplorerSerial=0,masteryExplorerProfile=null,masteryExplorerRows=[],masteryExplorerTimer=null,homeMasteryData=null,homeMasteryProfile=null,mapCalls=0;
 function closeMasteryExplorer(){masteryExplorerSerial++;clearTimeout(masteryExplorerTimer);if($('mastery-explorer').open)$('mastery-explorer').close()}
 function selectMasteryTab(){}function renderMasteryMap(){mapCalls++}function renderMasteryList(){}function renderHomeMastery(){}
 ${cut('  function openMasteryExplorer()', '  function renderHomeMastery()')}
 $('riot-mastery-open').addEventListener('click',openMasteryExplorer);$('mastery-explorer-close').addEventListener('click',closeMasteryExplorer);
 ${go}
 for(const view of document.querySelectorAll('.view'))view.hidden=view.id!=='view-settings';resetRiotForm();loadRiotAccounts();
 `});
 const rows=page.locator('.riot-profile-row');assert.equal(await rows.count(),2);assert.equal(await page.locator('#riot-profile-count').textContent(),'2');
 assert.equal(await page.locator('.riot-profile-secondary>form').count(),1);assert.equal(await page.locator('.riot-profile-secondary>.riot-profile-mastery').count(),1);
 const left=await page.locator('.riot-accounts-card').boundingBox(),right=await page.locator('#riot-profile-form').boundingBox();
 if(width>900){assert.ok(right.x>left.x+left.width);assert.ok(Math.abs(right.y-left.y)<1)}else assert.ok(right.y>=left.y+left.height);
 assert.ok((await page.locator('#view-riot-profile').boundingBox()).width<=1120);
 assert.equal(await page.locator('#riot-api-status').textContent(),'Riot API configurada');assert.equal(await page.locator('#riot-api-status').evaluate(n=>getComputedStyle(n).color),'rgb(83, 217, 172)');
 assert.equal(await rows.first().locator('.is-main').textContent(),'Principal');assert.equal(await rows.first().locator('.is-selected').textContent(),'Selecionada');
 await rows.nth(1).getByRole('button',{name:'Selecionar',exact:true}).click();assert.equal(await rows.nth(1).locator('.is-selected').count(),1);
 await rows.nth(1).getByRole('button',{name:'Definir principal'}).click();assert.equal(await rows.nth(1).locator('.is-main').count(),1);
 await rows.nth(1).getByRole('button',{name:'Editar',exact:true}).click();assert.equal(await page.locator('#riot-profile-id').inputValue(),'Conta secundária#TEST');assert.equal(await page.locator('#riot-profile-form').getAttribute('data-mode'),'edit');
 await page.locator('#riot-profile-id').fill('Editada#TEST');await page.locator('#riot-profile-save').click();assert.match(await rows.nth(1).textContent(),/Editada#TEST/);assert.equal(await page.locator('#riot-profile-cancel').isVisible(),false);
 await rows.first().getByRole('button',{name:'Editar',exact:true}).click();await page.locator('#riot-profile-cancel').click();assert.equal(await page.locator('#riot-profile-id').inputValue(),'');
 await page.locator('#riot-profile-id').fill('Nova#TEST');await page.locator('#riot-profile-region').selectOption('EUW1');await page.locator('#riot-profile-save').click();assert.equal(await rows.count(),3);assert.equal(await page.locator('#riot-profile-count').textContent(),'3');
 await page.evaluate(()=>confirmResult=false);await rows.last().getByRole('button',{name:'Remover'}).click();assert.equal(await rows.count(),3);
 await page.evaluate(()=>confirmResult=true);await rows.last().getByRole('button',{name:'Remover'}).click();assert.equal(await rows.count(),2);
 await page.locator('#riot-auto-sync').check();assert.equal(await page.evaluate(()=>riotAccounts.auto_sync),true);await page.locator('#riot-auto-sync').uncheck();
 await page.locator('#riot-profile-detect').click();assert.equal(await page.locator('#riot-profile-id').inputValue(),'Detectada#TEST');await page.locator('#riot-profile-save').click();
 assert.ok(await page.evaluate(()=>calls.some(c=>c.options?.body?.confirmation_token==='fixture-confirmation')));
 await page.evaluate(()=>detectFailure=true);await page.locator('#riot-profile-detect').click();assert.match(await page.locator('#riot-profile-detected').textContent(),/Cliente LoL fechado/);
 await page.locator('#riot-mastery-open').click();assert.equal(await page.locator('#mastery-explorer').evaluate(n=>n.open),true);await page.waitForFunction(()=>mapCalls===1);await page.locator('#mastery-explorer-close').click();
 await page.locator('.riot-api-help-link').click();assert.equal(await page.evaluate(()=>calls.at(-1).view),'settings');
 await page.evaluate(()=>{currentView='settings';connection={configured:false,available:false};loadRiotConnection()});await page.waitForFunction(()=>document.getElementById('riot-api-status').textContent==='Riot API sem chave');
 await page.evaluate(()=>{connection={configured:true,available:false,retry_after_seconds:30};loadRiotConnection()});await page.waitForFunction(()=>document.getElementById('riot-api-status').textContent.includes('pausa'));
 await page.evaluate(()=>{connection={fail:true};loadRiotConnection()});await page.waitForFunction(()=>document.getElementById('riot-api-status').dataset.state==='error');
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'page overflow '+width);
 for(const box of await page.locator('#view-riot-profile .panel,.riot-profile-row').all())assert.ok(await box.evaluate(n=>n.scrollWidth<=n.clientWidth+1),'card overflow '+width);
 await page.evaluate(()=>{riotAccounts.profiles=[];renderRiotAccounts()});assert.equal(await page.locator('#riot-profile-count').textContent(),'0');assert.match(await page.locator('#riot-profile-status').textContent(),/Nenhuma conta/);
 assert.deepEqual(errors,[]);await page.close();
}}finally{await browser.close()}
console.log('PASS D08.5.131: 1120px/duas colunas e empilhamento, status/contador, CRUD/cancelamentos, seleção/principal, auto-sync, detecção/token/erro, ajuda e maestrias em 1440/800/480 sem overflow.');
})().catch(error=>{console.error(error);process.exitCode=1});
