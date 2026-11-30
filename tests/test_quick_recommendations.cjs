const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/app.js', 'utf8');
function snippet(start, end) {
  const a = source.indexOf(start), b = source.indexOf(end, a);
  assert(a > 0 && b > a);
  return source.slice(a, b);
}
const original = {kind:'recommended_build', core_ids:[101,102], core_names:['A','B'], starter_ids:[10], starter_names:['Início'], boots_ids:[20], boots_names:['Botas']};
const preview = {id:'preview-test', item_builds:[original]};
const snapshot = JSON.stringify(preview);
let apiCalls = 0, refreshCalls = 0;
const context = {
  preparationPreview: preview, preparationItemDrafts: new Map(),
  quickItemCatalog: [{id:103,name:'C'}, {id:102,name:'B'}],
  preparationPlanEligible: () => true, preparationEligibility: () => ({allowed:true}),
  refreshPreparationControls: () => { refreshCalls++; },
  api: () => { apiCalls++; throw Error('edited item must not be sent'); },
  preparationMode: () => 'RIFT', preparationApplyKey: () => 'key',
  preparationApplied: new Set(), runeDraft: () => null,
};
vm.createContext(context);
vm.runInContext(snippet('  function preparationItemDraft(index)', '  async function chooseQuickItem('), context);
vm.runInContext(snippet('  async function selectPreparationPlan(index)', '  function preparationApplyButton('), context);
vm.runInContext(snippet('  async function applyPreparation(kind, index)', '  function '), context);
(async () => {
  assert.equal(context.preparationItemCustomized(0), false);
  assert.equal(context.changePreparationItem(0, 'core', 0, {id:102,name:'B'}), false);
  assert.equal(context.changePreparationItem(0, 'core', 0, {id:999,name:'fake'}), false);
  assert.equal(context.changePreparationItem(0, 'core', 0, {id:103,name:'C'}), true);
  assert.equal(context.preparationItemCustomized(0), true);
  assert.equal(context.preparationItemDraft(0).core_ids[0], 103);
  assert.equal(JSON.stringify(preview), snapshot);
  await context.selectPreparationPlan(0);
  await context.applyPreparation('build', 0);
  assert.equal(apiCalls, 0);
  assert.equal(refreshCalls, 1);
  context.preparationItemDrafts.delete(0);
  assert.equal(context.preparationItemCustomized(0), false);
  assert.equal(context.preparationItemDraft(0).core_ids[0], 101);
  assert.match(fs.readFileSync('web/index.html', 'utf8'), /itens e runas são sugestões independentes/);
  console.log('Ajustes rápidos: cópia isolada, bloqueios e restauração aprovados.');
})().catch(error => { console.error(error); process.exitCode = 1; });
