'use strict';
const fs=require('node:fs'),vm=require('node:vm');
const harness=fs.readFileSync('tests/test_editorial_builds.cjs','utf8').split('const pkg=')[0];
const code=harness+`
const pkg=JSON.parse(fs.readFileSync('.work/rb_m09c/builds-26.22-lote01-editorial.json','utf8'));
const rows=pkg.builds.filter(r=>r.champion_id===56 && r.role==='JUNGLE');
const id=rows[0].items.situational[0], guidance={};
guidance[rows[0].id]={[id]:{why:'Motivo teste',when:'Momento teste',against:'Ameaça teste',avoid:'Evitar teste',substitutions:[{original_item:'Atual teste',alternative_item:'Alternativa teste',original_function:'Perda teste',alternative_function:'Ganho teste',tradeoff:'Diferença teste',condition:'Condição teste'}]}};
context.preparationPreview={id:'m10b1',role:'JUNGLE',mode:'RIFT',champion:{id:56},complete_builds:rows,complete_guidance:guidance,source:'OP.GG',requested_filters:{},rune_pages:[],item_builds:[]};
context.renderEditorialBuilds(context.preparationPreview);
const flat=n=>[n.text||'',...(n.children||[]).map(flat)].join(' ');
for (const text of ['Motivo teste','Atual teste → Alternativa teste','Ganho teste','Perda teste','Condição teste']) assert(flat(nodes['rb-editorial-items']).includes(text));
nodes['rb-build-picker'].children[1].handlers.click();
assert(!flat(nodes['rb-editorial-items']).includes('Alternativa teste'));
assert(flat(nodes['rb-editorial-items']).includes('Orientação revisada indisponível'));
`;
vm.runInNewContext(code,{require,console});
console.log('PASS M10B.1: detalhes e troca simulada de estratégia, sem ação automática');
