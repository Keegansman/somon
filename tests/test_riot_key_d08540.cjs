'use strict';
// Real DOM and application request helper, isolated fetch fixtures only.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,'.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'),html=fs.readFileSync('web/index.html','utf8'),css=fs.readFileSync('web/style.css','utf8');
const cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const first=html.indexOf('<section class="panel riot-api-help-panel"'),last=html.indexOf('</section>',first)+10;
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  try {
    for(const width of [1440,800,480]) {
      const page=await browser.newPage({viewport:{width,height:900}});
      await page.route('**/*',route=>route.abort());
      await page.setContent('<main style="padding:12px">'+html.slice(first,last)+'</main>');
      await page.addStyleTag({content:css});
      await page.addScriptTag({content:`
        const $=id=>document.getElementById(id),token='fixture-local-session',riotAccounts={};
        let selected='fixture',mode='pending',finish=null;
        const selectedRiotProfile=()=>({id:selected});
        const message='Falha na Riot API: 403 - Forbidden - fixture <b>sem HTML</b> (Rota: https://americas.api.riotgames.com/riot/account/v1/accounts/by-riot-id/{gameName}/{tagLine})';
        const requests=[];
        window.fetch=async(path,options)=>{
          requests.push({path,method:options.method,body:options.body});
          if(mode==='pending') return new Promise(resolve=>finish=()=>resolve({ok:true,json:async()=>({ok:true,profile_id:'fixture',message:'Conexão bem-sucedida! Conta encontrada (PUUID confirmado).'})}));
          return {ok:true,json:async()=>({ok:false,message})};
        };
        let submits=0;$('riot-key-form').addEventListener('submit',event=>{event.preventDefault();submits++;});
      `+cut('  async function api(', '  function showView(')+
        cut('  function riotApiFailureMessage(', '  function homeMatchKda(')+
        cut('  async function testRiotKeyConnection(', '  function renderOfficialHistory(')+`
        window.release=()=>finish();window.fail=()=>mode='failure';window.pending=()=>mode='pending';
        window.switchAccount=()=>selected='other';window.sent=()=>requests;window.submitCount=()=>submits;
        window.historyError=()=>officialSyncMessage({profile_id:'fixture',sync:{profile_id:'fixture',state:'interrupted',message:'genérica',
          diagnostic:{http_status:400,message:'Bad Request - fixture',url:'https://americas.api.riotgames.com/lol/match/v5/matches/by-puuid/{puuid}/ids'}}});
      `});
      assert.equal((await page.evaluate(()=>sent())).length,0,'Nenhum teste automático na abertura');
      const button=page.locator('#riot-key-test');assert.equal(await button.getAttribute('type'),'button');
      await page.locator('#riot-key-input').fill('UNSAVED-SECRET-NOT-TO-SEND');
      await button.click();assert.equal(await button.isDisabled(),true);
      const sent=await page.evaluate(()=>sent());assert.equal(sent.length,1);
      assert.equal(sent[0].path,'/api/riot/key-test');assert.equal(sent[0].method,'POST');
      assert.deepEqual(JSON.parse(sent[0].body),{profile_id:'fixture'});
      assert.equal(await page.evaluate(()=>submitCount()),0);
      await page.evaluate(()=>release());
      await page.waitForFunction(()=>document.getElementById('riot-key-status').textContent.includes('bem-sucedida'));
      assert.equal(await button.isEnabled(),true);
      await page.evaluate(()=>fail());await button.focus();await page.keyboard.press('Enter');
      await page.waitForFunction(()=>document.getElementById('riot-key-status').textContent.includes('403'));
      assert.match(await page.locator('#riot-key-status').textContent(),/403.*Forbidden.*Rota: https/);
      assert.equal(await page.locator('#riot-key-status b').count(),0,'Mensagem é texto, sem HTML executável');
      assert.match(await page.evaluate(()=>historyError()),/400 - Bad Request - fixture/);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      await page.evaluate(()=>pending());await button.click();await page.evaluate(()=>{switchAccount();release();});
      await page.waitForFunction(()=>document.getElementById('riot-key-status').textContent.includes('Conta alterada'));
      await page.close();
    }
    console.log('PASS D08.5.40 DOM: clique/teclado, requisição explícita sem chave no corpo, erro HTTP/URL em texto, conta alterada e 1440/800/480 px.');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
