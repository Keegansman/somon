const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/app.js', 'utf8');
const html = fs.readFileSync('web/index.html', 'utf8'), css = fs.readFileSync('web/style.css', 'utf8');
assert.match(html, /id="rb-build-picker"/);
assert.match(html, /id="rb-editorial-runes"/);
assert.match(html, /id="rb-editorial-items"/);
assert.match(css, /grid-template-columns:minmax\(0,1\.03fr\) minmax\(0,1fr\)/);
assert.match(css, /#rb-build-picker\{display:flex;flex-wrap:wrap/);
assert.match(css, /@media\(max-width:800px\).*rb-workspace/s);
function slice(a, b) { const start=source.indexOf(a), end=source.indexOf(b,start); assert(start>=0 && end>start); return source.slice(start,end); }
class Node {
  constructor(tag, cls, text='') { Object.assign(this,{tag,cls,text,children:[],attrs:{},handlers:{},classList:{add(){}}}); }
  append(...items) { this.children.push(...items); }
  replaceChildren(...items) { this.children=items; }
  setAttribute(key,value) { this.attrs[key]=value; }
  addEventListener(key,handler) { this.handlers[key]=handler; }
  focus() {}
}
const target = new Node('div'), nodes = Object.fromEntries(['preparation-builds','rb-build-picker','rb-editorial-runes','rb-editorial-items','preparation-runes-panel','rb-opgg-items'].map(id=>[id,new Node('div')]));
const context = {
  element:(tag,cls,text)=>new Node(tag,cls,text), $:id=>nodes[id],
  preparationPreview:null, preparationMode: p=>p?.mode || 'RIFT', preparationClient:{game_version:'16.21'},
  state:null, patchVersion:v=>v?.match(/^\d+\.\d+/)?.[0] || '', gameIcon:(url,name)=>{const icon=new Node('img'); icon.url=url; icon.name=name; return icon;},
  preparationRuneEditor:null, runeStyle:()=>null, runeSlots:()=>[], setText(){},
  preparationStatistics:row=>new Node('div','stats',`amostra ${row.sample_games ?? '—'}`),
  runeChoice:(entry, selected, action)=>{const node=new Node('button','rune-choice',entry.name); node.attrs['aria-pressed']=String(selected); node.choiceId=entry.id; node.handlers.click=action; return node;},
  renderPreparationPreview(){ target.children=[]; context.renderEditorialBuilds(context.preparationPreview); },
};
vm.createContext(context);
vm.runInContext(slice('  const EDITORIAL_CATALOG =', '  const preparationApplied ='),context);
vm.runInContext(slice('  function runeDraftValid(', '  function runeDraft('),context);
vm.runInContext(slice('  function finalBuildEntries(', '  function changePreparationItem('),context);
vm.runInContext(slice('  function editorialOptions(preview)', '  function renderPreparationPreview()'),context);


const pkg=JSON.parse(fs.readFileSync('.work/catalogo_v07/pacote/builds-26.22-catalogo-mestre-v0.7.json','utf8'));
const combinations=new Map();for(const row of pkg.builds){const key=`${row.champion_id}:${row.role}`;if(!combinations.has(key))combinations.set(key,[]);combinations.get(key).push(row);}
assert.equal(pkg.builds.length,526);assert.equal(combinations.size,174);
const names=node=>[node.text||'',...(node.children||[]).map(names)].join(' ');
for(const [key,rows] of combinations){
 const [champion,role]=key.split(':');context.preparationPreview={id:key,role,mode:'RIFT',champion:{id:Number(champion)},complete_builds:rows,source:'OP.GG',requested_filters:{},rune_pages:[],item_builds:[]};
 context.renderEditorialBuilds(context.preparationPreview);const picker=nodes['rb-build-picker'];
 assert.equal(picker.children.filter(n=>n.cls==='rb-picker-choice').length,rows.length);
 assert(!names(picker).includes('Curadorias anteriores'));assert(!names(picker).includes('Recomendação principal'));
 for(let i=0;i<rows.length;i++){
  picker.children[i].handlers.click();const draft=vm.runInContext('editorialDraft',context),r=rows[i];
  assert.deepEqual(Array.from(draft.runes),r.runes.slice(0,6));assert.deepEqual(Array.from(draft.shards),r.runes.slice(6));
  assert.deepEqual(Array.from(draft.items.core),r.items.core); for(const id of r.items.core){const flatten=n=>[n.url||'',...(n.children||[]).flatMap(flatten)]; assert(flatten(nodes['rb-editorial-items']).includes(`/assets/game/item/${id}.png`));}assert.equal(nodes['rb-build-picker'].children[i].attrs['aria-pressed'],'true');
  assert.equal(nodes['rb-editorial-runes'].hidden,false);assert.equal(nodes['rb-editorial-items'].hidden,false);
 }
}
assert.equal(combinations.get('163:MID').length,4); assert.equal(combinations.get('799:TOP').length,4); assert.equal(combinations.get('164:TOP').length,4); assert.equal(combinations.get('107:JUNGLE').length,4);
const ahri=combinations.get('103:MID'); context.preparationPreview={id:'ahri-check',role:'MID',mode:'RIFT',champion:{id:103},complete_builds:ahri,source:'OP.GG',requested_filters:{},rune_pages:[],item_builds:[]}; context.renderEditorialBuilds(context.preparationPreview); assert(!names(nodes['rb-build-picker']).includes('núcleo também difere')); assert(names(nodes['rb-build-picker']).includes('Mantém o núcleo de explosão'));

assert(source.includes('patch do catálogo'));
assert(source.includes('O patch do catálogo não confirma o patch da fonte'));
console.log('PASS 526 builds: 174 pares, alternância, runas, fragmentos, itens e estrutura responsiva (simulado)');
