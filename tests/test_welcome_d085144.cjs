'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8'),source=fs.readFileSync('web/app.js','utf8');
const start=source.indexOf('  // D08.5.144: first access'),end=source.indexOf('  // End first-access helpers.',start);
(async()=>{const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
try{for(const width of [1440,800,480]){
 const page=await browser.newPage({viewport:{width,height:900}}),errors=[];page.on('pageerror',e=>errors.push(e.message));await page.route('**/*',r=>r.abort());
 await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,''));await page.addStyleTag({content:css});
 await page.addScriptTag({content:`
 const $=id=>document.getElementById(id),setText=(id,value)=>$(id).textContent=value;
 let state={app:{mode:'live'}},riotAccounts={profiles:[],main_id:null},welcomeTimer=null,welcomeController=null,welcomeBusy=false,welcomeCandidate=null,welcomeGeneration=0;
 let reply={connected:false},delayed=false,pendingResolve=null;const calls=[],toasts=[],views=[];
 async function api(url,options={}){calls.push({url,body:options.body});if(url==='/api/lcu/current-account'){if(delayed)return new Promise(resolve=>pendingResolve=resolve);return reply;}if(url==='/api/welcome/account'){const profile={id:'a'.repeat(32),riot_id:options.body.riot_id,region:options.body.region};return {ok:true,profiles:[profile],main_id:profile.id,selected_id:profile.id};}throw Error('Unexpected request '+url)}
 function applyRiotAccounts(result){riotAccounts=result;renderWelcome()}function showView(view){views.push(view)}function toast(text){toasts.push(text)}async function refreshState(){}async function updateSettings(patch){state.app.mode=patch.mode;renderWelcome()}
 ${source.slice(start,end)}initializeWelcome();renderWelcome();
 `});
 assert.ok(await page.locator('#welcome-screen').isVisible());assert.equal(await page.locator('.app-shell').isVisible(),false);
 if(process.env.SETUP_QA_WELCOME_CAPTURE)await page.waitForTimeout(350);
 if(process.env.SETUP_QA_WELCOME_CAPTURE)await page.screenshot({path:path.join(process.env.SETUP_QA_WELCOME_CAPTURE,`welcome-${width}.png`)});
 assert.ok(await page.evaluate(()=>welcomeTimer!==null));
 await page.evaluate(async()=>{clearTimeout(welcomeTimer);await pollWelcomeAccount()});assert.equal(await page.evaluate(()=>calls.filter(c=>c.url==='/api/welcome/account').length),0);
 await page.evaluate(()=>{riotAccounts={profiles:[{id:'existing',riot_id:'Existente#BR'}],main_id:'existing'};renderWelcome()});assert.equal(await page.locator('#welcome-screen').isVisible(),false);
 await page.evaluate(()=>{riotAccounts={profiles:[],main_id:null};state.app.mode='demo';renderWelcome()});assert.equal(await page.locator('#welcome-screen').isVisible(),false);
 await page.evaluate(()=>{state.app.mode='live';reply={connected:true,game_name:'PAI DA ANNIE',tag_line:'PAI',region:'BR1',confirmation_token:'trusted'};renderWelcome()});
 await page.waitForFunction(()=>riotAccounts.main_id!==null,{},{timeout:6500});
 assert.equal(await page.locator('#welcome-screen').isVisible(),false);
 assert.equal(await page.evaluate(()=>calls.filter(c=>c.url==='/api/welcome/account').length),1);
 assert.deepEqual(await page.evaluate(()=>calls.find(c=>c.url==='/api/welcome/account').body),{riot_id:'PAI DA ANNIE#PAI',region:'BR1',confirmation_token:'trusted'});
 assert.ok((await page.evaluate(()=>toasts.at(-1))).includes('pelo cliente do LoL'));assert.equal(await page.evaluate(()=>views.at(-1)),'home');
 await page.evaluate(()=>{riotAccounts={profiles:[],main_id:null};welcomeCandidate=null;renderWelcome()});
 await page.locator('#welcome-manual > summary').focus();await page.keyboard.press('Enter');
 assert.equal(await page.locator('#welcome-manual').evaluate(n=>n.open),true);
 await page.locator('#welcome-name').fill('Manual');await page.locator('#welcome-tag').fill('#TAG');await page.locator('#welcome-region').selectOption('NA1');
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'manual overflow '+width);
 if(process.env.SETUP_QA_WELCOME_CAPTURE)await page.waitForTimeout(350);
 if(process.env.SETUP_QA_WELCOME_CAPTURE)await page.screenshot({path:path.join(process.env.SETUP_QA_WELCOME_CAPTURE,`manual-${width}.png`)});
 await page.locator('#welcome-continue').click();await page.waitForFunction(()=>riotAccounts.main_id!==null);
 assert.deepEqual(await page.evaluate(()=>calls.filter(c=>c.url==='/api/welcome/account').at(-1).body),{riot_id:'Manual#TAG',region:'NA1'});
 await page.evaluate(()=>{riotAccounts={profiles:[],main_id:null};$('welcome-manual').open=false;renderWelcome()});await page.waitForTimeout(30);
 await page.evaluate(async()=>{clearTimeout(welcomeTimer);reply={connected:true,game_name:'Região pendente',tag_line:'TEST',region:null};await pollWelcomeAccount()});
 assert.equal(await page.locator('#welcome-manual').evaluate(n=>n.open),true);assert.equal(await page.locator('#welcome-region').inputValue(),'');
 assert.equal(await page.evaluate(()=>calls.filter(c=>c.url==='/api/welcome/account').length),2,'unknown region needs confirmation');
 await page.evaluate(()=>{$('welcome-manual').open=false;renderWelcome()});await page.waitForTimeout(30);
 await page.evaluate(async()=>{clearTimeout(welcomeTimer);delayed=true;window.pendingPoll=pollWelcomeAccount()});
 await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:true});document.dispatchEvent(new Event('visibilitychange'));pendingResolve({connected:true,game_name:'Tardia',tag_line:'BR',region:'BR1'})});await page.evaluate(()=>window.pendingPoll);
 assert.equal(await page.evaluate(()=>welcomeTimer),null);assert.equal(await page.evaluate(()=>calls.filter(c=>c.url==='/api/welcome/account').length),2,'late response must not save');
 await page.evaluate(()=>{Object.defineProperty(document,'hidden',{configurable:true,value:false});delayed=false;document.dispatchEvent(new Event('visibilitychange'))});
 await page.locator('#welcome-demo').click();assert.equal(await page.evaluate(()=>state.app.mode),'demo');assert.equal(await page.locator('#welcome-screen').isVisible(),false);
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),'overflow '+width);assert.deepEqual(errors,[]);await page.close();
}}finally{await browser.close()}
console.log('PASS D08.5.144: waiting/existing/Demo states, automatic connection, manual form, token payload, keyboard, hidden-tab cancellation and 1440/800/480 without overflow.');
})().catch(e=>{console.error(e);process.exitCode=1});
