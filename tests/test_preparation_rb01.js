'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/app.js', 'utf8');
const html = fs.readFileSync('web/index.html', 'utf8');
const css = fs.readFileSync('web/style.css', 'utf8');
const read = file => JSON.parse(fs.readFileSync(file, 'utf8'));
const active = fs.readFileSync('offline-data/current.txt','utf8').trim();
const champions = read('offline-data/' + active).champions;
const pointer = read('offline-data/build-patches/current.json');
const builds = read('offline-data/build-patches/' + pointer.file).package.builds;
assert.equal(champions.length, 173);
assert.equal(new Set(champions.map(row => row.id)).size, 173);

class Node {
  constructor(tag = 'div', cls = '', textContent = '') {
    Object.assign(this, {tag, cls, textContent, dataset:{}, attrs:{}, handlers:{}, style:{},
      classList:{toggle(){}}, children:[], value:'', hidden:false, isConnected:true, scrollTop:0, replacements:0});
  }
  get firstElementChild() { return this.children[0]; }
  append(...nodes) { this.children.push(...nodes); }
  replaceChildren(...nodes) { this.children = nodes; this.replacements++; }
  addEventListener(name, listener) { this.handlers[name] = listener; }
  setAttribute(name, value) { this.attrs[name] = value; }
  click() { this.handlers.click?.(); }
  focus() { this.focused = true; }
}
const nodes = new Map();
const $ = id => {
  if (!nodes.has(id)) nodes.set(id, new Node());
  return nodes.get(id);
};
const grid = $('preparation-champion-options');
const input = $('preparation-champion-search');
const observer = {targets:new Set()};
class Observer {
  constructor(callback, options) { Object.assign(observer,{callback,options}); }
  observe(target) { observer.targets.add(target); }
  unobserve(target) { observer.targets.delete(target); }
}
const roleNames = {TOP:'Topo',JUNGLE:'Selva',MID:'Meio',ADC:'Atirador',SUPPORT:'Suporte'};
const roleNamesKeys = Object.keys(roleNames);
const requests = [], selection = [];
const storage = new Map();
const favoriteStar = new Node('button');
const ctx = vm.createContext({
  $, element:(...args) => new Node(...args), icon:() => new Node('svg'),
  setText:(id,text) => { $(id).textContent = text; }, document:{querySelectorAll:() => [],querySelector:()=>favoriteStar},
  IntersectionObserver:Observer, getComputedStyle:() => ({gridTemplateColumns:'60px 60px 60px'}),
  currentView:'builds', connected:true, stopped:false, preparationApplying:false, preparationPlanning:false,
  preparationCatalog:[], quickBuildChampions:champions, preparationCatalogLoaded:false, preparationActiveMode:'RIFT',
  preparationRoleRequest:0, preparationRoleAttempt:null, preparationRoleRows:[], preparationRoles:roleNamesKeys, roleNames,
  preparationPreview:null, preparationClient:null, preparationClientUpdatedAt:0, currentMatchPanel:() => null,
  editorialView:false, preparationBuildPreferences:new Map(),
  championCardRequests:new Map(),
  preparationSearchSerial:0, preparationSearchController:null, preparationSearching:false, preparationApplyBlocked:false,
  preparationApplied:new Set(), preparationRuneDrafts:new Map(), preparationItemDrafts:new Map(),
  state:{app:{mode:'live'}},
  preparationModeManual:false, preparationModeSerial:0, preparationCatalogRequest:0, preparationCatalogLoading:false,
  stopPreparationPolling(){}, openPreparation(){ ctx.render(); },
  refreshPreparationControls(){},
  preparationRiftRole:'', preparationRuneRequest:0,
  renderQuickBuild(panel, subject) { selection.push(subject); panel.hidden = !subject; },
  renderPreparationPreview() { ctx.render(); },
  window:{localStorage:{getItem:key=>storage.get(key)||null,setItem:(key,value)=>storage.set(key,value)}},
  matchupFavoriteIds:null, matchupFavoritesKey:'setupcoach.matchup-favorites.v1',
  clearMatchupStatistics(){},
  api(path) { return new Promise(resolve => requests.push({path,resolve})); },
});
function slice(start,end) {
  const a = source.indexOf(start), b = source.indexOf(end,a);
  assert(a >= 0 && b > a);
  return source.slice(a,b);
}
vm.runInContext([
  slice('  function loadMatchupFavorites(', '  function saveMatchupFavorites('),
  slice('  function championNameKey(', '  function championCatalogEntry('),
  slice('  function preparationPortraitFrame(', '  function quickBuildItemGroup('),
  slice('  function indexQuickBuilds(', '  function quickDraftBuildMode('),
  slice('  const preparationGalleryTiles', '  function setPreparationMode('),
  slice('  function setPreparationMode(', '  function followPreparationMode('),
  slice('  function preparationMode(value)', '  function preparationModeQuery('),
  slice('  function preparationSelection(', '  function preparationExpiry('),
  slice('  function acceptPreparationRoles(', '  function acceptPreparationCache('),
  slice('  function manualPreparationSelection(', '  async function refreshPreparationCache('),
  slice('  function fillPreparationChampions(', '  async function loadPreparationCatalog('),
  slice('  function invalidatePreparationPreview(', '  function preparationStatistics('),
  'globalThis.render = renderPreparationMode;',
  'globalThis.filter = renderPreparationGallery;',
  'globalThis.openGallery = setPreparationGalleryOpen;',
  'globalThis.toggleFavorite = togglePreparationFavorite;',
  'globalThis.fill = fillPreparationChampions;',
  'globalThis.searchKey = onPreparationGallerySearch;',
  'globalThis.gridKey = onPreparationGalleryKey;',
  'globalThis.index = indexQuickBuilds;',
  'globalThis.changeMode = setPreparationMode;',
].join('\n'),ctx);
ctx.quickBuildCatalog = {byChampion:ctx.index(builds)};
const id = name => champions.find(row => row.name === name).id;
const tile = name => grid.children.find(button => button.dataset.championId === String(id(name)));
const visible = () => grid.children.filter(button => !button.hidden);
function search(query) { input.value = query; ctx.filter(); }
function key(key, target = input) {
  return {key,target,currentTarget:grid,preventDefault() { this.handled = true; }};
}
const roleButtons = () => $('preparation-role-availability').children.map(node => node.dataset.preparationRole);

(async () => {
  ctx.fill([]);
  ctx.render();
  assert.equal(grid.children.length,173);
  assert.equal(visible().length,173);
  assert.equal(grid.children.filter(button => button.tabIndex === 0).length,1);
  assert.equal($('preparation-gallery-status').textContent,'173 campeões');
  assert.equal($('preparation-quick-build').hidden,true);
  assert.equal($('preparation-search').hidden,true);
  assert.equal(observer.options.root,null,'Galeria usa a rolagem da página inteira');
  assert.equal(observer.targets.size,173);
  const imageCount = () => grid.children.filter(button => button.firstElementChild.children.length > 1).length;
  assert.equal(imageCount(),0,'O primeiro desenho não solicita os 173 retratos');
  observer.callback(grid.children.slice(0,12).map(target => ({target,isIntersecting:true})));
  assert.equal(imageCount(),12,'Somente os retratos próximos recebem uma URL');
  const portrait = grid.children[0].firstElementChild;
  assert.equal(portrait.children[1].src,`/assets/game/history-champion/${grid.children[0].dataset.championId}.png`);
  assert.equal(portrait.children[1].decoding,'async');
  assert.equal(portrait.firstElementChild.hidden,false,'Ausência no cache mantém o fallback');
  portrait.children[1].handlers.load();
  assert.equal(portrait.firstElementChild.hidden,true);

  const replacements = grid.replacements;
  for (let round=0; round<40; round++) {
    search('kindred'); search(''); ctx.fill(champions); ctx.render();
  }
  assert.equal(grid.replacements,replacements,'Busca e snapshots reaproveitam os 173 elementos');
  assert.equal(imageCount(),12);
  search('kAÍ sA');
  assert.deepEqual(visible().map(button => button.dataset.championId),[String(id("Kai'Sa"))]);
  search('sem nenhum resultado');
  assert.equal(visible().length,0);
  assert.equal($('preparation-gallery-status').textContent,'Nenhum campeão encontrado.');

  const expected = {Aatrox:'TOP',Ahri:'MID',Rammus:'JUNGLE',Kindred:'JUNGLE',Caitlyn:'ADC'};
  search('');
  grid.scrollTop = 123;
  let aborted = false;
  ctx.preparationSearchController = {abort() { aborted = true; }};
  vm.runInContext('preparationFollowClient = true',ctx);
  for (const [name, role] of Object.entries(expected)) {
    const button = tile(name);
    button.click();
    assert.equal(selection.at(-1).id,id(name));
    assert.equal(selection.at(-1).role,role);
    assert.equal(selection.at(-1).roleOrigin,'editorial');
    assert.equal(button.attrs['aria-pressed'],'true');
    assert.equal(grid.children.length,173);
  }
  assert.equal(aborted,true,'Selecionar outro campeão cancela a prévia anterior');
  assert.equal($('preparation-follow-client').attrs['aria-pressed'],'false');
  assert.equal(grid.scrollTop,123,'O clique mantém a posição da galeria');
  assert.equal($('preparation-search').hidden,true,'A consulta legada sai da interface de Campeões');
  assert.deepEqual(roleButtons(),['ADC']);
  assert.equal($('preparation-other-roles').hidden,false);
  const roleRequest = name => requests.find(r => r.path === `/api/preparation/roles?champion_id=${id(name)}`);
  const cardRequest = name => requests.find(r => r.path === `/api/preparation/catalog?view=champion-card&champion_id=${id(name)}`);
  roleRequest('Aatrox').resolve({champion_id:id('Aatrox'),role_availability:[{role:'SUPPORT',state:'available'}]});
  cardRequest('Aatrox').resolve({card:{id:id('Aatrox'),patch:'26.22'}});
  await new Promise(setImmediate);
  assert.deepEqual(roleButtons(),['ADC'],'A resposta atrasada do Aatrox não muda as funções da Caitlyn');
  assert.equal(selection.at(-1).id,id('Caitlyn'));
  assert.equal(selection.at(-1).championCard,null,'A ficha atrasada pertence a outro campeão');
  roleRequest('Caitlyn').resolve({champion_id:id('Caitlyn'),role_availability:[{role:'SUPPORT',state:'available'}]});
  cardRequest('Caitlyn').resolve({card:{id:id('Caitlyn'),patch:'26.22'}});
  await new Promise(setImmediate);
  assert.deepEqual(roleButtons(),['ADC','SUPPORT']);
  assert.equal(selection.at(-1).championCard.id,id('Caitlyn'));
  const stable = $('preparation-role-availability').children[0];
  ctx.render();
  assert.equal($('preparation-role-availability').children[0],stable,'Snapshots iguais mantêm os controles');

  search('ahri');
  const enter = key('Enter');
  ctx.searchKey(enter);
  assert.equal(enter.handled,true);
  assert.equal(input.value,'ahri','Selecionar preserva o filtro');
  const gallerySearch = $('preparation-gallery-search'), galleryToggle = $('preparation-gallery-toggle');
  assert.equal(gallerySearch.hidden,true);
  assert.equal(galleryToggle.attrs['aria-expanded'],'false');
  const beforeReopen = grid.children;
  const beforeCard = selection.at(-1);
  ctx.openGallery(true,true);
  assert.equal(gallerySearch.hidden,false);
  assert.equal(galleryToggle.attrs['aria-expanded'],'true');
  assert.equal(input.focused,true);
  assert.equal(input.value,'ahri');
  assert.equal(grid.children,beforeReopen);
  assert.equal(selection.at(-1),beforeCard,'Reabrir a busca não recria a ficha');
  assert.equal(tile('Ahri').attrs['aria-pressed'],'true');
  tile('Ahri').click();
  assert.equal(gallerySearch.hidden,true);
  assert.equal(galleryToggle.focused,true);
  assert.deepEqual(roleButtons(),['TOP','MID','SUPPORT']);
  $('preparation-role-availability').children[2].click();
  assert.equal(selection.at(-1).role,'SUPPORT');
  assert.equal(selection.at(-1).roleOrigin,'manual');
  ctx.state.client_session = {available:true,fresh:true,phase:'ChampSelect',draft:{allies:[{self:true,champion_id:id('Ahri'),role:'SUPPORT'}]}};
  ctx.render();
  assert.equal(selection.at(-1).roleOrigin,'observed');
  assert.match($('preparation-role-availability').children[2].title,/Observada na sessão/);

  search('');
  const first = visible()[0];
  ctx.searchKey(key('ArrowDown'));
  assert.equal(first.focused,true);
  ctx.gridKey(key('ArrowDown',first));
  assert.equal(visible()[3].tabIndex,0);
  ctx.gridKey(key('End',visible()[3]));
  assert.equal(visible().at(-1).tabIndex,0);
  assert.equal(ctx.changeMode('ARAM',{manual:true}),true);
  assert.equal(selection.at(-1).mode,'ARAM');
  assert.equal(selection.at(-1).role,'ARAM');
  assert.equal(selection.at(-1).championCard,null,'O catálogo Rift fica separado de ARAM');
  assert.equal($('preparation-role-field').hidden,true);
  assert.equal($('preparation-other-roles').hidden,true);
  assert.equal(grid.children.length,173);
  assert.equal(grid.replacements,replacements);
  assert.equal(ctx.changeMode('RIFT',{manual:true}),true);
  assert.equal(selection.at(-1).role,'SUPPORT','Voltar ao Rift recupera a função escolhida');

  assert.match(html, /id="preparation-champion-options"[^>]*role="group"/);
  assert.match(html, /type="hidden" id="preparation-champion"/);
  assert.doesNotMatch(html, /rb-champion-image|Escolha um campeão<\/strong>/);
  assert.match(html, /id="preparation-catalog-popover"[\s\S]*id="preparation-cache-panel"[\s\S]*id="preparation-quick-build"[\s\S]*id="preparation-preview"/);
  assert.match(html, /id="preparation-rune-page"/);
  assert.match(css, /\.preparation-champion-options\{[^}]*overflow:auto/);
  assert.match(css, /@media\(max-width:900px\)\{\s*\.preparation-workspace\{grid-template-columns:minmax\(0,1fr\)/);
  assert.match(css, /\.preparation-workspace:has\(#preparation-gallery-toggle:not\(\[hidden\]\)\)\{grid-template-columns:minmax\(0,1fr\)/);
  assert.match(css, /\.preparation-champion-tile\[aria-pressed="true"\]/);
  console.log('PASS D08.5.4: 173 retratos, busca, teclado, reuso, modos, função observada/editorial e respostas atrasadas');

  const visit = name => {
    $('preparation-champion').value=String(id(name));
    favoriteStar.dataset.championId=String(id(name));
    ctx.filter();
  };
  const shortcutGroups = () => $('preparation-shortcuts').children;
  const groupIds = index => shortcutGroups()[index].children.filter(node=>node.tag==='button')
    .map(node=>node.attrs['aria-label']);
  visit('Lee Sin');
  visit('Jinx');
  visit('Leona');
  assert.deepEqual(groupIds(1),['Leona','Jinx','Lee Sin']);
  ctx.toggleFavorite(id('Leona'));
  assert.deepEqual(groupIds(0),['Leona']);
  assert.deepEqual(groupIds(1),['Jinx','Lee Sin']);
  assert.equal(favoriteStar.attrs['aria-pressed'],'true');
  assert.deepEqual(JSON.parse(storage.get(ctx.matchupFavoritesKey)),[id('Leona')]);
  ctx.matchupFavoriteIds=null;
  ctx.filter();
  assert.deepEqual(groupIds(0),['Leona'],'Favorito recuperado da persistência compartilhada');
  ctx.toggleFavorite(id('Leona'));
  assert.deepEqual(groupIds(0),[]);
  assert.deepEqual(groupIds(1),['Leona','Jinx','Lee Sin']);
  const jinxShortcut = shortcutGroups()[1].children.find(node=>node.attrs['aria-label']==='Jinx');
  jinxShortcut.click();
  assert.equal($('preparation-champion').value,String(id('Jinx')));
  assert.equal($('preparation-follow-client').attrs['aria-pressed'],'false');
  assert.equal(input.value,'','Atalho preserva o filtro atual');
  assert.match(html,/id="preparation-follow-client"[^]*Seguir LoL/);
  assert.doesNotMatch(html,/preparation-toolbar-options|preparation-use-client|Seguir seleção do LoL/);
  assert.match(css,/\.preparation-shortcuts\{display:flex;align-items:center;flex-wrap:wrap/);
  console.log('PASS D08.5.26: favoritos persistentes e compartilhados, três recentes sem repetição e seleção por retrato');

  const timers=[];
  ctx.window.clearTimeout=()=>{};
  ctx.window.setTimeout=callback=>{ timers.push(callback); return timers.length; };
  Object.assign(ctx,{preparationContextBusy:false,preparationContextSerial:0,preparationPollTimer:null,
    preparationClientRequest:0,preparationClientOrder:0,preparationCache:{},preparationAutoAttempt:'',
    runeCustomized:()=>false,preparationItemCustomized:()=>false,editorialCustomized:()=>false,
    preparationExpiry:()=>null,searchPreparation(){},renderPreparationPatch(){}});
  vm.runInContext([
    slice('  function followPreparationSelection(', '  function manualPreparationSelection('),
    slice('  function acceptPreparationClient(', '  function stopPreparationPolling('),
    slice('  async function refreshPreparationClient(', '  function invalidatePreparationPreview('),
    slice('  function preparationModeQuery(', '  const preparationGalleryTiles'),
    'globalThis.follow = setPreparationFollowing;',
  ].join('\n'),ctx);
  ctx.acceptPreparationCache=()=>{};
  ctx.renderPreparationContext=()=>vm.runInContext('renderPreparationFollowing(); followPreparationSelection();',ctx);
  const response = champion => ({client:{available:true,champion_id:id(champion),role:'JUNGLE',client_mode:'RIFT',phase:'ChampSelect'}});
  const beforeFollow=$('preparation-champion').value;
  let requestIndex=requests.length;
  ctx.follow(true);
  assert.equal(requests[requestIndex].path,'/api/preparation');
  assert.equal($('preparation-follow-client').attrs['aria-pressed'],'true');
  assert.equal($('preparation-follow-client').dataset.state,'waiting');
  requests[requestIndex].resolve({client:{available:false,message:'Indisponível na fixture'}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal($('preparation-champion').value,beforeFollow);
  assert.equal($('preparation-follow-client').dataset.state,'waiting');
  assert.equal($('preparation-follow-status').textContent,'Habilitado · aguardando seleção');
  requestIndex=requests.length;
  timers.at(-1)();
  requests[requestIndex].resolve(response('Lee Sin'));
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal($('preparation-champion').value,String(id('Lee Sin')));
  assert.equal($('preparation-follow-client').dataset.state,'following');
  ctx.follow(false);
  assert.equal($('preparation-follow-client').dataset.state,'off');
  requestIndex=requests.length;
  timers.at(-1)();
  requests[requestIndex].resolve(response('Rammus'));
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal($('preparation-champion').value,String(id('Lee Sin')),'Desativar conserva a ficha');
  requestIndex=requests.length;
  ctx.follow(true);
  tile('Jinx').click();
  assert.equal($('preparation-follow-client').attrs['aria-pressed'],'false');
  requests[requestIndex].resolve(response('Rammus'));
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal($('preparation-champion').value,String(id('Jinx')),'Resposta anterior não substitui a seleção manual');
  assert.match(css,/h4:has\(>\.preparation-favorite-star\)\{display:flex;align-items:center/);
  console.log('PASS D08.5.26.1: ativar, aguardar cliente, retomar, desligar e seleção manual durante consulta');
})().catch(error => { console.error(error); process.exitCode = 1; });
