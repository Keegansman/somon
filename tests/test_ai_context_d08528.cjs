'use strict';
// Isolated HTML only: no application, server, personal data or external AI.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(path.join(process.env.USERPROFILE,
  '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source = fs.readFileSync('web/app.js', 'utf8');
const css = fs.readFileSync('web/style.css', 'utf8');
const section = (first, last) => source.slice(source.indexOf(first), source.indexOf(last, source.indexOf(first)));
(async () => {
  const browser = await chromium.launch({headless:true,
    executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  try {
    for (const width of [1440, 800, 480]) {
      const page = await browser.newPage({viewport:{width,height:1000}});
      await page.route('**/*', route => route.abort());
      await page.setContent('<main id="view-builds"><section id="panel" class="d085-quick-build"></section></main>');
      await page.addStyleTag({content:css});
      await page.addScriptTag({content:`
        function element(tag, cls='', text='') {
          const node=document.createElement(tag);node.className=cls;node.textContent=text;return node;
        }
        function draftPlanSection(label,...nodes) {
          const result=element('details');result.append(element('summary','',label),...nodes);return result;
        }
        const state={app:{mode:'live'}}, connected=true, stopped=false;
        const quickBuildCatalog={patch:'26.22'}, d07RoleLabels={JUNGLE:'Caçador'};
        const quickBuildChampion=()=>({name:'Lee Sin'}), quickItemName=id=>'Item '+id;
        const plannedQuickSlots=()=>[null,null,null,null,null,null];
        const preparationSituationalChoices=()=>[], playersCurrent=()=>false;
        Object.defineProperty(navigator,'clipboard',{value:{writeText:async value=>{window.copied=value;}}});
      ` + section('  async function copyQuickBuild(', '  function renderQuickBuild(') +
        section('  function quickBuildExport(', '  const d07TabRoles =') + `
        const widget=quickBuildExport(document.getElementById('panel'),true);
        paintQuickBuildExport(widget,{id:64,mode:'RIFT',preparation:true},
          {build:{id:'fixture',label:'Principal',mode:'RIFT',items:{starter:[],situational:[]}},role:'JUNGLE'},
          {runes:[]},false,null);
      `});
      assert.equal(await page.getByRole('textbox',{name:'Resumo da build para copiar'}).isVisible(),false);
      assert.equal(await page.locator('details.d085-quick-export').evaluate(node=>node.open),false);
      await page.getByText('Contexto para IA',{exact:true}).click();
      const input=await page.locator('.d085-export-input').boundingBox(),action=await page.locator('.d085-export-action').boundingBox();
      if(width>860){assert.ok(Math.abs(input.y-action.y)<1);assert.ok(action.x>=input.x+input.width+15);}
      else assert.ok(action.y>=input.y+input.height+15);
      assert.equal(await page.locator('.d085-export-input textarea').evaluate(n=>n.getBoundingClientRect().height),84);
      assert.ok(Math.abs((await page.locator('.d085-export-copy').boundingBox()).width-action.width)<1);
      assert.deepEqual(await page.locator('.d085-export-chips').first().locator('span').allTextContents(),['Lee Sin','Caçador','Principal','Consulta']);
      assert.equal(await page.locator('.is-covered').first().textContent(),'✓ Runas e itens');
      assert.equal(await page.locator('.d085-export-action>details').evaluate(n=>getComputedStyle(n).borderWidth),'0px');
      await page.getByRole('combobox',{name:'Objetivo da consulta para IA'}).selectOption('lanes');
      await page.getByRole('textbox',{name:'Pergunta personalizada para IA'}).fill('Compare opções');
      await page.getByRole('button',{name:'Copiar contexto para IA'}).click();
      assert.match(await page.evaluate(()=>window.copied),/Somente para estudo pré-partida/);
      assert.match(await page.evaluate(()=>window.copied),/Compare opções/);
      assert.equal(await page.locator('.d085-export-copy').evaluate(n=>n.dataset.copied==='true'),true);
      await page.getByText('Ver contexto completo',{exact:true}).click();
      await page.getByRole('textbox',{name:'Resumo da build para copiar'}).waitFor({state:'visible'});
      assert.equal(await page.getByRole('textbox',{name:'Resumo da build para copiar'}).isVisible(),true);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
      const copied=await page.evaluate(()=>window.copied);
      await page.getByText('Contexto para IA',{exact:true}).click();
      assert.equal(await page.locator('.d085-export-input').isVisible(),false);
      await page.getByText('Contexto para IA',{exact:true}).click();
      assert.equal(await page.getByRole('textbox',{name:'Pergunta personalizada para IA'}).inputValue(),'Compare opções');
      await page.getByRole('button',{name:'Copiar contexto para IA'}).click();
      assert.equal(await page.evaluate(()=>window.copied),copied,'collapse preserves generated text');
      assert.equal(await page.locator('.d085-export-copy').evaluate(n=>n.dataset.copied==='true'),true,'feedback with full context already visible');
      await page.evaluate(()=>{navigator.clipboard.writeText=async()=>{throw new Error('blocked fixture')}});
      await page.getByRole('textbox',{name:'Pergunta personalizada para IA'}).fill('Cópia manual');
      await page.getByRole('button',{name:'Copiar contexto para IA'}).click();
      assert.equal(await page.locator('.d085-export-copy').evaluate(n=>n.dataset.copied==='true'),false);
      assert.ok((await page.getByRole('textbox',{name:'Resumo da build para copiar'}).inputValue()).includes('Cópia manual'));
      assert.ok((await page.locator('[role="status"]').textContent()).includes('Ctrl+C'));
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
      await page.close();
    }
    console.log('PASS D08.5.123 / D08.5.28: responsive two-column input/action layout, real context chips, full-width copy/feedback, 84px question, preserved text on collapse, clipboard/manual fallback and 1440/800/480 without overflow or network.');
  } finally { await browser.close(); }
})().catch(error => { console.error(error); process.exitCode=1; });
