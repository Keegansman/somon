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

const pkg=JSON.parse(fs.readFileSync('.work/catalogo_v04/pacote/builds-26.22-catalogo-mestre-v0.4.json','utf8'));
const counts={'56:JUNGLE':2,'106:JUNGLE':1,'82:TOP':1,'103:MID':2,'222:ADC':1,'412:SUPPORT':1,'84:MID':2,'84:TOP':2};
const flatten=node=>[node.text||'',...(node.children||[]).map(flatten)].join(' ');
for (const [key,count] of Object.entries(counts)) {
  const [champion,role]=key.split(':'), rows=pkg.builds.filter(row=>row.champion_id===Number(champion)&&row.role===role);
  context.preparationPreview={id:key,role,mode:'RIFT',champion:{id:Number(champion)},complete_builds:rows,source:'OP.GG',requested_filters:{},rune_pages:[],item_builds:[]};
  context.renderEditorialBuilds(context.preparationPreview);
  const picker=nodes['rb-build-picker'];
  assert.equal(picker.children.filter(n=>n.cls==='rb-picker-choice').length,count);
  assert(!flatten(picker).includes('Curadorias anteriores'));
  assert(!flatten(picker).includes('Recomendação principal'));
  assert.equal(nodes['rb-editorial-runes'].hidden,false);
  assert.equal(nodes['rb-editorial-items'].hidden,false);
  for(let i=0;i<count;i++) {
    picker.children[i].handlers.click();
    const draft=vm.runInContext('editorialDraft',context), current=rows[i];
    assert.deepEqual(Array.from(draft.runes),current.runes.slice(0,6));
    assert.deepEqual(Array.from(draft.shards),current.runes.slice(6));
    assert.deepEqual(Array.from(draft.items.core),current.items.core);
    assert.equal(nodes['rb-build-picker'].children[i].attrs['aria-pressed'],'true');
    const reset=nodes['rb-editorial-runes'].children.find(node=>node.text==='Restaurar runas originais');
    assert(reset);
    vm.runInContext('editorialDraft.shards[0]=9999',context);
    reset.handlers.click();
    assert.deepEqual(Array.from(vm.runInContext('editorialDraft.shards',context)),current.runes.slice(6));
    assert.match(flatten(nodes['rb-editorial-items']),/ordem não informada/);
    assert(!flatten(nodes['rb-editorial-items']).includes('Primeiro item sugerido'));
  }
}
context.preparationPreview={id:'fallback',role:'MID',mode:'RIFT',champion:{id:1},source:'OP.GG',complete_builds:[],rune_pages:[],item_builds:[]};
context.renderEditorialBuilds(context.preparationPreview);
assert.match(flatten(nodes['rb-build-picker']),/Sem curadoria editorial local/);
assert.equal(nodes['preparation-runes-panel'].hidden,false);
assert.equal(nodes['rb-opgg-items'].hidden,false);
context.preparationPreview={id:'with-opgg',role:'MID',mode:'RIFT',champion:{id:103},complete_builds:pkg.builds.filter(row=>row.champion_id===103),source:'OP.GG',requested_filters:{},rune_pages:[],item_builds:[{core_ids:[3118],core_names:['Item'],sample_games:null}]};
context.renderEditorialBuilds(context.preparationPreview);
const complementary=nodes['rb-build-picker'].children.find(node=>node.text==='Consultar dados independentes OP.GG');
assert(complementary);
complementary.handlers.click();
assert.equal(nodes['preparation-runes-panel'].hidden,false);
assert.equal(nodes['rb-opgg-items'].hidden,false);
console.log('PASS cartões premium, 12 builds, seleção, runas e itens, fallback independente e responsividade CSS');
