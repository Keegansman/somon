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



const pkg=JSON.parse(fs.readFileSync('.work/catalogo_v091/pacote/builds-26.22-catalogo-mestre-v0.9.1.json','utf8'));
const itemCatalog=JSON.parse(fs.readFileSync('.work/catalogo_v091/pacote/items-16.22.1-rift.json','utf8'));
const itemNames=Object.fromEntries(itemCatalog.map(row=>[String(row.id),row.name]));
const groups=new Map(); for(const row of pkg.builds){const key=`${row.champion_id}:${row.role}`;if(!groups.has(key))groups.set(key,[]);groups.get(key).push(row);}
assert.equal(pkg.builds.length,820);assert.equal(groups.size,272);
const walk=n=>[n,...(n.children||[]).flatMap(walk)];
const sampleKeys=['163:MID','163:JUNGLE','91:MID','50:MID','799:TOP','107:JUNGLE','103:MID','222:ADC','412:SUPPORT','84:MID','1:MID'];
let checked=0, sample=0; const roles=new Set();
for(const [key,rows] of groups){
 const [champion,role]=key.split(':');roles.add(role);
 context.preparationPreview={id:key,role,mode:'RIFT',champion:{id:Number(champion)},complete_builds:rows,complete_item_names:itemNames,source:'OP.GG',requested_filters:{},rune_pages:[],item_builds:[{core_ids:[999999],core_names:['SENTINELA OP.GG'],sample_games:null}]};
 context.renderEditorialBuilds(context.preparationPreview);
 const buttons=nodes['rb-build-picker'].children.filter(n=>n.cls==='rb-picker-choice');assert.equal(buttons.length,rows.length);
 for(let i=0;i<rows.length;i++){
  buttons[i].handlers.click();const r=rows[i],draft=vm.runInContext('editorialDraft',context);
  for(const group of ['starter','core','boots','complement','situational']) assert.deepEqual(Array.from(draft.items[group]),r.items[group],`${r.id} draft ${group}`);
  assert.deepEqual(Array.from(draft.runes),r.runes.slice(0,6));assert.deepEqual(Array.from(draft.shards),r.runes.slice(6));
  const sections=nodes['rb-editorial-items'].children; const route=walk(nodes['rb-editorial-items']).find(n=>n.cls==='rb-purchase-route');assert(route,r.id);
  const labels={'Início':'starter','Núcleo · ordem não informada':'core','Botas · posição flexível':'boots','Finalização · ordem flexível':'complement','Substituições situacionais':'situational'};
  const stages=route.children.filter(n=>n.cls==='rb-route-stage');assert.equal(stages.length,5);
  for(const stage of stages){const field=labels[stage.children[0].text];assert(field);const icons=stage.children[1].children;
   assert.deepEqual(icons.map(n=>Number(n.children[0].url.match(/\/(\d+)\.png$/)[1])),r.items[field],`${r.id} route ${field}`);
   for(const n of icons){const id=Number(n.children[0].url.match(/\/(\d+)\.png$/)[1]);assert.equal(n.title,itemNames[id],`${r.id} nome ${id}`);}
  }
  const content=sections[0],idx=content.children.findIndex(n=>n.tag==='h4'&&n.text==='Alternativas situacionais');assert(idx>=0);
  const actual=content.children[idx+1].children;assert.deepEqual(actual.map(n=>Number(n.children[0].url.match(/\/(\d+)\.png$/)[1])),r.items.situational,`${r.id} situacionais`);
  assert(actual.every(n=>n.tag==='span'&&n.title===itemNames[Number(n.children[0].url.match(/\/(\d+)\.png$/)[1])]),'legacy situational reference keeps real item names; editing lives in the primary preparation panel');
  assert(!walk(route).some(n=>n.text==='SENTINELA OP.GG'));
  if(sampleKeys.includes(key))sample++;checked++;
 }
}
assert.equal(checked,820);assert(sample>=25);assert.deepEqual([...roles].sort(),['ADC','JUNGLE','MID','SUPPORT','TOP']);
assert.equal(itemNames[8010],'Maldição Sanguinária');
const t=groups.get('163:MID');assert.equal(t.length,4);assert.equal(groups.get('163:JUNGLE').length,3);assert.equal(groups.get('91:MID').length,3);assert.equal(groups.get('50:MID').length,3);
context.preparationPreview={id:'missing',role:'MID',mode:'RIFT',champion:{id:32},complete_builds:[],complete_item_names:itemNames,source:'OP.GG',requested_filters:{},rune_pages:[],item_builds:[]};context.renderEditorialBuilds(context.preparationPreview);const text=n=>[n.text||'',...(n.children||[]).map(text)].join(' ');assert.match(text(nodes['rb-build-picker']),/Sem curadoria editorial local/);assert.match(text(nodes['rb-build-picker']),/não impede jogar/);
console.log(`PASS ${checked} configurações renderizadas e ${sample} amostras aprofundadas em cinco funções; IDs, nomes, cinco grupos, situacionais e OP.GG independente`);
