'use strict';
// Isolated presentation fixtures, never imported as real matchup statistics.
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,
  '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'), css=fs.readFileSync('web/style.css','utf8');
const generated=JSON.parse(fs.readFileSync('offline-data/demo-matchups-26.22.json','utf8'));
const extract=(first,last)=>source.slice(source.indexOf(first),source.indexOf(last,source.indexOf(first)));
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  try {
    for(const width of [1440,800,480]) {
      const page=await browser.newPage({viewport:{width,height:1100}});
      await page.route('**/*',route=>route.abort());
      await page.setContent('<main id="panel" style="padding:16px"></main>');
      await page.addStyleTag({content:css});
      await page.addScriptTag({content:`
        function element(tag,cls='',text=''){const node=document.createElement(tag);node.className=cls;node.textContent=text;return node;}
        function draftPlanSection(label,...nodes){const result=element('details');result.append(element('summary','',label),...nodes);return result;}
        const numberText=value=>value.toLocaleString('pt-BR');
        const state={app:{mode:'live'}};
        const d07RoleLabels={JUNGLE:'Caçador',TOP:'Topo',MID:'Meio',SUPPORT:'Suporte'};
        const quickBuildChampion=player=>({name:({64:'Lee Sin',24:'Jax',78:'Poppy',103:'Ahri',89:'Nome de campeão muito comprido para testar a quebra'})[player.champion_id]});
      `+extract('  function gameAsset(', '  function purchaseOverlayControls(')+
        extract('  function renderChampionCardStats(', '  function paintQuickEquipmentSituations(')+`
        const row=(opponentId,wins)=>({champion_id:64,opponentId,context:{patch:'26.22',queue:420,region:'BR',tier:'all',role:'JUNGLE',opponent_role:'JUNGLE'},
          evidence:{rate:wins/2,games:200,source:{authorized:true,name:'Fonte sintética isolada para verificar textos longos e quebra responsiva'}}});
        const panel=document.getElementById('panel');
        const duo=()=>{const result=row(103,108);result.context={...result.context,comparison_type:'ally_role',team_relation:'ally',opponent_role:'MID'};return result;};
        window.renderStats=populated=>panel.replaceChildren(renderChampionCardStats(populated?{
          mesma_rota:[row(24,93),row(78,111),row(89,100)],duplas_mesma_rota:[duo()]
        }:null,64));
        window.renderDemo=mode=>{
          state.app.mode=mode;
          const synthetic=entry=>({...entry,kind:'statistical-demo',evidence:{...entry.evidence,
            source:{name:'Demonstração sintética local',authorized:false,synthetic:true}}});
          panel.replaceChildren(renderChampionCardStats({mesma_rota:[synthetic(row(24,93)),synthetic(row(78,111))],
            duplas_mesma_rota:[synthetic(duo())]},64,'demo'));
        };
        window.renderLocal=()=>{
          state.app.mode='live';
          const local=entry=>({...entry,kind:'statistical-local-generated',context:{...entry.context,tier:'emerald_plus'},
            evidence:{...entry.evidence,source:{name:'Base local gerada',authorized:false,synthetic:true,catalog:'bundled-generated'}}});
          panel.replaceChildren(renderChampionCardStats({mesma_rota:[local(row(24,93)),local(row(78,111))],
            duplas_mesma_rota:[local(duo())]},64));
        };
        window.renderBatch=(rows,id)=>{
          state.app.mode='live';
          const groups={mesma_rota:[],duplas_mesma_rota:[]};
          for(const entry of rows) groups[entry.comparison_type==='lane'?'mesma_rota':'duplas_mesma_rota'].push({
            ...entry,opponentId:entry.opponent_id,kind:'statistical-local-generated',context:entry,
            evidence:{games:entry.games,rate:100*entry.wins/entry.games,source:{name:'Base local gerada',synthetic:true,
              authorized:false,catalog:'bundled-generated'}}});
          panel.replaceChildren(renderChampionCardStats(groups,id));
        };
        renderStats(false);
      `});
      const columns=page.locator('.d085-matchup-column');
      assert.equal(await columns.count(),3);
      assert.equal(await page.locator('.d085-matchup-empty').count(),3);
      assert.equal(await page.locator('.d085-matchup-item').count(),0);
      assert.equal(await page.getByText('Dados indisponíveis',{exact:true}).count(),0);
      const layout=await page.locator('.d085-card-stats').evaluate(node=>getComputedStyle(node).gridTemplateColumns.split(' ').filter(size=>parseFloat(size)>0).length);
      assert.equal(layout,width===1440?3:width===800?2:1);
      assert.deepEqual(await columns.evaluateAll(nodes=>nodes.map(node=>getComputedStyle(node).borderTopColor)),[
        'rgb(235, 87, 87)','rgb(39, 174, 96)','rgb(41, 211, 255)']);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      await page.evaluate(()=>renderStats(true));
      assert.equal(await page.locator('.d085-matchup-rate').first().textContent(),'46,5%');
      assert.match(await page.locator('.d085-matchup-rate').first().getAttribute('aria-label'),/Lee Sin.*contra Jax/);
      assert.match(await page.locator('.d085-matchup-column--synergy .d085-matchup-rate').getAttribute('aria-label'),/Lee Sin.*ao lado de Ahri/);
      assert.equal(await page.locator('.d085-matchup-empty').count(),0);
      const portrait=page.locator('.d085-matchup-portrait').first();
      const frame=await portrait.boundingBox();assert.equal(frame.width,44);assert.equal(frame.height,44);
      // Exercise the existing neutral fallback without requesting images externally.
      await portrait.locator('img').evaluate(image=>image.dispatchEvent(new Event('error')));
      assert.equal(await portrait.locator('.game-icon-fallback').isVisible(),true);
      await page.getByText('Recortes em equilíbrio (50%)',{exact:true}).click();
      assert.equal(await page.locator('.d085-matchup-item--neutral').isVisible(),true);
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      await page.evaluate(()=>renderStats(false));
      assert.equal(await page.locator('.d085-matchup-item').count(),0,'Troca limpa os cartões anteriores');
      await page.evaluate(()=>renderDemo('demo'));
      assert.equal(await page.locator('.d085-matchup-demo-notice').count(),0);
      assert.equal(await page.locator('.d085-matchup-item').count(),3);
      assert.equal(await page.locator('.d085-matchup-rate').first().textContent(),'46,5%');
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      await page.evaluate(()=>renderDemo('live'));
      assert.equal(await page.locator('.d085-matchup-item').count(),0,'Modo real rejeita payload sintético');
      await page.evaluate(()=>renderLocal());
      assert.equal(await page.locator('.d085-matchup-item').count(),3,'Consulta normal permite a base local identificada');
      assert.equal(await page.locator('.d085-matchup-origin').count(),0);
      assert.equal(await page.locator('.d085-matchup-demo-notice').count(),0);
      assert.equal(await page.locator('.d085-matchup-rate').first().textContent(),'46,5%');
      const localCard=page.locator('.d085-matchup-item').first();
      assert.match(await localCard.getAttribute('title'),/sintéticos, sem partidas coletadas/);
      const beforeClick=await localCard.boundingBox();
      await localCard.click();
      await localCard.hover();
      assert.deepEqual(await localCard.boundingBox(),beforeClick,'Clique e hover não expandem o card');
      assert.equal(beforeClick.height,76);
      assert.equal(await localCard.locator('p').count(),1);
      const badgeBox=await localCard.locator('.d085-matchup-rate').boundingBox();
      assert(badgeBox.x+badgeBox.width<=beforeClick.x+beforeClick.width-9);
      assert.equal(await localCard.locator('.d085-matchup-item-heading').evaluate(node=>getComputedStyle(node).display),'grid');
      assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      for(const [id,role] of [[202,'ADC'],[164,'TOP']]) {
        const rows=generated.records.filter(row=>row.champion_id===id && row.role===role);
        await page.evaluate(({rows,id})=>renderBatch(rows,id),{rows,id});
        assert.equal(await page.locator('.d085-matchup-item').count(),15);
        for(const column of await page.locator('.d085-matchup-column').all()) assert.equal(await column.locator('.d085-matchup-item').count(),5);
        assert.equal(await page.locator('.d085-matchup-item').evaluateAll(nodes=>nodes.every(node=>node.getBoundingClientRect().height===76)),true);
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
      }
      await page.close();
    }
    console.log('PASS D08.5.32 DOM: três categorias, cores, vazio/populado, direção, fallback e grid 3/2/1 em 1440/800/480.');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
