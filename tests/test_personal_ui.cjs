const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/app.js', 'utf8');
const start = source.indexOf('  let personalCatalog = null');
const end = source.indexOf('  $("observed-search").addEventListener', start);
assert(start > 0 && end > start);
const nodes = {};
class Node {
  constructor(tag = '') { this.tag = tag; this.children = []; this.listeners = {}; this.value = ''; this.hidden = false; this.selected = false; }
  set id(value) { this._id = value; nodes[value] = this; }
  get id() { return this._id; }
  append(...values) { this.children.push(...values); }
  replaceChildren(...values) { this.children = values; }
  addEventListener(event, fn) { this.listeners[event] = fn; }
  get selectedOptions() { return this.children.filter(x => x.selected); }
}
for (const id of ['personal-load', 'personal-select', 'personal-delete', 'personal-name', 'personal-runes', 'personal-items', 'personal-save', 'personal-status', 'personal-area']) nodes[id] = new Node();
const slot = (type, ...perks) => ({type, perks});
const styles = [
  {id: 8000, name:'A', allowed_sub_styles:[8100], default_sub_style:8100, default_perks:[1,2,3,4,5,6,7,8,9], slots:[slot('kKeyStone',1),slot('kMixedRegularSplashable',2),slot('kMixedRegularSplashable',3),slot('kMixedRegularSplashable',4),slot('kStatMod',7),slot('kStatMod',8),slot('kStatMod',9)]},
  {id: 8100, name:'B', allowed_sub_styles:[8000], default_sub_style:8000, default_perks:[10,5,6,12,2,3,7,8,9], slots:[slot('kKeyStone',10),slot('kMixedRegularSplashable',5),slot('kMixedRegularSplashable',6),slot('kMixedRegularSplashable',12),slot('kStatMod',7),slot('kStatMod',8),slot('kStatMod',9)]}
];
const catalog = {runes:{styles,perks:[]},items:[{id:100,name:'Item'}]};
let saved = [], lastSaved = null, confirmAnswer = true, writes = 0;
const context = {
  $: id => nodes[id], element: (tag, _class, text) => Object.assign(new Node(tag), {textContent:text || ''}),
  setText: (id, text) => nodes[id].textContent = text,
  preparationSelection: () => ({champion_id:103,role:'MID'}), preparationMode: () => 'RIFT',
  preparationCatalog: [{id:103,name:'Ahri'}], window:{confirm:()=>confirmAnswer},
  runeSlots: (style, kind) => style.slots.filter(s => kind === 'shards' ? s.type === 'kStatMod' : s.type !== 'kStatMod' && (kind !== 'secondary' || s.type !== 'kKeyStone')),
  api: async (path, {body}) => {
    if (path.endsWith('/catalog')) return catalog;
    if (path.endsWith('/list')) return {configurations:saved};
    if (path.endsWith('/save')) { writes++; lastSaved = body; const row={...body,id:'id1',champion:{id:103,name:'Ahri'}}; saved=[row]; return {configuration:row}; }
    if (path.endsWith('/delete')) { saved=[]; return {ok:true}; }
    throw new Error('unexpected request');
  },
};
vm.runInNewContext(source.slice(start,end), context);
(async () => {
  await nodes['personal-load'].listeners.click();
  assert.equal(nodes['personal-area'].hidden, false);
  nodes['personal-name'].value = 'Minha';
  nodes['personal-core_ids'].children[0].selected = true;
  await nodes['personal-save'].listeners.click();
  assert.equal(lastSaved.name, 'Minha');
  assert.deepEqual(Array.from(lastSaved.items.core_ids), [100]);
  assert.equal(lastSaved.runes.selectedPerkIds.length, 9);
  assert.equal(nodes['personal-select'].children.length, 2);
  nodes['personal-name'].value = 'Renomeada';
  confirmAnswer = false;
  await nodes['personal-save'].listeners.click();
  assert.equal(writes, 1);
  confirmAnswer = true;
  await nodes['personal-save'].listeners.click();
  assert.equal(writes, 2);
  assert.equal(lastSaved.id, 'id1');
  assert.equal(lastSaved.name, 'Renomeada');
  await nodes['personal-delete'].listeners.click();
  assert.equal(saved.length, 0);
  console.log('Configurações pessoais: abrir, salvar, selecionar e excluir aprovados.');
})().catch(error => { console.error(error); process.exitCode = 1; });
