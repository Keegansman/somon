'use strict';

// Isolated DOM fixture. No Companion server or personal data is loaded.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {chromium} = require(path.join(process.env.USERPROFILE,
  '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source = fs.readFileSync('web/app.js', 'utf8');
const css = fs.readFileSync('web/style.css', 'utf8');
const html = fs.readFileSync('web/index.html', 'utf8');
function section(first, last) {
  const start = source.indexOf(first), end = source.indexOf(last, start);
  assert(start >= 0 && end > start);
  return source.slice(start, end);
}

(async () => {
  const browser = await chromium.launch({headless:true, executablePath:
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  try {
    for (const width of [1440, 800, 480]) {
      const page = await browser.newPage();
      page.setDefaultTimeout(5000);
      await page.route('**/*', route => route.abort());
      await page.setViewportSize({width, height:1000});
      await page.setContent('<main id="view-builds"><section id="preparation-quick-build" class="d085-quick-build"></section></main>');
      await page.addStyleTag({content:css});
      await page.addScriptTag({content:`
        function element(tag, className='', text='') {
          const node=document.createElement(tag);
          node.className=className;
          node.textContent=text;
          return node;
        }
        const quickBuildViews=new WeakMap();
        const actions=[];
        const connected=true, stopped=false, preparationPlanning=false;
        const state={app:{mode:'live',paused:false},client_session:{available:false}};
        function quickBuildOptions() { return {build:{id:'fixture'}}; }
        function selectEditorialPurchasePlan(build,button,selection) { actions.push({build,selection}); }
        function showView(view, options) { actions.push({view,options}); }
        function refreshPreparationPersonal() {}
        function quickBuildExport(panel) {
          const node=element('button','','Copiar para IA');
          panel.append(node);
          return {};
        }
        function draftPlanSection(label,...children) {
          const node=element('details');
          node.append(element('summary','',label),...children);
          return node;
        }
        function championCardImage() {
          const image=element('img');
          image.alt='';
          image.src='data:image/svg+xml,'+encodeURIComponent(
            '<svg xmlns="http://www.w3.org/2000/svg" width="100" height="60"><rect width="100" height="60" fill="navy"/></svg>');
          return image;
        }
        ` +
        section('  function quickEquipmentButton(', '  function paintQuickEquipmentEditor(') +
        section('  function createPreparationCardShell(', '  function clearPreparationPersonal(') +
        section('  function createChampionLoadoutActions(', '  function setupQuickEquipmentEditor(') +
        section('  function renderChampionCardArt(', '  function renderChampionCardStats(') + `
        const panel=document.getElementById('preparation-quick-build');
        const shell=createPreparationCardShell(panel);
        quickBuildViews.set(panel,{shell,subject:{id:64,role:'JUNGLE'}});
        const view=quickBuildViews.get(panel);
        createChampionLoadoutActions(panel,shell.body,view,{
          id:'fixture',mode:'RIFT',primary:8000,secondary:8300,runes:[8010]
        });
        view.loadoutActions.slots=[1,2,3,4,5,6];
        view.loadoutActions.order=[1,2,3,4,5,6];
        paintChampionLoadoutActions(view);
        shell.title.append(element('h4','','Lee Sin'),element('p','','Caçador · Tier — · Patch 26.22'));
        const star=quickEquipmentButton('☆',()=>{
          const selected=star.getAttribute('aria-pressed')==='true';
          star.setAttribute('aria-pressed',String(!selected));
          star.textContent=selected?'☆':'★';
        },false,'preparation-favorite-star');
        star.setAttribute('aria-label','Favoritar campeão');
        star.setAttribute('aria-pressed','false');
        shell.title.querySelector('h4').append(star);
        shell.portrait.append(element('span','d085-quick-portrait','Lee'));
        const skills=Object.fromEntries([...'PQWER'].map(key=>[key,{name:key,description:'Descrição '+key}]));
        shell.skillOrder.append(renderChampionCardSkills({id:64,skills}, {
          scope:'variante',levels:[...'QWEQQRQWQWRWWEREEE'],reason:'Fixture isolada.'
        },shell.skills));
        shell.body.append(element('p','','Build da fixture'));
        shell.matchups.append(element('p','','Dados indisponíveis'));
        shell.art=renderChampionCardArt(shell.backdrop,shell.artAction,shell.skins,shell.skinStage,{
          id:64,skins:{'0':{name:'Lee Sin'},'1':{name:'Skin de teste'}}
        });
        window.fixture={shell,actions};
      `});

      const click = async label => {
        const button = page.getByRole('button', {name:label, exact:typeof label==='string'});
        await button.scrollIntoViewIfNeeded();
        const box = await button.boundingBox();
        assert(box, label);
        assert.equal(await button.evaluate(node => {
          const r=node.getBoundingClientRect();
          const hit=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
          return node===hit || node.contains(hit);
        }), true, label + ' deve receber o clique');
        await page.mouse.click(box.x+box.width/2, box.y+box.height/2);
      };
      const noArt = async () => assert.equal(await page.locator('dialog[open]').count(),0);
      await click('Favoritar campeão');
      assert.equal(await page.getByRole('button',{name:'Favoritar campeão',exact:true}).getAttribute('aria-pressed'),'true');
      assert.equal(await page.locator('.preparation-favorite-star').evaluate(node=>{
        const star=node.getBoundingClientRect(), title=node.parentElement.getBoundingClientRect();
        return Math.abs((star.top+star.height/2)-(title.top+title.height/2))<1;
      }),true,'Estrela alinhada ao centro do nome');
      await noArt();
      await page.waitForFunction(()=>document.querySelector('.d085-card-art-image').style.backgroundImage);
      const backdropState = () => page.locator('.d085-card-art-image').evaluate(node=>({
        width:node.getBoundingClientRect().width,height:node.getBoundingClientRect().height,
        size:getComputedStyle(node).backgroundSize,image:node.style.backgroundImage
      }));
      const initialBackdrop=await backdropState();
      for (const [name, key] of [['Confrontos','matchups'],['Skins','skins'],['Build','build']]) {
        const tab = page.getByRole('tab', {name, exact:true});
        const box = await tab.boundingBox();
        assert(box);
        await page.mouse.click(box.x+box.width/2,box.y+box.height/2);
        assert.equal(await tab.getAttribute('aria-selected'),'true',name);
        assert.equal(await page.locator('#preparation-card-panel-'+key).isVisible(),true);
        assert.equal(await page.locator('.d085-card-art-button').isVisible(),key==='skins');
        assert.deepEqual(await backdropState(),initialBackdrop,'Fundo estável ao alternar abas');
        await noArt();
      }
      await click('Ver amostra');
      assert.equal(await page.locator('.d085-personal-sample').isVisible(),true);
      assert.equal(await page.locator('.d085-loadout-info>p').isVisible(),false);
      assert.equal(await page.locator('.d085-quick-card .d085-loadout-actions').count(),0);
      const actionButtons=page.locator('.d085-card-personal-links button');
      assert.deepEqual(await actionButtons.allTextContents(),[
        'Ver amostra','Usar em Durante a partida','Enviar runas ao LoL'
      ]);
      assert.equal(await page.getByRole('button',{name:'Enviar runas ao LoL',exact:true}).isDisabled(),true);
      if(width===1440) {
        // D91 lengthened the guide label. Preserve the existing wrap without overlap.
        const boxes=await actionButtons.evaluateAll(nodes=>nodes.map(n=>{const r=n.getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom}}));
        for(let i=1;i<boxes.length;i++)assert(boxes[i].left>=boxes[i-1].right || boxes[i].top>=boxes[i-1].bottom,'Ações seguem alinhadas ou quebram sem sobreposição');
      }
      await click('Usar em Durante a partida');
      assert.equal(await page.evaluate(()=>fixture.actions.at(-1).build.id),'fixture');
      await page.locator('.d085-loadout-info>summary').click();
      assert.equal(await page.locator('.d085-loadout-info>p').isVisible(),true);
      assert.match(await page.locator('.d085-loadout-info>p').textContent(),/permissão/);
      await page.locator('.d085-loadout-info>summary').click();
      await noArt();
      assert.equal(await page.getByRole('button',{name:'Caderno de confrontos',exact:true}).count(),0);
      assert.equal(await page.getByRole('button',{name:'Ver favoritos contra este campeão',exact:true}).count(),0);
      await page.evaluate(()=>fixture.shell.body.append(Object.assign(document.createElement('div'),{style:'height:1800px'})));
      assert.deepEqual(await backdropState(),initialBackdrop,'Altura da build não muda o enquadramento');
      await noArt();
      const gap = await page.evaluate(() => {
        const menu=fixture.shell.heading.querySelector('.d085-card-menu').getBoundingClientRect();
        const links=fixture.shell.personal.links.getBoundingClientRect();
        return links.top-menu.bottom;
      });
      assert(gap>=0 && gap<=8,'Grupos de controles próximos');
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
      assert.equal(await page.locator('.d085-card-art-button').count(),1);
      assert.equal(await page.locator('.d085-card-art-button').isVisible(),false);
      const skinsTab=page.getByRole('tab',{name:'Skins',exact:true});
      const skinsBox=await skinsTab.boundingBox();
      await page.mouse.click(skinsBox.x+skinsBox.width/2,skinsBox.y+skinsBox.height/2);
      await click('Skin de teste');
      await click(/^Ampliar arte de /);
      assert.equal(await page.locator('dialog[open]').count(),1);
      assert.equal(await page.locator('dialog[open] img').getAttribute('alt'),'Skin de teste');
      await page.keyboard.press('Escape');
      await noArt();
      assert.equal(await page.locator('.d085-card-art-button').evaluate(node=>node===document.activeElement),true);
      assert.equal(await page.locator('.d085-skin-gallery-stage img').getAttribute('alt'),'Skin de teste');
      await page.getByRole('tab',{name:'Build',exact:true}).focus();
      await page.keyboard.press('ArrowRight');
      assert.equal(await page.getByRole('tab',{name:'Confrontos',exact:true}).getAttribute('aria-selected'),'true');
      await page.close();
    }
    const legacyPage=await browser.newPage();
    await legacyPage.route('**/*',route=>route.abort());
    await legacyPage.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/gi,''));
    await legacyPage.addStyleTag({content:css});
    await legacyPage.evaluate(()=>{
      document.querySelectorAll('.view').forEach(node=>{node.hidden=true;});
      document.getElementById('view-builds').hidden=false;
      document.getElementById('preparation-preview').hidden=false;
      document.getElementById('personal-area').hidden=false;
    });
    assert.equal(await legacyPage.locator('#preparation-legacy').getAttribute('inert'),'');
    assert.equal(await legacyPage.locator('#preparation-preview').isVisible(),false);
    assert.equal(await legacyPage.locator('#personal-area').isVisible(),false);
    assert.equal(await legacyPage.locator('#preparation-rune-destination').isVisible(),false);
    assert.equal(await legacyPage.locator('#preparation-search').isVisible(),false);
    await legacyPage.close();
    const toolbarStart=html.indexOf('<div class="preparation-workspace">');
    const toolbarEnd=html.indexOf('<section id="preparation-quick-build"',toolbarStart);
    for (const width of [1440,800,480]) {
      const page=await browser.newPage({viewport:{width,height:1000}});
      await page.setContent('<main id="view-builds">'+html.slice(toolbarStart,toolbarEnd)+'</div></div></main>');
      await page.addStyleTag({content:css});
      await page.evaluate(()=>{
        document.querySelector('#preparation-fields').disabled=false;
        document.querySelector('#preparation-gallery-toggle').hidden=false;
        document.querySelector('#preparation-gallery-search').hidden=true;
        document.querySelector('#preparation-mode-field').hidden=false;
        document.querySelector('#preparation-role-field').hidden=false;
        const role=document.createElement('button');
        role.textContent='Caçador';
        role.className='preparation-role-chip';
        document.querySelector('#preparation-role-availability').append(role);
        document.querySelector('#preparation-shortcuts').textContent='Favoritos · Recentes';
      });
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
      const toolbar=page.locator('.preparation-fields');
      assert.equal(await toolbar.locator('#preparation-gallery-toggle').isVisible(),true);
      assert.equal(await toolbar.locator('#preparation-follow-client').isVisible(),true);
      assert.equal(await toolbar.locator('#preparation-follow-client').getAttribute('aria-pressed'),'true');
      assert.equal(await toolbar.locator('.preparation-toolbar-options').count(),0);
      assert.equal(await page.locator('#preparation-use-client').count(),0);
      const status=page.locator('#preparation-search-status');
      assert.equal(await status.isVisible(),false);
      assert.equal(await status.evaluate(node=>node.getBoundingClientRect().height),0);
      await status.evaluate(node=>{node.textContent='Falha de consulta da fixture';});
      assert.equal(await status.isVisible(),true,'Falha permanece visível');
      await status.evaluate(node=>{node.textContent='';});
      assert.equal(await status.evaluate(node=>node.getBoundingClientRect().height),0);
      await page.evaluate(()=>{
        const preview=document.createElement('section');
        preview.id='preparation-preview';
        preview.textContent='Conteúdo avançado da fixture';
        document.querySelector('.preparation-detail').append(preview);
        const button=document.querySelector('#preparation-search');
        button.hidden=false;
        button.disabled=false;
      });
      await page.addScriptTag({content:`
        const connected=true,stopped=false,preparationApplying=false,preparationSearching=false;
        const preparationPreview={champion:{id:64},role:'JUNGLE'};
        const $=id=>document.getElementById(id);
        const preparationSelection=()=>({champion_id:64,role:'JUNGLE'});
        const preparationMode=()=> 'RIFT';
        function searchPreparation(){throw new Error('Não deve buscar ao alternar uma prévia carregada');}
      `+section('  function togglePreparationAdvanced(', '  async function applyPreparation(')+`
        document.getElementById('preparation-form').addEventListener('submit',togglePreparationAdvanced);
      `});
      await page.locator('#preparation-search').click();
      assert.equal(await page.locator('#preparation-preview').isVisible(),false);
      await page.locator('#preparation-search').click();
      assert.equal(await page.locator('#preparation-preview').isVisible(),true);
      assert.equal(await status.isVisible(),false);
      await page.close();
    }
    console.log('PASS fundo estável entre abas e alturas; ampliação, Esc e foco em 1440, 800 e 480 px.');
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode=1; });
