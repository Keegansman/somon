'use strict';
const fs = require('node:fs'), vm = require('node:vm'), assert = require('node:assert/strict');
const src = fs.readFileSync('web/app.js', 'utf8');
function element(tag,cls='',text=''){return {tag,cls,text,children:[],append(...v){this.children.push(...v)}}}
const numeric = x => typeof x === 'number' && Number.isFinite(x) ? x : null;
const ctx = vm.createContext({element,numeric,numberText:n=>new Intl.NumberFormat('pt-BR',{maximumFractionDigits:1}).format(n),Number,Intl});
const start=src.indexOf('  function preparationStatistics('), end=src.indexOf('  function preparationExplanation(',start);
vm.runInContext(src.slice(start,end)+';globalThis.stats=preparationStatistics;',ctx);
for(const [wins,sample,rate] of [[1,1,'100%'],[2,3,'66,7%'],[1,2,'50%']]) {
  const result=ctx.stats({sample_games:sample,wins,pick_rate:null});
  assert.equal(result.children[0].children[0].text,rate);
  assert.match(result.children[0].cls,/caution/);
  assert.match(result.children[3].text,new RegExp(`${wins}/${sample} vitórias`));
  assert.match(result.children[3].text,/não permite conclusão confiável/i);
}
let missing=ctx.stats({sample_games:null,wins:null,published_win_rate:.5});
assert.match(missing.children[0].cls,/caution/);
assert.match(missing.children[3].text,/Amostra não informada/);
assert(!ctx.stats({sample_games:100,wins:50}).children.some(x=>x.cls==='preparation-sample-warning'));
const harness=fs.readFileSync('tests/test_editorial_builds.cjs','utf8').split('const pkg=')[0];
const code=harness+`
context.URL = URL;
const pkg=JSON.parse(fs.readFileSync('.work/rb_m09c/builds-26.22-lote01-editorial.json','utf8'));
const rows=pkg.builds.filter(r=>r.champion_id===103 && r.role==='MID');
const evidence={};
evidence[rows[0].id]={confidence:'confirmação forte',sources:[{source:'Fonte de teste',patch:'16.21',scope:'runa independente',url:'https://example.org/build',runes_url:'https://example.org/runes'}],pending:['Revisar patch']};
evidence[rows[1].id]={confidence:'evidência limitada',sources:[],pending:[]};
context.preparationPreview={id:'evidence',role:'MID',mode:'RIFT',champion:{id:103},complete_builds:rows,complete_evidence:evidence,source:'OP.GG',requested_filters:{},rune_pages:[],item_builds:[]};
context.renderEditorialBuilds(context.preparationPreview);
const flatten=n=>[n.text||'',...(n.children||[]).map(flatten)].join(' ');
assert.match(flatten(nodes['rb-editorial-items']),/confirmação forte/);
assert.match(flatten(nodes['rb-editorial-items']),/Fonte de teste · patch 16.21/);
assert.match(flatten(nodes['rb-editorial-items']),/Consultar runas/);
assert.match(flatten(nodes['rb-editorial-items']),/não comprova desempenho/);
nodes['rb-build-picker'].children[1].handlers.click();
assert.match(flatten(nodes['rb-editorial-items']),/evidência limitada/);
assert(!flatten(nodes['rb-editorial-items']).includes('Fonte de teste'));
`;
vm.runInNewContext(code,{require,console,URL});
console.log('PASS RB-M10A: fontes por seleção, amostras pequenas e dados ausentes');
