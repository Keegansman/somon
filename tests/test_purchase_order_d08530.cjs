'use strict';
// Real local catalog, isolated DOM and embedded placeholder images; no application/server/network.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const {chromium}=require(path.join(process.env.USERPROFILE,
  '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright'));
const source=fs.readFileSync('web/app.js','utf8'), css=fs.readFileSync('web/style.css','utf8');
const read=name=>JSON.parse(fs.readFileSync('offline-data/build-patches/'+name,'utf8'));
const catalog=read(read('current.json').file), cards=read('champion-cards-p15.json');
const names=Object.fromEntries(catalog.items.map(item=>[item.id,item.name]));
const extract=(start,end)=>source.slice(source.indexOf(start),source.indexOf(end,source.indexOf(start)));
const cases=[[202,'ADC'],[238,'MID'],[103,'MID'],[89,'SUPPORT']].map(([id,role])=>{
  const builds=catalog.package.builds.filter(row=>row.champion_id===id && row.role===role);
  return {builds,variants:cards.champions[id].variants};
});
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'});
  try {
    for(const width of [1440,800,480]) for(const fixture of cases) {
      const page=await browser.newPage({viewport:{width,height:1000}});
      await page.route('**/*',route=>route.abort());
      await page.setContent('<main id="order" class="d085-card-order"></main>');
      await page.addStyleTag({content:css});
      await page.addScriptTag({content:`
        function element(tag,cls='',text=''){const node=document.createElement(tag);node.className=cls;node.textContent=text;return node;}
        function draftPlanSection(label,...nodes){const node=element('details');node.append(element('summary','',label),...nodes);return node;}
        function gameIcon(url,label){const image=element('img','game-icon');image.alt=label;image.dataset.asset=url;
          image.src='data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="44" height="44"><rect width="44" height="44" fill="#285568"/></svg>');return image;}
        const quickItemName=id=>(${JSON.stringify(names)})[id] || 'Item indisponível';
        const cardAssetPath=(route,version)=>'/assets/game/champion-card/'+route+'?v='+version;
        function quickBuildItemGroup(title,ids,name,version){const node=element('div');node.append(element('h5','',title));
          for(const id of ids)node.append(gameIcon(cardAssetPath('item/'+id,version),name(id)));return node;}
        const fixture=${JSON.stringify(fixture)};
        const quickBuildCatalog={equipment:new Map(),boots:new Set(fixture.builds.flatMap(row=>row.items.boots)),flexible_builds:{}};
      `+extract('  function quickEquipmentButton(','  function paintQuickEquipmentEditor(')+
        extract('  function finalBuildEntries(','  function editorialItemName(')+
        extract('  function quickEquipmentConflict(','  function editQuickSlot(')+
        extract('  function completeVariantSlots(','  function quickVariantPreview(')+
        extract('  function championPurchasePlan(','  function renderChampionPurchaseOrder(')+
        extract('  function renderChampionPurchaseOrder(','  function renderChampionPurchase(')+`
        window.renderVariant=index=>{
          const build=fixture.builds[index],variant=fixture.variants[build.id],support=build.role==='SUPPORT';
          const slots=completeVariantSlots(variant.initial,build,support);
          renderChampionPurchaseOrder(document.getElementById('order'),variant.purchase,
            championPurchasePlan(variant.purchase,slots),slots[0],build.items.starter,quickItemName,'16.22.1',false,()=>{},slots,support?slots[5]:null);
        };
        renderVariant(0);
      `});
      for(let variant=0;variant<fixture.builds.length;variant++) {
        if(variant) await page.evaluate(index=>renderVariant(index),variant);
        const steps=page.locator('.d085-order-steps>li'), buttons=steps.locator('button');
        assert.equal(await steps.count(),6);
        assert.equal(await buttons.count(),6);
        assert.equal(await steps.locator('small').count(),0);
        assert.equal(await page.getByRole('button',{name:/Antecipar bota|Bota após o primeiro item/}).count(),0);
        const boxes=await buttons.evaluateAll(nodes=>nodes.map(node=>{const r=node.getBoundingClientRect();return {x:r.x,y:r.y,w:r.width,h:r.height};}));
        for(const box of boxes){assert.equal(box.w,44);assert.equal(box.h,44);}
        if(width>=800) assert(boxes.every(box=>box.y===boxes[0].y),'Ícones na mesma linha');
        for(let i=0;i<boxes.length;i++) for(let j=i+1;j<boxes.length;j++)
          assert(boxes[i].y!==boxes[j].y || Math.abs(boxes[i].x-boxes[j].x)>=44,'Sem sobreposição');
        assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth),true);
        const first=buttons.first(), label=await first.getAttribute('aria-label');
        assert((await first.getAttribute('title')).includes(label));
        await first.click();
        assert.equal(await page.locator('.d085-route-detail').isVisible(),true);
        assert((await page.locator('.d085-route-detail').textContent()).includes(label));
        await first.click();
        assert.equal(await page.locator('.d085-route-detail').isVisible(),false);
        await buttons.last().focus();
        await page.keyboard.press('Enter');
        assert.equal(await page.locator('.d085-route-detail').isVisible(),true);
      }
      await page.close();
    }
    console.log('PASS D08.5.30 DOM: Jhin/Zed/Ahri/Leona, variantes, seis ícones alinhados, tooltip, clique e teclado em 1440/800/480.');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});
