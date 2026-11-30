'use strict';
const fs=require('node:fs'),vm=require('node:vm');
const harness=fs.readFileSync('tests/test_editorial_builds.cjs','utf8').split('const pkg=')[0];
const code=harness+`
const pkg=JSON.parse(fs.readFileSync('.work/rb_m09c/builds-26.22-lote01-editorial.json','utf8'));
const rows=pkg.builds.filter(r=>r.champion_id===56 && r.role==='JUNGLE');
const first=rows[0].items.situational[0], second=rows[1].items.situational[0];
const guidance={}; guidance[rows[0].id]={[first]:{why:'Razão simulada',when:'Compra simulada',against:'Ameaça simulada',avoid:'Evitar simulado'}};
context.preparationPreview={id:'m10b',role:'JUNGLE',mode:'RIFT',champion:{id:56},complete_builds:rows,complete_guidance:guidance,source:'OP.GG',requested_filters:{},rune_pages:[],item_builds:[]};
context.renderEditorialBuilds(context.preparationPreview);
const flatten=n=>[n.text||'',...(n.children||[]).map(flatten)].join(' ');
assert.match(flatten(nodes['rb-editorial-items']),/Razão simulada/);
nodes['rb-build-picker'].children[1].handlers.click();
assert(!flatten(nodes['rb-editorial-items']).includes('Razão simulada'));
assert.match(flatten(nodes['rb-editorial-items']),/Orientação revisada indisponível/);
`;
vm.runInNewContext(code,{require,console});
console.log('PASS M10B: troca de estratégia e orientação ausente');
