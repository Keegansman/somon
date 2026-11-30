'use strict';
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/app.js','utf8');
const start = source.indexOf('  let quickBuildCatalog,');
const end = source.indexOf('  let coachContextKey', start);
assert(start >= 0 && end > start);
const nodes = new Map();
function element(tag, cls = '', text = '') {
  return {tag,cls,text,dataset:{},attrs:{},style:{setProperty(name,value) { this[name]=value; },
      removeProperty(name) { delete this[name]; }},children:[],handlers:{},
    append(...children) {
      for (const child of children) {
        if (child.parent) child.parent.children.splice(child.parent.children.indexOf(child),1);
        child.parent = this;
        this.children.push(child);
      }
    },
    prepend(...children) { this.append(...children); this.children.unshift(...this.children.splice(-children.length)); },
    replaceChildren(...children) {
      for (const child of this.children) child.parent = null;
      this.children = [];
      this.append(...children);
    },
    setAttribute(name, value) { this.attrs[name] = value; },
    removeAttribute(name) { delete this.attrs[name]; },
    addEventListener(name, fn) {
      const before = this.handlers[name];
      this.handlers[name] = before ? (...args) => { before(...args); fn(...args); } : fn;
    },
    querySelectorAll(tag) { return this.children.flatMap(child => [...(child.tag === tag ? [child] : []), ...child.querySelectorAll(tag)]); },
    querySelector(tag) { return this.querySelectorAll(tag)[0]; },
    focus() { this.focused = true; }, select() { this.selected = true; },
    showModal() { this.open = true; },
    close() { this.open = false; this.handlers.close?.(); }
  };
}
function $(id) {
  if (!nodes.has(id)) nodes.set(id,element('div'));
  return nodes.get(id);
}
function text(node) { return [node.textContent ?? node.text,...node.children.map(text)].join(' '); }
const plan = {scene:'matchup',ownId:58,opponentId:24,ownName:'Renekton',opponentName:'Jax',mode:'RIFT',role:'TOP',
  strengths:'Mecânica da ficha',limits:'Pendente de validação',
  buildOptions:[{coreIds:[6692,3071],core:['Eclipse','Cutelo Negro']}]};
const state = {app:{mode:'live',match_session:'one'}, snapshot:{map_number:11,game_time:240,team_kills:4,enemy_kills:3,
  player:{team:'CHAOS'},objective_totals:{'Dragão abatido':{CHAOS:1,ORDER:0,unknown:2},'Torre destruída':null}},
  draft_plan_catalog:{plans:[plan]},purchase_guide:null};
const roles = ['TOP','JUNGLE','MID','ADC','SUPPORT'];
const players = {
  ally:roles.map((role,i)=>({role,champion:'Aliado '+i, champion_id:58+i,self:i===0,level:8,cs:80,
    kills:2,deaths:1,assists:3,items_available:true,items:[{id:1001,name:'Botas',slot:0,count:1}]})),
  enemy:roles.map((role,i)=>({role,champion:'Adversário '+i,champion_id:24+i,level:7,cs:71,items_available:true,items:[]}))
};
const panel = {tab:{equipment_prices:{1001:300},own_riot_id:'Dono#BR1'}};
players.ally[0].observed_role = 'TOP';
players.ally[0].role = 'SUPPORT'; // A preferência do Coach não define o pareamento do TAB.
const requests = [], clipboard = [];
const ctx = vm.createContext({$,element,state,setText:(id,text)=>$(id).textContent=text, panel, connected:true, stopped:false, currentView:'dashboard', playerProfiles:null, d07DemoPlanScene:'matchup',
  refreshPreparationFavorite() {}, togglePreparationFavorite() {}, preparationPlanning:false, draftDemoScene:null, draftBrowseOpen:false,
  selectEditorialPurchasePlan() {},
  api:path => new Promise(resolve => {if(path!=='/champion-profiles.json')requests.push({path,resolve});}), renderDraft() {},
  navigator:{clipboard:{async writeText(value) { clipboard.push(value); }}}, EDITORIAL_NAMES:{8010:'Conquistador'},
  currentMatchPanel:() => ctx.panel, playersCurrent:() => true, observedPlayers:team => players[team],
  playerChampion:player => player.champion, championCatalogEntry:(player,catalog) => catalog?.find(row =>
    player.champion_id ? row.id === player.champion_id : row.name === player.champion || row.key === player.champion),
  exactPlayerProfile:() => null,
  rosterNumber:value => value == null ? '—' : String(value), numberText:String, clock:() => '4:00',
  icon:() => element('svg'), d07Art:() => element('img'), championPortrait:() => element('img'),
  d07Rank:() => element('span','','Elo —'),
  gameIcon:(src,name,_className,fallback) => Object.assign(element('img','',fallback ? '' : name),{src,fallback}),
  d07OpenPreparation:() => element('button','','Abrir Preparação'),
  d07Briefing:() => element('div','','Plano educativo'), draftPlanSection:(label,...content) => {
    const node=element('details','',label); node.append(...content); return node;
  }, d07PlanLoadout:() => element('div','','Runas e build'),
  d07RoleLabels:{TOP:'Topo',JUNGLE:'Caçador',MID:'Meio',ADC:'Atirador',SUPPORT:'Suporte'}
});
const entries = source.slice(source.indexOf('  function finalBuildEntries('),source.indexOf('  function editorialItemName('));
const nameKey = source.slice(source.indexOf('  function championNameKey('),source.indexOf('  function championCatalogEntry('));
const asset = source.slice(source.indexOf('  function gameAsset('),source.indexOf('  function gameIcon('));
vm.runInContext("globalThis.finalBuildDerivations=0;" +
  source.slice(source.indexOf('  function championPerformanceGrade('),source.indexOf('  function homeChampionOrder(')) +
  source.slice(source.indexOf('  function preparationGlobalTier('),source.indexOf('  function preparationGalleryTile(')) +
  nameKey + asset + entries.replace("const rows = [];", "globalThis.finalBuildDerivations++; const rows = [];") + source.slice(start,end) + `
// Historical route/combination contracts exercise the shared reference calculation.
// D114 browser tests exercise its new single-recommendation presentation separately.
const championPrimaryEquipment=renderChampionEquipment;
globalThis.primaryEquipment=panel=>{const view=quickBuildViews.get(panel),choices=quickBuildOptions(view.subject,view);
  championPrimaryEquipment(view,choices.build,quickBuildModel(choices.build),view.championCard?.variants?.[choices.build.id],view.subject.assetVersion);};
renderChampionEquipment=renderChampionEquipmentReference;
globalThis.tab=renderSmartTab; globalThis.value=d07EquipmentValue; globalThis.total=d07TeamValue;
globalThis.savedBuild=panel=>JSON.stringify(quickBuildOptions(quickBuildViews.get(panel).subject,quickBuildViews.get(panel)).record?.current || null); globalThis.pair=d07RolePair; globalThis.objectives=d07ObjectiveScores; globalThis.build=d07TabBuildData;
globalThis.cardSelection=panel=>quickBuildViews.get(panel); globalThis.loading=()=>quickBuildLoading; globalThis.quickRender=renderQuickBuild; globalThis.retryCardImages=refreshPreparedCardImages;
globalThis.prefer=(champion,role)=>preparationBuildPreferences.set(champion,role);`,ctx);
const roleStart = source.indexOf('  function preparationEditorialRole(');
const roleEnd = source.indexOf('  function renderPreparationQuickBuild(',roleStart);
ctx.preparationRoles = roles;
vm.runInContext(source.slice(roleStart,roleEnd),ctx);
assert.equal(ctx.value(players.ally[0],{1001:300}),300);
const iconSource = source.slice(source.indexOf('  function gameIcon('),source.indexOf('  function purchaseOverlayControls('));
const cardImages = source.slice(source.indexOf('  function cardAssetPath('),source.indexOf('  function loadPreparationPortrait('));
const retries = [];
const iconContext = vm.createContext({
  element:(...args) => {
    const node = element(...args);
    node.addEventListener = (name,fn) => (node.handlers[name] ||= []).push(fn);
    return node;
  },
  window:{setTimeout(fn) { retries.push(fn); }}
});
vm.runInContext(asset + cardImages + iconSource,iconContext);
for (const [id, name] of [[2504,'Rookern Lamúrico'],[2524,'Bandocanos']]) {
  const path = `/assets/game/item/${id}.png`;
  const [fallback,image] = iconContext.gameIcon(path,name,'','—').children;
  image.isConnected = true;
  assert.equal(fallback.text,'—');
  assert.equal(image.src,path);
  image.handlers.error.forEach(fn=>fn());
  assert.equal(image.src,`/assets/game/match-item/current/${id}.png`,'Mesma rota alternativa da build-base');
  image.handlers.error.forEach(fn=>fn());
  assert.equal(fallback.hidden,false);
  assert.equal(image.hidden,true);
  assert.equal(retries.length,1,'Falha mantém a tentativa posterior do componente compartilhado');
  retries.pop()();
  assert.equal(image.src,path+'?retry=1');
  image.handlers.load.forEach(fn=>fn());
  assert.equal(fallback.hidden,true);
  assert.equal(image.hidden,false);
}
const [missingIcon,localItem] = iconContext.gameIcon('/assets/game/champion-card/item/3869?v=16.22.1','Missão','','—').children;
localItem.handlers.error.forEach(fn=>fn());
assert.equal(missingIcon.hidden,false);
assert.equal(localItem.hidden,true);
assert.equal(localItem.dataset.cardPending,'true');
assert.equal(retries.length,0,'A ficha aguarda o cache em vez de tentar fontes no navegador');
iconContext.document = {querySelectorAll:()=>[localItem]};
iconContext.refreshPreparedCardImages({recent:[['item/3869',1]]});
assert.equal(localItem.src,'/assets/game/champion-card/item/3869?v=16.22.1');
localItem.handlers.load.forEach(fn=>fn());
assert.equal(localItem.dataset.cardPending,undefined);
assert.equal(ctx.value(players.ally[0],{}),null);
assert.equal(ctx.value({...players.ally[0],items_available:false},{1001:300}),null);
assert.equal(ctx.value({items_available:true,items:[{id:99,slot:6,count:1}]},{}),0);
assert.equal(ctx.value({items_available:true,items:[{id:1001,slot:0,count:2}]},{1001:300}),600);
assert.equal(ctx.value({items_available:true,items:[{id:1001,slot:0,count:2}]},{1001:0}),0);
assert.equal(ctx.value({items_available:true,items:[{id:1001,slot:0,count:0}]},{1001:300}),null);
assert.equal(ctx.total(players.ally,{1001:300}),1500);
assert.equal(ctx.total(players.ally.slice(0,4),{1001:300}),null);
assert.equal(ctx.pair({ally:[...players.ally,players.ally[0]],enemy:players.enemy},'TOP',true),null);
assert.deepEqual(Array.from(ctx.objectives(state.snapshot.objective_totals,'CHAOS','Dragão abatido')),[1,0]);
assert.deepEqual(Array.from(ctx.objectives(state.snapshot.objective_totals,'CHAOS','Torre destruída')),[null,null]);

$('draft-layout').hidden = true;
players.enemy[1].items = [{id:1001,name:'Botas',slot:0,count:2}];
players.enemy[2].items = [{id:1001,name:'Botas',slot:0,count:1}];
players.enemy[3].items = [{id:9999,name:'Sem preço',slot:0,count:1}];
ctx.tab();
assert.equal($('tab-intelligent').hidden,false);
assert.equal($('tab-phases').hidden,true);
assert.equal($('tab-phase-match').attrs['aria-current'],'step');
assert.equal($('tab-phase-loading').attrs['aria-current'],undefined);
assert.deepEqual($('tab-rosters').children.map(group => group.children.length - 1),[5,5]);
assert.equal($('tab-rosters').children[0].children[1].children.at(-1).children.length,6);
assert.match(text($('tab-rosters')), /Dono#BR1/);
assert.doesNotMatch(text($('tab-rosters')), /#DEMO/);
assert.match(text($('tab-equipment')), /Equipamentos · aliados.*1500 g.*Diferença por função/);
assert.match($('tab-equipment').children[0].title, /Valor estimado dos itens observados/);
assert.match(text($('tab-equipment')), /← Aliados.*Equilíbrio.*Adversários →/);
assert.match(text($('tab-equipment')), /Valor incompleto/);
assert.match(text($('tab-overview')), /Dragões.*1 × 0.*Parcial · 2 sem equipe/);
assert.doesNotMatch(text($('tab-overview')), /Próx\. dragão/);
assert.equal($('live-objectives').children.length,0);
assert.equal($('live-objectives').hidden,true);
const inventory = (team, index) => $('tab-rosters').children[team].children[index + 1].children.at(-1);
assert.equal(inventory(0, 0).dataset.inventory,'available');
assert.equal(inventory(0, 0).children[1].attrs['aria-label'],'Espaço 2 vazio');
assert.equal(inventory(1, 0).dataset.inventory,'empty');
assert.equal(inventory(1, 0).dataset.note,'Vazio');
players.enemy[0].items_available = false;
players.enemy[0].items = [{id:1001,name:'Leitura incompleta',slot:0,count:1}];
ctx.tab();
assert.equal(inventory(1, 0).dataset.inventory,'unavailable');
assert.equal(inventory(1, 0).children[0].attrs['aria-label'],'Espaço 1 indisponível');
assert.match($('tab-comparison').querySelectorAll('strong').find(n=>n.cls==='d07-delta').title, /Inventário indisponível ou incompleto/);
players.enemy[0].items_available = true;
players.enemy[0].items = [];
ctx.tab();
const balances = () => $('tab-equipment').children[1].children.find(node => node.cls === 'd07-lanes');
const chart = balances();
const readings = () => balances().children.map(({children:[,plot,value]}) =>
  [plot.children[0]?.cls,plot.children[0]?.dataset.side,plot.children[0]?.style.width,value.text]);
assert.deepEqual(readings(),[['d07-lane-bar','ally','3%','+300 g'],['d07-lane-bar','enemy','3%','−300 g'],
  ['d07-lane-marker',undefined,undefined,'0 g'],[undefined,undefined,undefined,'—'],['d07-lane-bar','ally','3%','+300 g']]);
assert.match(chart.children[1].children[2].attrs['aria-label'], /a mais para os adversários/);
assert.match(chart.children[3].children[2].attrs['aria-label'], /Preço de equipamento indisponível/);
assert.match(text($('tab-comparison')), /Aliado 0.*VS.*\+300 g.*Adversário 0/);
assert.match(text($('tab-build')), /Próximo item indisponível/);

assert.match(text($('tab-plan')), /Carregando perfis locais/);
assert.doesNotMatch(text($('tab-plan')), /Plano educativo/);
const rosterBeforeTick = $('tab-rosters').children[0];
const planBeforeTick = $('tab-plan').children[0];
const buildBeforeTick = $('tab-build').children[0];
state.snapshot.game_time += 1;
ctx.tab();
assert.equal($('tab-rosters').children[0], rosterBeforeTick);
assert.equal($('tab-plan').children[0], planBeforeTick);
players.ally[0].cs += 1;
ctx.tab();
assert.equal(balances(),chart,'Alteração de CS não recria o gráfico');
assert.equal($('tab-build').children[0],buildBeforeTick);
players.ally[0].observed_role = 'AUTO';
ctx.tab();
assert.equal(readings()[0][3],'—','Função local incerta não usa preferência do Coach');
assert.match(text($('tab-rosters')), /Função não informada/);
players.ally[0].observed_role = 'TOP';
players.enemy[0].role = 'JUNGLE';
ctx.tab();
assert.equal(readings()[0][3],'—','Sem adversário com função correspondente');
assert.equal(readings()[1][3],'—','Dois adversários da mesma função são ambíguos');
assert.match(balances().children[1].children[2].attrs['aria-label'], /Mais de um jogador/);
players.enemy[0].role = 'TOP';
panel.tab.equipment_prices[2001] = 20000;
players.ally[0].items.push({id:2001,name:'Item de teste',count:1,slot:1});
ctx.tab();
assert.equal(readings()[0][3],'+20300 g');
assert(Math.abs(parseFloat(readings()[0][2]) - 25.375) < 0.001);
assert.match(text($('tab-equipment')), /40000 g por lado/);
players.ally[0].items.pop();
ctx.tab();
assert.deepEqual(readings()[0],['d07-lane-bar','ally','0.375%','+300 g'],'A escala não encolhe quando o item sai');
ctx.panel = null;
ctx.tab();
assert(readings().every(row => row[3] === '—'));
assert.match(text($('tab-score')), /Leitura desatualizada/);
ctx.panel = panel;
ctx.tab();
assert.equal(readings()[0][2],'0.375%','Reconectar à mesma partida mantém a escala');
state.app.match_session = 'two';
ctx.tab();
assert.equal(readings()[0][2],'3%','Partida nova retoma a escala inicial');
ctx.draftDemoScene='revealed';state.app.mode='demo';
$('draft-layout').hidden = false;
ctx.tab();
assert.equal($('tab-intelligent').hidden,true);
assert.equal($('tab-phase-match').attrs['aria-current'],undefined);
ctx.draftDemoScene=null;state.app.mode='live';
$('draft-browser').hidden = false;
ctx.tab();
assert.equal($('tab-intelligent').hidden,false,'Consulta durante uma partida não substitui o estágio ativo');
$('draft-browser').hidden = true;
$('draft-layout').hidden = true;
ctx.tab();
assert.equal($('tab-phase-match').attrs['aria-current'],'step');

state.purchase_guide = {available:true,selection:{automatic:false},
  editorial_core:[{id:6692,name:'Eclipse'},{id:3071,name:'Cutelo Negro'}],completed_core_ids:[6692],
  target:{id:3071,name:'Cutelo Negro',remaining_cost:1450,affordable:false},
  affordable:[{id:1036,name:'Espada Longa',cost:350,needs_slot:false}]};
ctx.tab();
assert.match(text($('tab-build')), /Ordem de compra 1\/6.*Cutelo Negro.*1450 g restantes.*Componente disponível.*350 g/);
state.purchase_guide.affordable = [];
state.purchase_guide.upcoming = [{id:1036,name:'Espada Longa',cost:350,missing_gold:100,needs_slot:false}];
ctx.tab();
assert.match(text($('tab-build')), /Componente da receita.*Espada Longa.*350 g.*faltam 100 g/);
for (const message of ['Aguardando o catálogo local de preços e receitas do cliente.',
  'Seu inventário atual não foi informado por completo.', 'O ouro atual não foi informado nesta leitura.',
  'A build escolhida é de outro modo.']) {
  state.purchase_guide = {...state.purchase_guide,available:false,editorial_name:'Configuração de teste',message};
  ctx.tab();
  assert(text($('tab-build')).includes(message));
  assert.match($('tab-build').title, /Configuração de teste/);
  assert.doesNotMatch(text($('tab-build')), /concluídos|1450 g restantes/);
}
state.purchase_guide = {...state.purchase_guide,available:true,editorial_context_message:'A build escolhida é de outra função.'};
ctx.tab();
assert.match($('tab-build').title, /Configuração de teste/);assert.match(text($('tab-build')), /A build escolhida é de outra função/);
assert.doesNotMatch(text($('tab-build')), /1450 g restantes/);
delete state.purchase_guide.editorial_context_message;
assert.match(ctx.build(players.ally[0],{...state.purchase_guide,selection:{automatic:true}},null,false).message,/automática/);
assert.equal(ctx.build(players.ally[0],{...state.purchase_guide,target:{id:999}},null,false).target,null);
assert.equal(ctx.build(players.ally[0],null,{buildOptions:[{coreIds:[6631],core:['Quebrapassos']}]},true).target.remaining_cost,null);

state.app.mode = 'demo';
ctx.tab();
assert.match(text($('tab-score')), /DEMONSTRAÇÃO/);
assert.match(text($('tab-rosters')), /Renekton#DEMO/);
assert.doesNotMatch(text($('tab-rosters')), /Dono#BR1/);
assert.match(text($('tab-plan')), /Plano educativo.*Mecânica da ficha/);
assert.match(text($('tab-build')), /Cutelo Negro/);
state.draft_plan_catalog.plans.push({...plan,scene:'matchup-warwick',ownId:19,opponentId:20,
  ownName:'Warwick',opponentName:'Nunu e Willump',role:'JUNGLE',strengths:'Mecânica Warwick',buildOptions:[]});
ctx.d07DemoPlanScene = 'matchup-warwick';
ctx.tab();
assert.match(text($('tab-comparison')), /Warwick.*Nunu e Willump/);
assert.match(text($('tab-plan')), /Mecânica Warwick/);
ctx.panel = null;
ctx.tab();
assert.deepEqual($('tab-rosters').children.map(group => group.children.length - 1),[5,5]);
assert.doesNotMatch(text($('tab-rosters')), /#DEMO|Dono#BR1/);
assert.match(text($('tab-build')), /Próximo item indisponível/);

state.client_session = {available:true,fresh:true,phase:'GameStart'};
ctx.tab();
assert.equal($('tab-loading').hidden,true,'Demonstração não herda carregamento real');
state.app.mode = 'live';
ctx.tab();
assert.equal($('tab-loading').hidden,false);
assert.equal($('tab-layout').hidden,true);
assert.equal($('tab-phase-loading').attrs['aria-current'],'step');
assert.equal($('tab-phase-match').attrs['aria-current'],undefined);
state.client_session.fresh = false;
ctx.tab();
assert.equal($('tab-loading').hidden,true);
assert.equal($('tab-phases').hidden,true);
assert.equal($('tab-layout').hidden,false);
state.client_session = {available:true,fresh:true,phase:'Reconnect'};
ctx.tab();
assert.equal($('tab-phases').hidden,true);
assert.match(text($('tab-score')), /Reconexão informada/);
state.client_session.phase = 'InProgress';
ctx.panel = panel;
ctx.tab();
assert.equal($('tab-loading').hidden,true);
assert.equal($('tab-phase-match').attrs['aria-current'],'step');
state.client_session.phase = 'EndOfGame';
ctx.tab();
assert.equal($('tab-phases').hidden,true);
assert(readings().some(row => row[3] !== '—'),'Equipamentos finais permanecem visíveis');
assert.match(text($('tab-rosters')), /Dono#BR1/);
assert.match(text($('tab-score')), /Partida encerrada.*leitura final/);

const html = fs.readFileSync('web/index.html','utf8');
const css = fs.readFileSync('web/style.css','utf8');
assert.match(html,/id="tab-quick-build".*hidden/);
assert.match(html,/id="tab-layout">\s*<section id="tab-equipment"[^>]*><\/section>\s*<div class="live-left-column"><div id="tab-rosters"/);
assert.match(css,/d085-quick-columns\{[^}]*minmax\(0,2fr\) minmax\(0,3fr\)/);
assert.match(css,/@container\(max-width:300px\)\{\.d085-quick-columns\{grid-template-columns:minmax\(0,1fr\)/);
assert.match(css,/d085-quick-choice\{[^}]*minmax\(0,1fr\)/);
assert.match(css,/@media\(max-width:560px\)\{\.d085-quick-choice\{grid-template-columns:minmax\(0,1fr\)/);
assert.doesNotMatch(html,/d07-tab-jumps|data-tab-section/);
assert.doesNotMatch(source,/data-tab-section/);
assert.match(source,/currentView === "dashboard" \? 3500 : 5000/);
const connectionError = source.slice(source.indexOf('  function showConnectionError'),source.indexOf('  async function pollState'));
assert.match(connectionError,/renderClientSession\(\);\s*renderPlayers\(\);/);
assert.match(css,/\.d07-item-slots\{[^}]*repeat\(6,minmax\(0,1fr\)\)/);
assert.match(css,/\.preparation-variant-options\{[^}]*flex-wrap:wrap/);
assert.match(css,/\.preparation-rune-variant\[aria-pressed="true"\]/);
assert.match(css,/\.d085-flexible-choices\{display:flex;flex-wrap:wrap/);
assert.match(css,/\.d085-base-comparison\{display:inline-flex;align-items:center;flex-wrap:wrap/);
assert.match(css,/\.d085-variant-item-groups\{display:flex;flex-wrap:wrap/);
assert.match(css,/\.d085-variant-preview-list\{display:flex;flex-wrap:wrap/);
assert.match(css,/\.d085-variant-preview-list>\.d07-item-slot\{width:54px;height:54px/);
assert.match(css,/\.d085-variant-items \.d085-flexible-choice\{width:54px;height:54px/);
assert.match(css,/\.d085-variant-items \.d085-flexible-choice:focus-visible\{outline:/);
assert.match(css,/\.d085-card-level-scroll\{overflow-x:auto/);
assert.match(css,/\.d085-quick-group \.game-icon,\.d085-flexible-choice>\.game-icon\{width:22px;height:22px/);
assert.match(css,/\.d07-lanes::before\{[^}]*grid-area:1\/2\/-1\/3/);
assert.match(css,/\.d07-lane-bar\{[^}]*min-width:2px;max-width:50%/);
assert.match(css,/\.d07-lane-bar\[data-side="ally"\]\{right:50%/);
assert.match(css,/\.d07-lane-bar\[data-side="enemy"\]\{left:50%/);
assert.match(css,/\.d07-lane-marker\{left:50%/);
assert.match(css,/--d07-tab-face-size:clamp\(44px,3\.8vw,56px\)/);
assert.match(css,/--d07-tab-face-size:38px/);
assert.match(css,/@media\(max-width:1040px\)\{\.d07-draft-layout,\.d07-tab-layout\{grid-template-columns:minmax\(0,1fr\)/);
console.log('PASS TAB D08.1: balança D07.2, inventários, objetivos parciais, motivos da build, fases e isolamento');

const quick = $('tab-quick-build');
const ally = index => $('tab-rosters').children[0].children[index + 1];
const localFixture = {
  patch:'26.22', revision:'rev-1', item_names:{1001:'Botas',2003:'Poção de Vida',3071:'Cutelo Negro',6692:'Eclipse',3111:'Passos de Mercúrio',6333:'Dança da Morte',3026:'Anjo Guardião',3031:'Gume do Infinito',3139:'Alvorada Prateada'}, rune_names:{8000:'Precisão',8010:'Conquistador'},
  item_details:{1001:{boots:true,cost:300,attributes:'25 de Velocidade de Movimento'},3071:{boots:false,cost:3000,attributes:'400 de Vida'},
    3111:{boots:true,cost:1250,attributes:'20 de Resistência Mágica'},6333:{boots:false,cost:3300,attributes:''},
    3026:{boots:false,cost:3200,attributes:'Armadura'},3031:{boots:false,cost:3500,attributes:'75 de Dano de Ataque'},3139:{boots:false,cost:3000,attributes:''}},
  rune_descriptions:{8010:'Descrição local da runa'},
  champions:[{id:59,name:'Yone',key:'Aliado 1'},{id:25,name:'Morgana',key:'Adversário 1'}],
  builds:[...roles.slice(0,4).map((role,i)=>({id:'principal-'+i,mode:'RIFT',role,champion_id:58+i,name:'Principal '+i,
    primary:8000,secondary:8400,runes:[8010,9111,9104,8299,8429,8451,5005,5008,5001],
    items:{starter:[2003],boots:[1001],core:[3071],complement:[6692],situational:[3111]},
    style:'Justificativa existente',order_basis:i === 1 ? 'editorial' : null,purchase_order:i === 1 ? [2003,1001,3071,6692] : []}))]
};
localFixture.builds.push({...localFixture.builds[1],id:'alternativa',name:'Alternativa selva',secondary:8300,runes:[8010,9111,9104,8299,8304,8345,5007,5008,5001],items:{...localFixture.builds[1].items,core:[3071,6333]},purchase_order:[],order_basis:null});
localFixture.builds.push({...localFixture.builds[1],id:'outra-funcao',role:'MID',name:'Alternativa meio'});
localFixture.builds[0].items.situational = [3111,6333,3026,3071];
localFixture.guidance = {'principal-0': {
  3026:{when:'Quando a ressurreição for útil.',substitutions:[
    {original_item_id:3026,alternative_item_id:6333,original_function:'Ressurreição',alternative_function:'Adiar dano',
      tradeoff:'Troca revisada',condition:'Na situação documentada'},
    {original_item_id:3026,alternative_item_id:3071,tradeoff:'Incompatível porque duplica o núcleo'}]},
  6333:{when:'Contra dano físico observado.'}
}};

(async () => {
  state.client_session.phase = 'InProgress';
  state.app.match_session = 'd085';
  players.ally[1].role = 'AUTO';
  ctx.tab();
  assert.equal(requests.length,1);
  assert.equal(requests[0].path,'/api/preparation/catalog?view=editorial');
  ally(0).handlers.click();
  ally(1).handlers.click();
  assert.match(text(quick),/Aliado 1.*Carregando/);
  const roster = $('tab-rosters').children[0];
  requests[0].resolve({editorial:localFixture});
  await ctx.loading();
  assert.equal($('tab-rosters').children[0],roster,'O resultado só atualiza a ficha');
  assert.match(text(quick),/Yone.*Função não confirmada.*Escolha uma função/);
  assert.doesNotMatch(text(quick),/Aliado 0|Dono#BR1/);
  const role = quick.querySelector('select');
  role.value = 'JUNGLE'; role.handlers.change();
  assert.match(text(quick),/Conquistador.*Itens iniciais.*Roteiro de compra.*Inventário observado/);
  const runeGroups = quick.querySelectorAll('div').filter(node => node.cls === 'd085-quick-rune-icons');
  assert.deepEqual(runeGroups.map(node => node.children.length),[4,2,3]);
  assert.match(runeGroups[0].children[0].title,/Conquistador · Descrição local da runa/);
  assert.doesNotMatch(text(quick),/Ver todas as runas/);
  assert.doesNotMatch(text(quick),/Próxima etapa do roteiro\s+Cutelo/,'Função consultada não confirma a função jogada');
  players.ally[1].role = 'JUNGLE';
  ctx.tab();
  assert.match(text(quick),/Próxima etapa do roteiro\s+Cutelo Negro/);
  const opts = quick.querySelector('select');
  players.ally[1].items = [{id:3071,name:'Cutelo Negro',slot:0,count:1}];
  ctx.tab();
  assert.equal(quick.querySelector('select'),opts,'Novo inventário mantém os controles');
  opts.value = 'alternativa'; opts.handlers.change();
  assert.match(text(quick),/Núcleo principal.*Ordem de compra não informada.*Próxima etapa do roteiro indisponível/);
  assert.equal(quick.querySelectorAll('div').filter(node => node.cls === 'd07-item-slots').at(-1).children[0].title,'Cutelo Negro');
  players.ally[1].riot_id = 'NOME_PRIVADO#TESTE';
  players.ally[1].items[0].name = 'PUUID_PRIVADO_FIXTURE';
  ctx.tab();
  const copy = quick.querySelectorAll('button').find(button => button.text === 'Copiar contexto para IA');
  await copy.handlers.click();
  assert.match(clipboard[0],/Campeão: Yone[\s\S]*Função: Caçador[\s\S]*Adversário identificado: Morgana/);
  assert.match(clipboard[0],/Observação da sessão\n- Inventário: Cutelo Negro/);
  assert.match(clipboard[0],/Curadoria editorial[\s\S]*Runas principais: Conquistador[\s\S]*Fragmentos: /);
  assert.doesNotMatch(clipboard[0],/Dono#BR1|NOME_PRIVADO|PUUID_PRIVADO|g restantes/);
  ctx.navigator.clipboard.writeText = async () => { throw new Error('indisponível'); };
  await copy.handlers.click();
  assert.equal(quick.querySelectorAll('textarea').find(node=>node.readOnly).selected,true);
  players.ally[1].items_available = false;
  ctx.tab();
  assert.match(text(quick),/Inventário indisponível nesta leitura/);
  delete players.ally[1].champion_id;
  ctx.tab();
  assert.equal(ally(1).tag,'button','O nome observado resolve pelo catálogo local sem ícones carregados');
  for (let index = 0; index < 5; index++) {
    const row = ally(index);
    assert.equal(row.tag,'button');
    row.handlers.click();
    assert.equal(ally(index),row,'Clique não reconstrói as equipes');
    assert.equal(row.attrs['aria-pressed'],'true');
    assert.match(text(quick),new RegExp(index === 1 ? 'Yone' : 'Aliado ' + index));
    assert(quick.querySelectorAll('div').some(node => node.cls === 'd07-item-slots d085-edit-slots' && node.children.length === 6));
  }
  assert.match(text(quick),/Sem build editorial/);
  quick.querySelectorAll('button').find(button => button.text === 'Minha build').handlers.click();
  assert.match(text(quick),/Aliado 0 Você · Dono#BR1/);
  ctx.panel = null; ctx.tab();
  assert.equal(quick.hidden,true);
  ctx.panel = panel; ctx.tab();
  assert.equal(quick.hidden,false,'Mesmo jogo após uma leitura desatualizada');
  quick.querySelector('button').handlers.click();
  assert.equal(quick.hidden,true);
  ally(2).handlers.click();
  players.ally[2].champion_id = 999;
  ctx.tab();
  assert.equal(quick.hidden,true,'Troca do campeão invalida a ficha');
  ally(3).handlers.click();
  state.app.match_session = 'd085-new';
  ctx.tab();
  assert.equal(quick.hidden,true,'Nova sessão invalida a ficha');
  state.snapshot.map_number = 12; state.snapshot.game_mode = 'ARAM';
  ctx.tab();
  ally(1).handlers.click();
  assert.match(text(quick),/ARAM.*Sem build editorial/);
  assert.doesNotMatch(text(quick),/Conquistador/);
  state.snapshot.map_number = 11; state.snapshot.game_mode = 'CLASSIC';
  ctx.tab();
  ally(1).handlers.click();
  state.client_session.phase = 'EndOfGame';
  ctx.tab();
  assert.equal(quick.hidden,false,'Leitura final conserva a consulta selecionada');
  state.app.mode = 'demo';
  ctx.tab();
  $('tab-rosters').children[0].children.find(row => row.cls.includes('is-self')).handlers.click();
  assert.match(text(quick),/Warwick#DEMO/);
  state.app.mode = 'live';
  ctx.tab();
  assert.equal(quick.hidden,true,'Modo real não herda o cartão demonstrativo');
  assert.equal(requests.length,1,'Uma leitura do catálogo para todas as escolhas');

  state.client_session.phase = 'InProgress';
  ctx.tab();
  const previousDerivations = ctx.finalBuildDerivations;
  for (let round = 0; round < 20; round++) {
    for (let index = 0; index < 5; index++) ally(index).handlers.click();
  }
  assert.equal(ctx.finalBuildDerivations,previousDerivations,'100 trocas entre fichas já abertas reutilizam as derivações');
  state.editorial_build_revision = 'rev-2';
  ctx.tab();
  const older = ctx.loading();
  state.editorial_build_revision = 'rev-3';
  ctx.tab();
  const newer = ctx.loading();
  ally(1).handlers.click();
  ally(0).handlers.click();
  assert.match(text(quick),/Aliado 0.*Carregando/);
  const version = (revision,name) => ({editorial:{...localFixture,revision,
    builds:localFixture.builds.map((row,index)=>index === 0 ? {...row,name} : row)}});
  requests[2].resolve(version('rev-3','Build revisada'));
  await newer;
  assert.match(text(quick),/Aliado 0.*Build revisada/);
  requests[1].resolve(version('rev-2','Build obsoleta'));
  await older;
  assert.doesNotMatch(text(quick),/Build obsoleta/);
  assert.match(text(quick),/Build revisada/);
  console.log('PASS D08.5.1: runas visíveis, cópia privada, balança no topo, 100 trocas sem refazer a build e revisão fora de ordem');

  assert.equal(ctx.preparationEditorialRole(59,'RIFT','').role,'JUNGLE');
  assert.equal(ctx.preparationEditorialRole(59,'RIFT','').suggestedRole,true);
  assert.equal(ctx.preparationEditorialRole(59,'RIFT','MID').role,'MID');
  ctx.prefer(59,'JUNGLE');
  assert.equal(ctx.preparationEditorialRole(59,'RIFT','MID').role,'JUNGLE');
  assert.equal(ctx.preparationEditorialRole(58,'ARAM','TOP').role,'ARAM');
  const prep = $('preparation-quick-build');
  const editPanel = $('draft-test-editor');
  const renekton = {id:58,name:'Renekton',role:'TOP',mode:'RIFT',self:true,session:'prep'};
  ctx.quickRender(editPanel,{...renekton,suggestedRole:true},{});
  const slots = node => node.querySelectorAll('div').find(el=>el.cls === 'd07-item-slots d085-edit-slots')?.children;
  const button = (node,label) => node.querySelectorAll('button').find(el=>el.text === label);
  const saved = $('draft-quick-build');
  assert.match(text(editPanel),/sugestão do catálogo.*Conquistador.*Fragmentos/);
  assert.equal(slots(editPanel).length,6);
  assert.equal(slots(editPanel).filter(slot=>slot.title).length,3);
  assert.match(text(editPanel),/Anjo Guardião → Dança da Morte/);
  assert.match(text(editPanel),/Sem complemento revisado/);
  assert.equal(button(editPanel,'Trocar por Dança da Morte'),undefined,'Uma troca exige o item de referência');
  button(editPanel,'Planejar Anjo Guardião').handlers.click();
  assert.doesNotMatch(text(editPanel),/Incompatível porque duplica o núcleo/);
  button(editPanel,'Trocar por Dança da Morte').handlers.click();
  assert.match(slots(editPanel)[3].title,/Dança da Morte/);
  ctx.quickRender(saved,{id:58,name:'Renekton',role:'TOP',mode:'RIFT',self:true,session:'draft-fixture'},{});
  assert.match(slots(saved)[3].title,/Dança da Morte/);
  assert.match(saved.querySelectorAll('textarea').find(node=>node.readOnly).value,/4\. Dança da Morte \(substituição revisada\).*6\. Sem recomendação/);
  ctx.tab();
  assert.match(slots(quick)[3].title,/Dança da Morte/);
  const yourBuild = $('tab-build').querySelectorAll('div').filter(el=>el.cls === 'd07-item-slots');
  assert.equal(yourBuild.length,1,'Somente a trilha planejada, sem inventário duplicado');
  assert.match(yourBuild[0].children[3].title,/Dança da Morte/);
  state.app.mode = 'demo'; ctx.d07DemoPlanScene = 'matchup'; ctx.tab();
  assert.doesNotMatch(text($('tab-build')),/substituição revisada|manual/,'D93 Demo usa catálogo completo, sem herdar edições pessoais reais');
  state.app.mode = 'live'; ctx.tab(); ally(0).handlers.click();
  ctx.quickRender(saved,{id:58,name:'Renekton',role:'TOP',mode:'RIFT',self:false,session:'draft-aliado'},{});
  assert.equal(slots(saved)[3].title,undefined,'Planejamento pessoal não entra na ficha de aliado');
  button(editPanel,'Desfazer substituição').handlers.click();
  assert.match(slots(editPanel)[3].title,/Anjo Guardião/);
  button(editPanel,'Restaurar build editorial').handlers.click();
  ctx.tab();
  assert.equal(slots(quick)[3].title,undefined);
  assert.equal(ctx.finalBuildEntries({boots:[3047,3111],core:[1,2],complement:[3,4,5]}).filter(Boolean).length,6);
  assert.equal(ctx.finalBuildEntries({boots:[3047,3111],core:[1,2],complement:[3,4,5]})[1].id,1);
  assert.equal(requests.length,3,'Consulta, publicação e trocas usam o mesmo catálogo carregado');
  console.log('PASS D08.5.2: função sugerida, seis espaços, troca e restauração, Draft, TAB, aliados e resumo');

  const fixtureBefore = JSON.stringify(localFixture.builds);
  function search(node, slot, query) {
    slots(node)[slot].handlers.click();
    const input = node.querySelector('input');
    assert.equal(input.type,'search');
    input.value = query;
    input.handlers.input();
    return node.querySelectorAll('button').filter(entry => entry.cls === 'd085-equipment-result');
  }
  assert.equal(ctx.gameAsset('/assets/game/history-item/current/3031.png'),'/assets/game/history-item/current/3031.png');
  assert.equal(ctx.gameAsset('/assets/game/history-item/current/../../3031.png'),null);
  let [result] = search(editPanel,4,'gume infinito');
  assert.match(text(result),/Gume do Infinito.*3500 g.*75 de Dano de Ataque/);
  assert.equal(result.children[0].src,'/assets/game/history-item/current/3031.png');
  result.handlers.click();
  [result] = search(editPanel,5,'ALVORÁDA');
  assert.match(text(result),/Alvorada Prateada.*Atributos não informados/);
  result.handlers.click();
  [result] = search(editPanel,3,'cutelo');
  assert.equal(result.disabled,true);
  assert.match(text(result),/já ocupa outro espaço/);
  button(editPanel,'Fechar seletor').handlers.click();
  [result] = search(editPanel,3,'mercurio');
  assert.equal(result.disabled,true);
  assert.match(text(result),/apenas um par de botas/);
  button(editPanel,'Fechar seletor').handlers.click();
  assert.equal(search(editPanel,3,'poção').length,0,'Consumível não entra pelo seletor');
  button(editPanel,'Fechar seletor').handlers.click();

  button(editPanel,'Planejar Anjo Guardião').handlers.click();
  assert.match(text(editPanel),/Sai Anjo Guardião · entra Dança da Morte/);
  button(editPanel,'Trocar por Dança da Morte').handlers.click();
  assert.equal(slots(editPanel).filter(slot => slot.title).length,6);
  assert.deepEqual(slots(editPanel).map(slot=>slot.dataset.origin),['editorial','editorial','editorial','situational','manual','manual']);
  assert.match(text(editPanel),/Troca revisada.*Na situação documentada/);
  assert.match(editPanel.querySelectorAll('textarea').find(node=>node.readOnly).value,/4\. Dança da Morte \(substituição revisada\).*5\. Gume do Infinito \(manual\).*6\. Alvorada Prateada \(manual\)/);
  assert.match(editPanel.querySelectorAll('textarea').find(node=>node.readOnly).value,/Espaços do plano, sem ordem de compra/);
  button(editPanel,'Desfazer última alteração').handlers.click();
  assert.match(slots(editPanel)[3].title,/Anjo Guardião/);
  button(editPanel,'Trocar por Dança da Morte').handlers.click();
  button(editPanel,'Desfazer substituição').handlers.click();
  assert.match(slots(editPanel)[3].title,/Anjo Guardião.*Referência/);
  assert.match(slots(editPanel)[4].title,/Gume/,'Desfazer o par preserva escolhas livres');

  [result] = search(editPanel,0,'mercurio');
  assert.equal(result.disabled,false,'A própria posição das botas aceita substituição');
  result.handlers.click();
  button(editPanel,'Limpar escolhas flexíveis').handlers.click();
  assert.match(slots(editPanel)[0].title,/Passos de Mercúrio/);
  assert.equal(slots(editPanel)[4].title,undefined);
  assert.equal(slots(editPanel)[5].title,undefined);
  button(editPanel,'Desfazer última alteração').handlers.click();
  assert.match(slots(editPanel)[5].title,/Alvorada/);
  search(editPanel,1,'');
  button(editPanel,'Remover item').handlers.click();
  assert.equal(slots(editPanel)[1].title,undefined);
  button(editPanel,'Restaurar build editorial').handlers.click();
  assert.match(slots(editPanel)[0].title,/Botas/);
  assert.match(slots(editPanel)[1].title,/Cutelo Negro/);
  assert.equal(slots(editPanel)[5].title,undefined);

  ally(0).handlers.click();
  [result] = search(quick,5,'gume');
  result.handlers.click();
  assert.match(slots(quick)[5].title,/Gume.*manual/);
  ctx.quickRender(prep,{...renekton,preparation:true}, {});
  assert.equal(slots(prep),undefined);
  assert.match(prep.querySelectorAll('textarea').find(node=>node.readOnly).value,/6\. Gume do Infinito \(manual\)/,'Copiar para IA conserva o plano do TAB');
  ctx.quickRender(saved,{id:58,name:'Renekton',role:'TOP',mode:'RIFT',self:true,session:'draft-fixture'}, {});
  assert.match(slots(saved)[5].title,/Gume.*manual/,'Mesmo plano no Draft');
  const tabSlots = () => $('tab-build').querySelectorAll('div').filter(el=>el.cls === 'd07-item-slots');
  assert.equal(tabSlots().length,1);
  assert.match(tabSlots()[0].children[5].title,/Gume/);
  assert.match(text($('tab-build')),/não tem ordem de compra validada/);
  ally(1).handlers.click();
  [result] = search(quick,5,'alvorada'); result.handlers.click();
  ally(0).handlers.click();
  assert.match(slots(quick)[5].title,/Gume/,'Rascunho de aliado não sobrescreve o jogador local');
  ally(1).handlers.click();
  assert.match(slots(quick)[5].title,/Alvorada/,'Rascunho do mesmo aliado na mesma sessão');
  const multiRole = {id:59,name:'Yone',mode:'RIFT',self:true,session:'roles'};
  ctx.quickRender(editPanel,{...multiRole,role:'JUNGLE'},{});
  [result] = search(editPanel,5,'gume'); result.handlers.click();
  ctx.quickRender(editPanel,{...multiRole,role:'MID'},{});
  assert.equal(slots(editPanel)[5].title,undefined,'Outra função tem plano próprio');
  ctx.quickRender(prep,{...multiRole,role:'JUNGLE',preparation:true},{});
  assert.match(prep.querySelectorAll('textarea').find(node=>node.readOnly).value,/6\. Gume do Infinito \(manual\)/);
  const variants = () => prep.querySelectorAll('div').find(node => node.cls === 'preparation-variant-options').children;
  assert.equal(prep.querySelectorAll('select').filter(node=>node.attrs['aria-label'] !== 'Objetivo da consulta para IA').length,0,'Campeões não usa dropdown para variantes');
  assert.deepEqual(variants().map(choice => choice.attrs['aria-pressed']),['true','false']);
  variants()[1].handlers.click();
  assert.match(variants()[1].attrs['aria-label'],/Alternativa selva.*Conquistador.*Inspiração/);
  assert.match(variants()[0].attrs['aria-label'],/Determinação/);
  assert.match(variants()[1].title,/Descrição local da runa/);
  assert.equal(variants()[1].children[0].src,'/assets/game/perk/8010.png');
  assert.equal(variants()[1].children[1].textContent,'Alternativa selva');
  assert.match(text(prep),/Inspiração.*Runa 5007/);
  assert.equal(variants()[1].attrs['aria-pressed'],'true');
  assert.equal(slots(prep),undefined);
  assert.match(prep.querySelectorAll('textarea').find(node=>node.readOnly).value,/6\. (?:Sem recomendação|Sem revisão)/,'Variantes têm edições independentes');
  ctx.quickRender(prep,{...multiRole,role:'MID',preparation:true},{});
  ctx.quickRender(prep,{...multiRole,role:'JUNGLE',preparation:true},{});
  assert.equal(variants()[1].attrs['aria-pressed'],'true','A variante é lembrada na consulta');
  variants()[0].handlers.click();
  assert.match(prep.querySelectorAll('textarea').find(node=>node.readOnly).value,/6\. Gume do Infinito \(manual\)/);

  const noBuild = {id:62,name:'Campeão sem build',mode:'RIFT',role:'SUPPORT',self:true,preparation:true,session:'prep-sem-build'};
  ctx.quickRender(saved,{...noBuild,role:'',self:false,preparation:false,session:'aliado-sem-funcao'}, {});
  assert.match(text(saved),/Função não confirmada.*Escolha uma função para montar o plano manual/);
  const manualRole = saved.querySelector('select');
  manualRole.value = 'SUPPORT'; manualRole.handlers.change();
  assert.match(text(saved),/Suporte · função consultada, sem confirmação/);
  assert.equal(slots(saved).length,6);
  ctx.quickRender(editPanel,{...noBuild,preparation:false},{});
  assert(slots(editPanel).every(slot => slot.dataset.origin === 'empty'));
  [result] = search(editPanel,5,'gume'); result.handlers.click();
  ctx.quickRender(prep,noBuild,{});
  assert.equal(slots(prep),undefined);
  assert.match(prep.querySelectorAll('textarea').find(node=>node.readOnly).value,/6\. Gume do Infinito \(manual\)/);
  const manualOnly = ctx.build({champion_id:62,role:'SUPPORT',items_available:true,items:[]},null,null,false,'RIFT');
  assert.equal(manualOnly.name,'Plano manual');
  assert.equal(manualOnly.planned[5].id,3031);
  assert.equal(manualOnly.target,undefined);
  assert.doesNotMatch(prep.querySelectorAll('textarea').find(node=>node.readOnly).value,/Gume.*editorial/);

  ctx.quickRender(editPanel,{...renekton,demo:true,session:'prep-demo'}, {});
  [result] = search(editPanel,5,'alvorada'); result.handlers.click();
  state.app.mode = 'demo'; ctx.d07DemoPlanScene = 'matchup'; ctx.tab();
  assert.match(tabSlots()[0].children[5].title,/Alvorada/);
  state.app.mode = 'live'; ctx.tab();
  assert.match(tabSlots()[0].children[5].title,/Gume/);
  assert.equal(JSON.stringify(localFixture.builds),fixtureBefore,'O editor não altera o catálogo');
  assert.equal(requests.length,3,'A pesquisa e a edição não solicitam novos dados');

  state.editorial_build_revision = 'sem-metadados';
  ctx.tab();
  const pending = ctx.loading();
  requests[3].resolve({editorial:{...localFixture, revision:'sem-metadados',item_details:{}}});
  await pending;
  ctx.quickRender(editPanel,{...renekton,session:'sem-metadados'}, {});
  slots(editPanel)[4].handlers.click();
  assert.equal(editPanel.querySelector('input'),undefined);
  assert.match(text(editPanel),/Metadados locais de equipamentos indisponíveis/);
  assert.match(slots(editPanel)[1].title,/Cutelo/,'A curadoria permanece sem os metadados do editor');
  console.log('PASS D08.5.3: seis posições, busca, botas, duplicatas, edição, pares, restauração, sincronização e isolamento');
  state.editorial_build_revision = 'complementos-fixture';
  ctx.tab();
  const withComplements = ctx.loading();
  const entry = (item_id, incompatible_item_ids = []) => ({item_id,situation:'Situação sintética',
    condition:'Condição da fixture',rationale:'Justificativa da fixture',
    source:{name:'Fonte de teste',ref:'fixture'},review:{status:'approved',revision:'r1'},incompatible_item_ids});
  requests[4].resolve({editorial:{...localFixture, revision:'complementos-fixture',
    flexible_builds:{'principal-0':[entry(3031),entry(3026,[6333])]}}});
  await withComplements;
  ctx.quickRender(prep,{id:58,name:'Renekton',role:'TOP',mode:'RIFT',self:true,preparation:true,session:'complementos'}, {});
  const actionFor = (node,label) => node.querySelectorAll('button').find(el=>el.attrs['aria-label'] === label);
  assert.match(text(prep),/Situacionais/);
  assert.doesNotMatch(text(prep),/Situação sintética/);
  assert.doesNotMatch(text(prep),/Justificativa da fixture/);
  actionFor(prep,'Consultar Gume do Infinito · Vaga situacional · Situação sintética').handlers.click();
  assert.match(text(prep),/Justificativa da fixture.*Condição da fixture.*75 de Dano de Ataque/);
  assert.equal(slots(prep),undefined);

  const directory = 'offline-data/build-patches/';
  const readJson = path => JSON.parse(fs.readFileSync(path,'utf8'));
  const active = readJson(directory + readJson(directory + 'current.json').file);
  const details = readJson(directory + 'item-details-26.22.json').items;
  const pilot = readJson(directory + 'flexible-builds.json');
  const realBuild = id => active.package.builds.find(build => build.id === id);
  const ids = ['camille_top_principal','jinx_critico','leona_support_principal','karma_support_v06_1'];
  const flexible_builds = Object.fromEntries(pilot.builds.filter(row => ids.includes(row.build_id)).map(row => {
    const {base_items, reserved_slots, approved_pairs} = row.plan_review;
    return [row.build_id,{items:row.complements,base_item_ids:[...base_items.boots,...base_items.core,...base_items.complement],
      reserved_slots,approved_pairs}];
  }));
  state.editorial_build_revision = 'p14-1';
  ctx.tab();
  const liveCatalog = ctx.loading();
  const reviewedCatalog = {...localFixture, revision:'p14-1', builds:ids.map(realBuild), flexible_builds,
    item_names:Object.fromEntries(active.items.map(item => [item.id,item.name])),
    item_details:Object.fromEntries(details.map(item => [item.id,item]))};
  requests[5].resolve({editorial:reviewedCatalog});
  await liveCatalog;
  const prepSubject = (id, name, role) => ({id,name,role,mode:'RIFT',self:true,preparation:true,session:'p14-prep'});
  const camille = prepSubject(164,'Camille','TOP');
  const leona = prepSubject(89,'Leona','SUPPORT');
  const itemName = id => active.items.find(item=>item.id===id).name;
  function checkConsultation(node, buildId) {
    const entries = flexible_builds[buildId].items;
    const choices = node.querySelectorAll('div').find(el=>el.cls==='d085-flexible-choices').children;
    const visual = choices[0].dataset.kind === 'addition';
    assert.equal(choices.length,2,'Opções aparecem assim que a ficha abre');
    assert.match(text(node),visual ? /Abertura.*Ordem de compra.*Situacionais/ :
      /Núcleo principal.*Botas.*Complemento editorial.*Complementos situacionais/);
    assert.doesNotMatch(text(node),/Adicionar ao plano|Escolher item a retirar/);
    const detail = node.querySelectorAll('div').find(el=>el.cls==='d085-flexible-detail');
    assert.equal(detail.hidden,true);
    const plan = slots(node);
    const copied = node.querySelectorAll('textarea').find(node=>node.readOnly).value;
    choices.forEach((choice,index) => {
      const entry = entries[index];
      assert.match(choice.attrs['aria-label'],new RegExp(itemName(entry.item_id)));
      assert(choice.attrs['aria-label'].includes(entry.situation));
      assert.equal(text(choice).trim(),'','A fileira contém apenas o ícone');
      assert.equal(choice.children.length,1);
      assert.equal(choice.children[0].src,`/assets/game/item/${entry.item_id}.png`);
      assert.equal(choice.children[0].fallback,'—');
      choice.handlers.click();
      assert.equal(detail.hidden,false);
      assert.equal(choice.attrs['aria-pressed'],'true');
      assert.equal(choices[1-index].attrs['aria-pressed'],'false');
      assert.equal(detail.children[0].text,itemName(entry.item_id));
      assert(text(detail).includes(entry.condition));
      assert(text(detail).includes(entry.rationale));
      assert(!text(detail).includes(entries[1-index].rationale));
      assert.equal(slots(node),plan,'Consultar não renderiza nem edita o plano');
      assert.equal(node.querySelectorAll('textarea').find(node=>node.readOnly).value,copied,'Consulta não muda a exportação');
      assert.equal(node.querySelectorAll('div').find(el=>el.cls==='d085-flexible-choices').children[index],choice);
    });
    if (buildId.startsWith('leona')) {
      assert.deepEqual(choices.map(choice=>choice.children[0].src),[
        '/assets/game/item/2504.png','/assets/game/item/2524.png']);
      assert.match(text(node),visual ? /disputam a vaga livre/ : /disputam a mesma vaga situacional/);
      assert.match(copied,/6\. Item de missão do Suporte \(vaga reservada\)/);
      if (plan) {
        assert.equal(plan[5].tag,'span');
        assert.match(plan[5].title,/Item de missão do Suporte/);
      }
      assert.match(text(detail),visual ? /Disputa a vaga livre da base com Rookern Lamúrico/ :
        /Alternativas para a mesma vaga.*Rookern Lamúrico/);
    } else {
      assert.match(text(node),/Pares revisados.*Anjo Guardião \+ Serrespada Quimiopunk.*Entrada com cobertura/);
      if (plan) assert.equal(plan[5].title,undefined);
    }
    if (plan) assert.equal(plan[4].title,undefined);
    return detail;
  }
  for (const [subject,buildId] of [[camille,ids[0]],[leona,ids[2]]]) {
    ctx.quickRender(prep,subject,{});
    checkConsultation(prep,buildId);
    assert.equal(slots(prep),undefined);
    assert.equal(vm.runInContext(`publishedPreparationBuild(${subject.id},"RIFT","${subject.role}",false)`,ctx),null,
      'Consulta em Campeões não publica o plano');
    assert.equal(ctx.build({champion_id:subject.id,role:subject.role},null,null,false,'RIFT')?.target,undefined,
      'D93 prévia completa sem publicar ou inventar próximo item real');
    ctx.quickRender(saved,{...subject,preparation:false,session:'p14-draft'}, {});
    checkConsultation(saved,buildId);

    Object.assign(players.ally[0],{champion_id:subject.id,champion:subject.name,role:subject.role,observed_role:subject.role});
    state.app.match_session = 'consulta-' + subject.id;
    ctx.tab();
    ally(0).handlers.click();
    assert.match(text(quick),/Inventário observado/);
    const detail = checkConsultation(quick,buildId);
    const selectedItem = detail.children[0].text;
    ctx.tab();
    assert.equal(quick.querySelectorAll('div').find(el=>el.cls==='d085-flexible-detail'),detail);
    assert.equal(detail.children[0].text,selectedItem,'O detalhe permanece na atualização do TAB');
  }

  ctx.quickRender(editPanel,{...camille,preparation:false},{});
  [result] = search(editPanel,4,'anjo guardiao');
  result.handlers.click();
  const manualSlot = slots(editPanel)[4];
  assert.equal(manualSlot.dataset.origin,'manual');
  ctx.quickRender(prep,camille,{});
  assert.match(prep.querySelectorAll('textarea').find(node=>node.readOnly).value,/5\. Anjo Guardião \(manual\)/);
  actionFor(prep,'Consultar Anjo Guardião · Vaga situacional · Entrada com cobertura').handlers.click();
  ctx.quickRender(editPanel,{...camille,preparation:false},{});
  assert.equal(slots(editPanel)[4],manualSlot,'Consultar não muda a escolha manual');
  button(editPanel,'Desfazer última alteração').handlers.click();
  assert.equal(slots(editPanel)[4].title,undefined);
  ctx.quickRender(prep,prepSubject(43,'Karma','SUPPORT'),{});
  assert.equal(prep.querySelectorAll('div').some(el=>el.cls==='d085-flexible-choices'),false);
  console.log('PASS consulta P14.1: Camille e Leona em Campeões, Draft e TAB, sem editar o plano');

  const comparisonCatalog = readJson(directory + 'purchase-comparisons.json');
  const comparisonId = 'leona_support_principal';
  const comparison = comparisonCatalog.builds[comparisonId];
  state.editorial_build_revision = 'd0857';
  ctx.tab();
  const comparisonLoading = ctx.loading();
  requests[6].resolve({editorial:{...reviewedCatalog, revision:'d0857',
    builds:[...reviewedCatalog.builds,realBuild('leona_support_alt'),realBuild('leona_support_v052_3')],
    purchase_comparisons:comparisonCatalog.builds}});
  await comparisonLoading;
  ctx.quickRender(prep,leona,{});
  const itemButtons = () => prep.querySelectorAll('button').filter(el=>el.cls==='d085-flexible-choice');
  let buttons = itemButtons();
  const variantPanel = () => prep.querySelectorAll('div').find(el=>el.cls==='d085-variant-panel');
  // Legacy final-slot contracts now inspect the selected model, not a removed duplicate DOM row.
  let lastSelection, lastVersion, lastPreview;
  const preview = () => {
    const view=ctx.cardSelection(prep), selection=view.aiPreparation?.slots || [];
    const version=view.subject.assetVersion || view.championCard?.asset_version || '';
    const selectionKey=JSON.stringify([view.cardKey,Array.from(selection)]);
    if(selectionKey!==lastSelection || version!==lastVersion) {
      lastSelection=selectionKey;lastVersion=version;
      lastPreview={children:[1,2,3,0,4,5].map(index=>{
        const cell=element('span'),id=selection[index];
        if(id) { const img=element('img');img.src=version ? `/assets/game/champion-card/item/${id}?v=${version}` : `/assets/game/item/${id}.png`;cell.append(img); }
        return cell;
      })};
    }
    return lastPreview;
  };
  const assertPreview = (ids,mission=null) => {
    const actual=Array.from(ctx.cardSelection(prep).aiPreparation.slots);
    assert.deepEqual(actual,[...ids,mission]);
    assert.equal(prep.querySelectorAll('div').filter(el=>el.cls==='d085-variant-preview-list').length,0);
  };
  const runes = () => variantPanel().querySelectorAll('div').filter(el=>el.cls.split(' ').includes('d085-quick-rune-icons'))
    .flatMap(el=>el.querySelectorAll('img').map(icon=>icon.src));
  assertPreview([3047,3190,3109,3075,2504]);
  assert.deepEqual(runes(),realBuild(comparisonId).runes.map(id=>`/assets/game/perk/${id}.png`));
  assert.doesNotMatch(text(variantPanel()),/Build completa|Fechamento \/ Complemento/);
  assert(prep.querySelectorAll('details').some(el=>el.text==='Ver contexto completo' && !el.open));
  ctx.quickRender(saved,{...leona,preparation:false,session:'d0858-draft'}, {});
  checkConsultation(saved,comparisonId);
  ctx.tab(); ally(0).handlers.click(); checkConsultation(quick,comparisonId);
  [result] = search(saved,4,'bandocanos'); result.handlers.click();
  const savedSlots=slots(saved);
  ctx.quickRender(prep,leona,{});
  buttons=itemButtons();
  const detail=prep.querySelectorAll('div').find(el=>el.cls==='d085-flexible-detail');
  const preservedPlan=ctx.savedBuild(prep);
  for(const button of buttons) {
    button.handlers.click();assert.equal(detail.hidden,false);
    assert.equal(ctx.savedBuild(prep),preservedPlan,'Consulta preserva o plano de sessão');
  }
  const variantButtons=()=>prep.querySelectorAll('div').find(el=>el.cls==='preparation-variant-options').children;
  for(const index of [1,2,0]) {variantButtons()[index].handlers.click();assert.equal(slots(prep),undefined);}
  state.editorial_build_revision='d08510-fixture';ctx.tab();
  const missionLoading=ctx.loading();
  requests[7].resolve({editorial:{...reviewedCatalog, revision:'d08510-fixture',
    purchase_comparisons:{[comparisonId]:{...comparison,support_item_id:3869,
      combinations:comparison.combinations.filter(row=>!row.replacements.includes(3111))}}}});
  await missionLoading;ctx.quickRender(prep,leona,{});
  assertPreview([3047,3190,3109,3075,2504],3869);
  itemButtons().find(el=>el.dataset.kind==='swap' && el.children[0].src.endsWith('/2504.png')).handlers.click();
  assertPreview([3047,3190,3109,2504,2524],3869);
  const previousSlots=Array.from(ctx.cardSelection(prep).aiPreparation.slots);
  itemButtons().find(el=>el.dataset.kind==='swap' && el.children[0].src.endsWith('/3111.png')).handlers.click();
  assert.deepEqual(Array.from(ctx.cardSelection(prep).aiPreparation.slots),previousSlots);
  assert.match(text(variantPanel().querySelectorAll('div').find(el=>el.cls==='d085-flexible-detail')),
    /Sem combinação revisada.*prévia foi mantida/);
  console.log('PASS D08.5.10: seis posições, combinações compatíveis, missão documentada ou pendente, variantes e plano preservado');

  const p15 = readJson(directory + 'champion-cards-p15.json');
  const jinxId = 222;
  const jinxRows = active.package.builds.filter(build=>build.champion_id===jinxId);
  const leonaRows = active.package.builds.filter(build=>build.champion_id===89);
  const corrected = realBuild('alistar_support_v06_2');
  const evolved = realBuild(p15.pending.boots_3172[0]);
  const championCard = id => ({...p15.champions[id], id, patch:p15.patch, rune_names:p15.rune_names,
    purchase_item_names:p15.purchase_item_names, stats:{}});
  state.editorial_build_revision = 'd08511';
  ctx.tab();
  const p15Loading = ctx.loading();
  requests[8].resolve({editorial:{...reviewedCatalog, revision:'d08511', guidance:localFixture.guidance,
    builds:[...reviewedCatalog.builds.filter(build=>![89,jinxId].includes(build.champion_id)), ...leonaRows, ...jinxRows,
      corrected, evolved, realBuild('anivia_mid_v07_1'), realBuild('anivia_mid_v07_3'), realBuild('sion_top_v06_2'),
      ...active.package.builds.filter(build=>build.champion_id===420 && build.role==='TOP'),
      ...active.package.builds.filter(build=>build.champion_id===202 && build.role==='ADC' || build.champion_id===64 && build.role==='JUNGLE'),
      ...active.package.builds.filter(build=>build.champion_id===164 && build.role==='TOP' && build.id!=='camille_top_principal')],
    purchase_comparisons:comparisonCatalog.builds}});
  await p15Loading;
  ctx.quickRender(prep,{...leona,championCard:championCard(89)},{});
  assertPreview([3047,3190,3109,3075,2504],3869);
  itemButtons().find(el=>el.dataset.kind==='swap' && el.children[0].src.endsWith('/2504.png')).handlers.click();
  assertPreview([3047,3190,3109,2504,2524],3869);
  assert.match(text(prep),/Ordem editorial da função/);
  assert.equal(prep.querySelectorAll('table').length,1);
  const skills = () => prep.querySelectorAll('button').filter(el=>el.cls==='d085-card-skill');
  assert.equal(skills().length,5);
  assert.match(skills()[2].attrs['aria-label'],/^W · Eclipse$/);
  assert.equal(skills()[2].children[0].src,'/assets/game/champion-card/89/skill/W');
  skills()[2].handlers.click();
  assert.equal(skills()[2].attrs['aria-pressed'],'true');
  assert.equal(prep.querySelectorAll('td').filter(el=>el.dataset.active==='true' && el.text==='W').length,5);
  assert.equal(prep.querySelector('thead').querySelectorAll('th').length,19);
  const skin = prep.querySelectorAll('button').find(el=>el.cls==='d085-card-skin' && el.attrs['aria-label']==='Leona Valquíria');
  skin.handlers.click();
  const art = prep.querySelectorAll('div').find(el=>el.cls==='d085-card-art-image').children[0];
  assert.equal(art.src,'/assets/game/champion-card/89/skin/1/splash');
  art.handlers.error();
  assert.equal(art.hidden,true);
  assert.equal(skin.attrs['aria-pressed'],'true');
  assert.match(text(prep),/Confrontos Difíceis.*Aguardando sincronização do patch.*Confrontos Favoráveis.*Aguardando sincronização do patch.*Melhores Sinergias.*Aguardando sincronização do patch/);
  variantButtons()[1].handlers.click();
  assertPreview([3047,3190,3109,3075,2504],3869);
  assert.match(text(prep),/Ver alternativas de combinação/);
  const bandocanos = itemButtons().find(el=>el.dataset.kind==='addition' && el.children[0].src.endsWith('/2524.png'));
  bandocanos.handlers.click();
  assertPreview([3047,3190,3109,3075,2524],3869);
  assert.match(text(prep),/Ordem editorial da função/);
  variantButtons()[2].handlers.click();
  assertPreview([3047,3190,3109,2524,2504],3876);
  assert.match(text(prep),/Ordem editorial da função/);

  const jinx = prepSubject(jinxId,'Jinx','ADC');
  ctx.quickRender(prep,{...jinx,championCard:championCard(jinxId)},{});
  assert.equal(skills().length,5);
  assert.match(text(prep),/Ordem editorial da variante/);
  assert(preview().children.every(el=>el.children[0]?.src),'Jinx tem uma prévia documental de seis itens');
  assert.deepEqual(runes(),jinxRows[0].runes.map(id=>`/assets/game/perk/${id}.png`));
  variantButtons()[1].handlers.click();
  assert.deepEqual(runes(),jinxRows[1].runes.map(id=>`/assets/game/perk/${id}.png`));
  assert.equal(prep.querySelectorAll('table').length,1);
  assert.match(text(prep),/Ordem editorial da função/);
  assert.equal(preview().children.length,6);
  assert.equal(slots(prep),undefined);

  ctx.quickRender(prep,{...prepSubject(corrected.champion_id,'Alistar',corrected.role),championCard:championCard(corrected.champion_id)},{});
  assertPreview([3047,3190,3050,2524,3109],3869);
  assert(!itemButtons().some(el=>el.children[0].src.endsWith(`/${corrected.items.boots[0]}.png`)));
  assert.match(text(prep),/Missão de Suporte.*Oposição Celestial/);
  ctx.quickRender(prep,{...prepSubject(evolved.champion_id,'Evolução',evolved.role),championCard:championCard(evolved.champion_id)},{});
  assert.equal(preview().children[3].children[0].src,'/assets/game/item/3172.png');
  assert.match(text(prep),/Evolução pela missão do Meio/);
  assert.equal(slots(prep),undefined);
  console.log('PASS D08.5.11: Leona, Jinx, habilidades, variantes, seis itens, botas, estatísticas vazias e fallback de arte');

  const versioned = id => ({...championCard(id),asset_version:p15.asset_version});
  const cached = route => `/assets/game/champion-card/${route}?v=${p15.asset_version}`;
  ctx.quickRender(prep,{...leona,session:'warm-leona',championCard:versioned(89)},{});
  variantButtons()[0].handlers.click();
  const heroImage = () => prep.querySelectorAll('div').find(el=>el.cls==='d085-card-art-image').children[0];
  assert.equal(heroImage().src,cached('89/skin/0/splash'));
  const loadingThumb = prep.querySelectorAll('button').find(el=>el.cls==='d085-card-skin').children[1];
  assert.equal(loadingThumb.loading,'lazy');
  assert.equal(preview().children[5].children[0].src,cached('item/3869'));
  assert.equal(skills()[2].children[0].src,cached('89/skill/W'));
  assert(runes().every(url=>url.startsWith('/assets/game/champion-card/perk/')));
  prep.querySelectorAll('button').find(el=>el.cls==='d085-card-skin' && /Valquíria/.test(el.title)).handlers.click();
  const selectedArt = heroImage();
  assert.equal(selectedArt.src,cached('89/skin/1/splash'));
  selectedArt.handlers.error();
  assert.equal(selectedArt.src,cached('89/skin/1/splash'));
  assert.equal(selectedArt.hidden,true);
  ctx.document = {querySelectorAll:()=>[selectedArt]};
  ctx.retryCardImages({recent:[['89/skill/W',1]]});
  assert.equal(selectedArt.hidden,true);
  ctx.retryCardImages({recent:[['89/skin/1/splash',2]]});
  assert.equal(selectedArt.src,cached('89/skin/1/splash'));
  selectedArt.handlers.load();
  const previousRunes = runes();
  variantButtons()[1].handlers.click();
  assert.equal(preview().children[5].children[0].src,cached('item/3869'));
  assert.notDeepEqual(runes(),previousRunes);
  ctx.quickRender(prep,{...jinx,session:'warm-jinx',championCard:versioned(jinxId)},{});
  assert(skills().every(skill=>skill.children[0].src.startsWith('/assets/game/champion-card/222/')));
  console.log('PASS D08.5.12: URLs versionadas, recursos reaproveitados entre variantes, splash sob demanda e repetição por disponibilidade');
  ctx.quickRender(prep,{...prepSubject(34,'Anivia','MID'),championCard:versioned(34)},{});
  const comboIndex = p15.champions[34].variants.anivia_mid_v07_1.combinations.findIndex(combo=>combo.evolutions?.length);
  prep.querySelectorAll('details').find(el=>el.text==='Ver alternativas de combinação').querySelectorAll('button')[comboIndex].handlers.click();
  const evolution = prep.querySelectorAll('img').find(el=>el.src===cached('item/3040'));
  assert(evolution,'Mostra o ícone da evolução condicional');
  assert.match(text(prep),/Abraço de Seraph.*acúmulos/);
  variantButtons()[1].handlers.click();
  assert.match(text(prep),/Ordem padrão calculada pela função/);
  assert.equal(prep.querySelectorAll('table').length,1);
  assert(!prep.querySelectorAll('img').some(el=>el.src===cached('item/3040')));
  console.log('PASS D08.5.13: combinações P15.1, bota e missão corrigidas, escopo da tabela e imagens de evolução');

  const subject = {...leona, session:'first-open', assetVersion:p15.asset_version};
  ctx.quickRender(prep,subject,{});
  const shellNodes = prep.children.slice();
  const beforeRunes = runes();
  const focusedVariant = variantButtons()[0];
  focusedVariant.focus();
  const portrait = prep.querySelectorAll('span').find(el=>el.cls==='d085-card-portrait-slot').children[0];
  prep.scrollTop = 140;
  ctx.quickRender(prep,{...subject,championCard:versioned(89)},{});
  assert.deepEqual(prep.children,shellNodes,'Resposta local não substitui os blocos da ficha');
  assert.equal(variantButtons()[0],focusedVariant);
  assert.equal(focusedVariant.focused,true);
  assert.equal(prep.scrollTop,140);
  assert.deepEqual(runes(),beforeRunes);
  assert.equal(prep.querySelectorAll('span').find(el=>el.cls==='d085-card-portrait-slot').children[0],portrait);

  const skinButtons = () => prep.querySelectorAll('button').filter(el=>el.cls==='d085-card-skin');
  const thumb = skinButtons()[1].children[1];
  thumb.handlers.error();
  assert.equal(thumb.hidden,true);
  assert.equal(thumb.src,cached('89/skin/1/splash'),'A miniatura usa a arte inteira');
  assert.equal(skinButtons()[1].children[0].text,'—');
  skinButtons()[1].handlers.click();
  const slow = heroImage();
  skinButtons()[2].handlers.click();
  const currentArt = heroImage();
  slow.handlers.load();
  assert.equal(heroImage(),currentArt);
  assert.equal(currentArt.hidden,true);
  currentArt.handlers.load();
  assert.equal(currentArt.hidden,false);
  const enlarge = prep.querySelectorAll('button').find(el=>el.cls==='d085-card-art-button');
  enlarge.handlers.click();
  const dialog = prep.querySelector('dialog');
  assert.equal(dialog.open,true);
  assert.equal(dialog.querySelector('img'),currentArt,'O diálogo move a mesma imagem');
  assert.equal(heroImage(),undefined);
  dialog.querySelector('button').handlers.click();
  assert.equal(dialog.open,false);
  assert.equal(heroImage(),currentArt);
  assert.equal(enlarge.focused,true);
  enlarge.handlers.click();
  let escaped = false;
  dialog.handlers.cancel({preventDefault(){escaped = true;}});
  assert.equal(dialog.open,false);
  assert.equal(escaped,true);
  assert.equal(heroImage(),currentArt);

  ctx.quickRender(prep,{...jinx,assetVersion:p15.asset_version,championCard:versioned(jinxId)},{});
  assert.equal(prep.children[0],shellNodes[0],'Troca de campeão mantém o cabeçalho');
  slow.handlers.load();
  assert(heroImage().src.includes('/222/'));
  assert.equal(prep.scrollTop,140);
  let visibility;
  ctx.IntersectionObserver = class {
    constructor(callback, options) {
      Object.assign(this,{callback,options,observed:new Set()});
      visibility = this;
    }
    observe(target) { this.observed.add(target); }
    unobserve(target) { this.observed.delete(target); }
    disconnect() { this.disconnected = true; }
  };
  ctx.quickRender(prep,{...subject,championCard:versioned(89)},{});
  const observer = visibility;
  const [onscreen,offscreen] = skinButtons();
  assert.equal(observer.options,undefined,'Miniaturas priorizadas pela janela visível');
  assert.equal(onscreen.querySelector('img'),undefined);
  observer.callback([{target:onscreen,isIntersecting:true},{target:offscreen,isIntersecting:false}]);
  assert.equal(onscreen.querySelector('img').src,cached('89/skin/0/splash'));
  assert.equal(offscreen.querySelector('img'),undefined);
  observer.callback([{target:onscreen,isIntersecting:true}]);
  assert.equal(onscreen.querySelectorAll('img').length,1);
  ctx.quickRender(prep,{...jinx,assetVersion:p15.asset_version,championCard:versioned(jinxId)},{});
  assert.equal(observer.disconnected,true);
  observer.callback([{target:offscreen,isIntersecting:true}]);
  assert.equal(offscreen.querySelector('img'),undefined);
  assert.match(css,/\.d085-skin-viewport>img\{[^}]*object-fit:contain/);
  console.log('PASS D08.5.14: primeira leitura estável, foco, miniatura neutra, respostas tardias e diálogo sem recarregar arte');

  ctx.quickRender(prep,{...subject,championCard:versioned(89)},{});
  variantButtons()[0].handlers.click();
  const purchase = () => prep.querySelectorAll('div').find(el=>el.cls==='d085-purchase');
  const quickOrder = () => prep.querySelectorAll('section').find(el=>el.cls==='d085-card-order');
  const quickSteps = () => quickOrder().querySelectorAll('ol');
  const orderIcons = list => list.querySelectorAll('img').map(el=>el.src);
  const assertOrder = (...expected) => {
    const actual = orderIcons(quickSteps()[0]);
    assert.deepEqual(actual.slice(0,expected.length),icons(...expected),'Preservar etapas documentadas');
    const final = preview().children.map(cell=>cell.children[0]?.src).filter(Boolean);
    assert.equal(actual.length,6,'A sequência mostra os seis itens');
    assert.equal(new Set(actual).size,actual.length,'Sem itens duplicados');
    assert.deepEqual(actual.slice().sort(),final.slice().sort(),'Sequência acompanha a prévia final');
  };
  const icons = (...ids) => ids.map(id=>cached(`item/${id}`));
  const hasItem = id => purchase().querySelectorAll('img').some(el=>el.src===cached(`item/${id}`));
  const copiesBefore = ctx.savedBuild(prep);
  assert.match(text(purchase()),/Sugestão editorial.*Abertura.*Atlas Mundial.*Poção de Vida/);
  assert.match(text(purchase()),/Roteiro da combinação selecionada.*Primeiro retorno/);
  assert([3067,1029,1033,3867,3869].every(hasItem));
  assert.match(text(purchase()),/Missão de Suporte · escolha separada.*primeira abertura do menu/);
  assertOrder(3190,3047,3109,3075,2504);
  assert.match(text(purchase()),/Colete Espinhoso/);
  const changed = p15.champions[89].variants.leona_support_principal.combinations
    .findIndex(combo=>combo.slots[0]===3111 && combo.slots[3]===2504);
  prep.querySelectorAll('details').find(el=>el.text==='Ver alternativas de combinação').querySelectorAll('button')[changed].handlers.click();
  assert(hasItem(3111));
  assertOrder(3190,3109,2504,2524);
  assert.doesNotMatch(text(purchase()),/Colete Espinhoso/);
  assert.equal(ctx.savedBuild(prep),copiesBefore,'Consulta preserva o plano de sessão');
  const baseOnly = versioned(89);
  const variant = baseOnly.variants.leona_support_principal;
  baseOnly.variants = {...baseOnly.variants,leona_support_principal:{...variant,purchase:{...variant.purchase,deviations:[]}}};
  ctx.quickRender(prep,{...subject,championCard:baseOnly},{});
  assert.match(text(purchase()),/Roteiro da base/);
  assertOrder(3190,3047,3109);

  ctx.quickRender(prep,{...jinx,assetVersion:p15.asset_version,championCard:versioned(jinxId)},{});
  variantButtons()[0].handlers.click();
  assert([1055,2003,1037,1036].every(hasItem));
  assert.match(text(purchase()),/preferencial sob condição · Hexótica/);
  assert.deepEqual(quickSteps()[0].children.filter(step=>!step.dataset.boot).map(step=>step.querySelector('img').src),
    icons(2523,3085,3031,3033,6672));
  ctx.quickRender(prep,{...prepSubject(14,'Sion','TOP'),assetVersion:p15.asset_version,championCard:versioned(14)},{});
  assert.match(text(purchase()),/Abertura condicional.*Roteiro indisponível/);
  assert.equal(purchase().querySelector('ol'),undefined);

  const illaoi = prepSubject(420,'Illaoi','TOP');
  ctx.quickRender(prep,{...illaoi,assetVersion:p15.asset_version,championCard:versioned(420)},{});
  const backdrop = prep.querySelectorAll('div').find(el=>el.cls==='d085-card-art');
  assert.equal(backdrop.parent.cls,'d085-card-surface');
  assert(backdrop.parent.children.some(el=>el.cls==='d085-quick-card'));
  const beforeSkin = heroImage();
  skinButtons()[1].handlers.click();
  const chosenSkin = heroImage();
  beforeSkin.handlers.load();
  chosenSkin.handlers.error();
  assert.equal(heroImage(),chosenSkin);
  assert(chosenSkin.src.includes('/420/skin/'));
  assert.equal(chosenSkin.hidden,true);
  const artButton = prep.querySelectorAll('button').find(el=>el.cls==='d085-card-art-button');
  assert.equal(artButton.parent.parent.cls,'d085-skin-gallery');
  assert.match(css,/\.d085-card-art-image>img\{[^}]*height:auto;object-fit:contain/);
  console.log('PASS D08.5.15: fundo Illaoi, estilo estreito e roteiros Leona/Jinx/Sion por escolha exata');

  variantButtons()[0].handlers.click();
  const routeDetails = prep.querySelectorAll('details').find(el=>el.text==='Detalhes do roteiro e primeiro retorno');
  assert.equal(Boolean(routeDetails.open),false);
  assert.match(text(quickOrder()),/Abertura.*Ordem de compra.*Roteiro da base/);
  assertOrder(3071,3047,6662,3053);
  assert.equal(quickSteps().length,1);
  assert.deepEqual(preview().children.slice(0,4).map(el=>el.children[0].src),icons(3071,6662,3053,3047));
  assert.match(quickSteps()[0].children[1].querySelector('button').title,/Evoluir após Cutelo Negro/);
  quickSteps()[0].children[1].querySelector('button').handlers.click();
  assert.match(text(quickOrder()),/ataques repetidos/);
  assert.equal(button(quickOrder(),'Antecipar bota'),undefined);
  assert.equal(button(quickOrder(),'Bota após o primeiro item'),undefined);
  assertOrder(3071,3047,6662,3053);
  assert.equal(quickSteps()[0].children[0].dataset.bootFirst,undefined);
  variantButtons()[1].handlers.click();
  assertOrder(3071,3008,6662,3065);
  assert.doesNotMatch(text(quickOrder()),/Galvanizadas/);
  assert.equal(quickSteps()[0].children[0].dataset.bootFirst,undefined);

  ctx.quickRender(prep,{...subject,championCard:versioned(89)},{});
  variantButtons()[0].handlers.click();
  assertOrder(3190,3047,3109,3075,2504);
  prep.querySelectorAll('details').find(el=>el.text==='Ver alternativas de combinação').querySelectorAll('button')[changed].handlers.click();
  assert.match(text(quickOrder()),/Roteiro da combinação selecionada.*Momento da bota sem revisão/);
  assertOrder(3190,3109,2504,2524);
  assert(!quickOrder().querySelectorAll('img').some(el=>icons(3075,3047).includes(el.src)));

  ctx.quickRender(prep,{...prepSubject(14,'Sion','TOP'),assetVersion:p15.asset_version,championCard:versioned(14)},{});
  assert.match(text(quickOrder()),/Ordem de compra.*Roteiro indisponível/);
  assert.match(text(quickOrder()),/Momento da bota sem revisão/);
  assert.equal(quickSteps().length,1); assert.match(text(quickOrder()),/ordem de compra sem revisão/); assertOrder();
  ctx.quickRender(prep,{...illaoi,assetVersion:p15.asset_version,orderPending:true},{});
  assert.match(text(quickOrder()),/Consultando roteiro local/);
  const beforeHydration = variantButtons()[0];
  ctx.quickRender(prep,{...illaoi,assetVersion:p15.asset_version,championCard:versioned(420),orderPending:false},{});
  assert.equal(variantButtons()[0],beforeHydration);
  assert.doesNotMatch(text(quickOrder()),/Consultando roteiro local/);
  assert.match(css,/\.d085-order-steps\{display:flex;flex-wrap:wrap/);
  console.log('PASS D08.5.16: compra visível, posição de bota e antecipação, troca limpa e lacuna sem etapas');

  const jhin = {...prepSubject(202,'Jhin','ADC'),assetVersion:p15.asset_version,championCard:versioned(202)};
  ctx.quickRender(prep,jhin,{});
  assert.match(text(prep),/Jhin.*Atirador.*Patch 26\.22/);
  const buildMenu = button(prep,'Build');
  const matchupsMenu = button(prep,'Confrontos');
  const skinsMenu = button(prep,'Skins');
  const stats = prep.querySelectorAll('section').find(el=>el.cls==='d085-card-stats');
  assert.equal(buildMenu.attrs['aria-pressed'],'true');
  assert.equal(stats.parent.hidden,true);
  matchupsMenu.handlers.click();
  assert.equal(matchupsMenu.attrs['aria-pressed'],'true');
  assert.equal(stats.parent.hidden,false);
  assert.match(text(stats),/Confrontos Difíceis.*Aguardando sincronização do patch.*Confrontos Favoráveis.*Aguardando sincronização do patch.*Melhores Sinergias.*Aguardando sincronização do patch/);
  skinsMenu.handlers.click();
  assert.equal(skinsMenu.attrs['aria-pressed'],'true');
  assert.equal(skinButtons()[0].parent.parent.hidden,false);
  assert.equal(stats.parent.hidden,true);
  buildMenu.handlers.click();
  assert.equal(skinButtons()[0].parent.parent.hidden,true);
  assert.equal(variantButtons().length,3);
  assert.equal(variantButtons()[0].children[1].textContent,'Principal');
  assert.deepEqual(variantButtons()[0].querySelectorAll('img').map(el=>el.src),
    [cached('perk/8021'),cached('item/3046')]);
  const jhinFinal = preview().children.slice();
  const jhinRunes = runes();
  const jhinExport = ctx.savedBuild(prep);
  assert.equal(jhinFinal.length,6);
  assert.equal(quickSteps().length,1);
  assertOrder(3046,3009,6697,3031);
  const alternatives = () => quickOrder().querySelectorAll('details').find(el=>el.text==='Ver alternativas');
  assert.equal(Boolean(alternatives().open),false);
  assert.match(text(quickOrder()),/Sem preferência revisada/);
  assert.equal(quickSteps()[0].children[1].dataset.boot,'true');
  assert.equal(purchase().querySelector('ol'),undefined,'O detalhe não duplica a sequência numerada');
  quickSteps()[0].children[0].querySelector('button').handlers.click();
  assert.match(text(quickOrder()),/velocidade de ataque/);
  button(quickOrder(),'Húbris primeiro').handlers.click();
  assertOrder(6697,3009,3046,3031);
  assert.doesNotMatch(text(quickOrder().querySelectorAll('div').find(el=>el.cls==='d085-route-detail')),/velocidade de ataque/);
  assert.match(text(purchase()),/Rota condicional · Húbris.*oportunidades de abate/);
  assert.deepEqual(preview().children,jhinFinal);
  assert.deepEqual(runes(),jhinRunes);
  assert.equal(ctx.savedBuild(prep),jhinExport,'Consulta preserva o plano de sessão');
  button(quickOrder(),'Dançarina Fantasma primeiro').handlers.click();
  assertOrder(3046,3009,6697,3031);
  variantButtons()[1].handlers.click();
  assert.equal(quickSteps().length,1);
  assert.doesNotMatch(text(quickOrder()),/Dançarina Fantasma primeiro/);
  assert.notDeepEqual(runes(),jhinRunes);
  assert.notEqual(preview().children[1],jhinFinal[1]);
  assert.equal(preview().children.length,6);
  assert.equal(skills().length,5);
  skills()[0].handlers.click();
  assert.match(text(prep.querySelectorAll('div').find(el=>el.cls==='d085-card-hero-skills')),/Sussurro/);
  assert.match(css,/\.d085-card-level-scroll\{overflow-x:auto;max-width:100%\}/);
  assert.match(css,/\.preparation-variant-options\{display:grid;grid-template-columns:repeat\(auto-fit,minmax\(min\(100%,152px\),1fr\)\)/);
  ctx.quickRender(prep,{...subject,championCard:versioned(89)}, {});
  variantButtons()[0].handlers.click();
  const missionIcon = preview().children[5];
  assert.equal(missionIcon.querySelector('img').src,cached('item/3869'));
  button(quickOrder(),`${p15.purchase_item_names[3109]} primeiro`).handlers.click();
  assert.equal(preview().children[5],missionIcon);
  assert.equal(prep.querySelectorAll('table').length,1);
  assert.equal(prep.querySelector('thead').querySelectorAll('th').length,19);
  assert.match(text(purchase()),/Missão de Suporte · escolha separada/);
  ctx.quickRender(prep,{...camille,assetVersion:p15.asset_version,championCard:versioned(164)},{});
  assert.equal(variantButtons().length,3);
  const overflow = prep.querySelector('select');
  const fourth = realBuild('camille_top_pta_v051');
  overflow.value = fourth.id;
  overflow.handlers.change();
  assert.deepEqual(runes(),fourth.runes.map(id=>cached(`perk/${id}`)));
  assert.equal(prep.querySelector('select').value,fourth.id);
  assert.equal(variantButtons().length,3);
  console.log('PASS D08.5.17: menu, Jhin Dançarina/Húbris, rota única, troca de variante, leitura estreita e missão da Leona');

  const lee = {...prepSubject(64,'Lee Sin','JUNGLE'),assetVersion:p15.asset_version,championCard:versioned(64)};
  ctx.quickRender(prep,lee,{});
  const firstBuild = realBuild('leesin_jungle_principal');
  const keystone = () => variantPanel().querySelectorAll('div').find(el=>el.cls.includes('d085-card-keystone'));
  const shards = variantPanel().querySelectorAll('div').find(el=>el.cls.includes('d085-card-shards'));
  assert.equal(keystone().querySelector('img').src,cached(`perk/${firstBuild.runes[0]}`));
  assert.deepEqual(shards.querySelectorAll('img').map(el=>el.src),firstBuild.runes.slice(-3).map(id=>cached(`perk/${id}`)));
  assert.match(text(quickOrder()),/Roteiro principal · Eclipse primeiro/);
  assert.equal(Boolean(alternatives().open),false);
  assert.match(text(alternatives()),/armadura.*escudo/s);
  assert.equal(quickSteps().length,1);
  assertOrder(6692,3008,3071,6333,3026,3814);
  assert.match(quickSteps()[0].children[1].querySelector('button').title,/Evoluir após Eclipse[\s\S]*Calçados Mágicos/);
  assert.match(text(quickOrder()),/Bota básica · recebida por Calçados Mágicos.*depois do segundo item completo/);
  assert.match(text(quickOrder()),/vampirismo.*participar de eliminações/);
  alternatives().open = true;
  const alternateRoute = alternatives().querySelectorAll('button').find(el=>el.text.startsWith('Cutelo Negro primeiro'));
  alternateRoute.handlers.click();
  assert.match(text(quickOrder()),/Ordem alternativa · Cutelo Negro primeiro/);
  assert.match(quickSteps()[0].children[1].querySelector('button').title,/Evoluir após Cutelo Negro/);
  assert.equal(quickSteps().length,1);
  assert.equal(orderIcons(quickSteps()[0])[0],cached('item/3071'));
  button(alternatives(),'Voltar ao roteiro principal').handlers.click();
  assert.equal(orderIcons(quickSteps()[0])[0],cached('item/6692'));
  variantButtons()[1].handlers.click();
  const secondBuild = realBuild('leesin_jungle_alt');
  assert.deepEqual(runes(),secondBuild.runes.map(id=>cached(`perk/${id}`)));
  assert.equal(keystone().querySelector('img').src,cached(`perk/${secondBuild.runes[0]}`));
  assertOrder(6692,3008,3071,6333,3026,3814);
  assert.match(quickSteps()[0].children[1].querySelector('button').title,/Evoluir após Eclipse/);
  assert.doesNotMatch(text(quickOrder()),/recebida por Calçados Mágicos/);
  assert.match(css,/\.d085-variant-panel\{display:grid;grid-template-columns:minmax\(285px,330px\) minmax\(0,1fr\)/);
  assert.match(css,/@media\(max-width:1150px\)\{\.d085-variant-panel\{grid-template-columns:minmax\(0,1fr\)/);
  assert.deepEqual(preview().children.map(el=>el.querySelector('img').src),icons(6692,3071,6333,3008,3026,3814));
  assert.equal(Boolean(alternatives().open),false);

  const gallery = () => prep.querySelectorAll('div').find(el=>el.cls==='d085-skin-gallery-stage');
  button(prep,'Skins').handlers.click();
  assert.equal(gallery().parent.hidden,false);
  assert.equal(gallery().querySelector('img').src,cached('64/skin/0/splash'));
  const slowDefault = gallery().querySelector('img');
  skinButtons()[1].handlers.click();
  const leeArt = gallery().querySelector('img');
  assert.equal(leeArt.src,cached('64/skin/1/splash'));
  slowDefault.handlers.load();
  assert.equal(leeArt.hidden,true);
  assert.equal(gallery().querySelector('img'),leeArt);
  Object.assign(leeArt,{naturalWidth:1215,naturalHeight:717});
  leeArt.handlers.load();
  assert.equal(leeArt.hidden,false);
  assert.equal(gallery().style['--skin-ratio'],String(1215/717));
  button(prep,'Build').handlers.click();
  assert.equal(heroImage(),leeArt);
  button(prep,'Skins').handlers.click();
  assert.equal(gallery().querySelector('img'),leeArt);
  button(prep,'Build').handlers.click();
  assert.match(css,/\.d085-skin-gallery-stage\{[^}]*width:min\(100%,calc\(var\(--skin-height-limit\) \* var\(--skin-ratio/);
  assert.match(css,/\.d085-skin-gallery-stage>img\{[^}]*object-fit:contain/);
  assert.match(css,/\.d085-card-skin>img\{object-fit:contain/);
  assert.match(css,/\.d085-card-skins\{display:grid;grid-template-columns:repeat\(auto-fill,minmax\(min\(100%,92px\),1fr\)\)/);
  assert.match(css,/@media\(max-width:560px\)\{\.d085-card-hero>\.d085-personal-summary\{flex:1 0 100%/);
  assert.match(css,/\.d085-card-action:focus-visible/);
  console.log('PASS D08.5.19: Lee Sin, runas da variante, roteiro principal e alternativas, galeria e CSS estreito');

  const personalRequests = [];
  Object.assign(ctx, {
    currentView:'builds', AbortController, riotAccountsMutation:false,
    riotAccounts:{selected_id:'a',profiles:[{id:'a',riot_id:'Conta#A',region:'BR1',has_puuid:true},
      {id:'b',riot_id:'Outra#B',region:'BR1',has_puuid:true}]},
    selectedRiotProfile:accounts=>accounts.profiles.find(row=>row.id===accounts.selected_id),
    homeMatchDate:value=>value || 'Data indisponível', homeMatchQueue:row=>String(row.queue_id),
    api:(path, {signal})=>new Promise(resolve=>personalRequests.push({path,signal,resolve})),
  });
  vm.runInContext(source.slice(source.indexOf('  function paintDraftPersonal('),source.indexOf('  function renderDraftProfile(')),ctx);
  ctx.quickRender(prep,lee,{});
  const personal = prep.querySelectorAll('section').find(el=>el.cls==='d085-card-personal');
  const summary = prep.querySelectorAll('div').find(el=>el.cls==='d085-personal-summary');
  const sample = personal.querySelectorAll('div').find(el=>el.cls==='d085-personal-sample');
  const sampleButton = button(prep,'Ver amostra');
  assert.equal(button(prep,'Meu campeão'),undefined);
  assert.equal(sample.hidden,true);
  assert.equal(button(prep,'Build').attrs['aria-pressed'],'true');
  assert.equal(personalRequests.length,1,'Build aparece antes da resposta do histórico');
  assert.match(text(summary),/Consultando dados locais/);
  const prevFinal = preview().children.slice();
  const prevCopy = ctx.savedBuild(prep);
  assert.equal(personalRequests[0].path,'/api/riot/mastery-history?champion_id=64&personal=1');
  personalRequests[0].resolve({available:true,profile_id:'a',champion_id:64,mastery:{level:8,points:4321},
    mastery_updated_at:'2026-10-04',history:{count:3,wins:2,losses:1,win_rate:66.67,stored_count:12,matched_count:3,
      kda:4.5,kda_count:3,average_kda:[3,2,6],
      oldest:'2026-09-23',latest:'2026-10-02',last_known:'2026-10-02',coverage_oldest:'2026-09-01',
      coverage_latest:'2026-10-02',queues:[{queue_id:420,count:3}],sources:{riot_api:3},
      recent:[{queue_id:420,result:'win',created_at:'2026-10-02'}]}});
  await Promise.resolve();
  assert.match(text(summary),/Partidas\s+3.*Taxa de vitória\s+66,67%.*KDA\s+4,5/);
  assert.doesNotMatch(text(summary),/Nível 8|12 partidas/);
  sampleButton.handlers.click();
  assert.equal(sample.hidden,false);
  assert.equal(sampleButton.attrs['aria-expanded'],'true');
  assert.match(text(sample),/Conta#A.*66,67% de vitórias.*2 V · 1 D · 3 partidas analisadas/);
  assert.match(text(sample),/12 partidas.*2026-09-01.*Nível 8.*4\.321 pontos/);
  assert.equal(ctx.savedBuild(prep),prevCopy,'Consulta preserva o plano de sessão');
  assert.deepEqual(preview().children,prevFinal);
  assert.equal(personalRequests.length,1);
  ctx.riotAccountsMutation = true;
  ctx.refreshPreparationPersonal(prep);
  assert.match(text(summary),/Atualizando a conta Riot/);
  assert.doesNotMatch(text(summary),/66,67%|4,5/);
  assert.doesNotMatch(text(sample),/Conta#A|66,67%|Nível 8/);
  ctx.riotAccounts.selected_id = 'b';
  ctx.riotAccountsMutation = false;
  ctx.refreshPreparationPersonal(prep);
  ctx.quickRender(prep,{...subject,championCard:versioned(89)},{});
  assert.equal(sample.hidden,true);
  assert.equal(button(prep,'Build').attrs['aria-pressed'],'true');
  assert.equal(personalRequests[1].signal.aborted,true);
  sampleButton.handlers.click();
  personalRequests[2].resolve({available:true,profile_id:'b',champion_id:89,
    history:{stored_count:7,matched_count:0,count:0},mastery_complete:true});
  personalRequests[1].resolve({available:true,profile_id:'b',champion_id:64,mastery:{level:999,points:444}});
  await Promise.resolve();
  assert.match(text(personal),/Outra#B.*Campeão sem partidas no histórico recuperado/);
  assert.match(text(personal),/Sem registro deste campeão no cache completo/);
  assert.match(text(summary),/Partidas\s+0.*Sem partidas elegíveis/);
  assert.doesNotMatch(text(personal),/999|66,67%|Conta#A/);

  const navigations = [];
  ctx.showView = (...args)=>navigations.push(args);
  assert.equal(button(prep,'Caderno de confrontos'),undefined);
  assert.equal(button(prep,'Favoritos'),undefined);
  assert.deepEqual(navigations,[]);
  ctx.quickRender(prep,{...subject,championCard:versioned(89),demo:true},{});
  assert.doesNotMatch(text(personal),/Outra#B/);
  assert.match(text(summary),/Dados pessoais indisponíveis na Demonstração/);
  assert.equal(personalRequests.length,3,'Demonstração não lê o histórico real');
  button(prep,'Build').handlers.click();
  assert.equal(personal.hidden,false);
  assert.equal(quickSteps().length,1);
  console.log('PASS D08.5.19: cabeçalho sem bloquear a Build, detalhes da amostra, troca de conta/campeão e Demonstração');

  const guideNodes = new Map(), guideRequests = [];
  const guideNode = id => {
    if (!guideNodes.has(id)) {
      const node = element('div');
      node.value = '';
      node.classList = {add(){}, remove(){}};
      Object.defineProperty(node,'options',{get:()=>node.children});
      guideNodes.set(id,node);
    }
    return guideNodes.get(id);
  };
  for (const id of ['matchup-stats-type','matchup-stats-candidate-role']) guideNode(id).append(element('option'));
  guideNode('matchup-stats-type').value = 'lane';
  guideNode('matchup-result').hidden = false;
  guideNode('matchup-note').value = 'Nota da seleção anterior';
  const guideCtx = vm.createContext({$:guideNode, element, AbortController, URLSearchParams, d07TabRoles:roles,
    currentView:'matchups', roleNames:{SUPPORT:'Suporte'}, createdDate:date=>date,
    setText:(id,value)=>{ guideNode(id).textContent = value; },
    api:(path, {signal} = {})=>new Promise(resolve=>guideRequests.push({path,signal,resolve})),
    window:{localStorage:{getItem:()=> '[202]', setItem:()=>assert.fail('Navegar não grava favoritos')}},
  });
  vm.runInContext(`
    let matchupChampionEntry, matchupFavoriteIds = null, matchupCurrent, matchupGuideRequest, matchupStatsRequest,
      matchupStatsSelection, matchupStatsPage;
    const matchupFavoritesKey = "fixture";
  ` + source.slice(source.indexOf('  async function loadMatchupCatalog('),source.indexOf('  async function saveMatchupNote(')) +
    source.slice(source.indexOf('  function clearMatchupStatistics('),source.indexOf('  async function findMatchupStatsContexts(')) + `
    globalThis.enter = entry => { matchupChampionEntry = entry; return openChampionMatchups(entry); };
    globalThis.consult = consultMatchup;
  `,guideCtx);
  const staleEntry = guideCtx.enter({id:202,role:'ADC',favorites:false});
  const latestEntry = guideCtx.enter({id:89,role:'SUPPORT',favorites:true});
  const guideCatalog = {champions:[{id:89,name:'Leona'},{id:202,name:'Jhin'}],version:'fixture'};
  guideRequests[1].resolve(guideCatalog);
  await latestEntry;
  guideRequests[0].resolve(guideCatalog);
  await staleEntry;
  assert.equal(guideNode('matchup-champion').value,'');
  assert.equal(guideNode('matchup-opponent').value,'89');
  assert.match(guideNode('matchup-status').textContent,/Escolha seu campeão/);
  assert.equal(guideNode('matchup-stats-scope').value,'favorites');
  assert.equal(guideNode('matchup-stats-candidate-role').value,'SUPPORT');
  assert.equal(guideNode('matchup-result').hidden,true);
  assert.equal(guideNode('matchup-note').value,'');
  assert.deepEqual(guideNode('matchup-stats-favorites').children.filter(option=>option.selected).map(option=>option.value),['202']);
  await guideCtx.enter({id:89,role:'SUPPORT',favorites:false});
  assert.equal(guideNode('matchup-champion').value,'89');
  assert.equal(guideNode('matchup-opponent').value,'');
  assert.equal(guideRequests.length,2,'Atalhos não disparam consulta do confronto');
  guideNode('matchup-opponent').value = '202';
  const oldConsult = guideCtx.consult();
  await guideCtx.enter({id:202,role:'ADC',favorites:false});
  assert.equal(guideRequests[2].signal.aborted,true);
  guideRequests[2].resolve({note:{text:'Nota de outro confronto'}});
  await oldConsult;
  assert.equal(guideNode('matchup-note').value,'');
  await guideCtx.enter({id:89,role:'SUPPORT',favorites:false});
  guideNode('matchup-opponent').value = '202';
  const savedConsult = guideCtx.consult();
  assert.match(guideRequests[3].path,/champion_id=89&opponent_id=202&mode=RIFT&role=SUPPORT/);
  guideRequests[3].resolve({mode:'RIFT',role:'SUPPORT',champion:{name:'Leona'},opponent:{name:'Jhin'},
    note:{text:'Nota salva da Leona',sources:['https://example.test'],date:'2026-10-01'}});
  await savedConsult;
  assert.equal(guideNode('matchup-result').hidden,false);
  assert.equal(guideNode('matchup-note').value,'Nota salva da Leona');
  assert.equal(guideNode('matchup-note-sources').value,'https://example.test');
  console.log('PASS D08.5.18: Guias de matchups seleciona o campeão, reutiliza favoritos e abre só a nota do confronto escolhido');

  // Exercise the production loader and HTTP projection, without starting a server.
  const projection = require('node:child_process').spawnSync('runtime/python.exe', ['-B','-c', `
import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from build_packages import load_package
from offline_builds import load_current
from server import CoachApp, Handler
app = object.__new__(CoachApp)
app.complete_builds = load_package(Path('offline-data/build-patches'), include_item_names=True)
app.offline_builds = load_current()
app.editorial_build_revision = 'offline-render'
app.preparation = SimpleNamespace(assets=SimpleNamespace(cached_rune_labels=lambda: ({}, {})))
handler = object.__new__(Handler)
handler.server = SimpleNamespace(app=app)
handler.path = '/api/preparation/catalog?view=editorial'
handler._authorized = Mock(return_value=True)
handler._write = Mock()
handler.do_GET()
status, body = handler._write.call_args.args
assert status == 200
print(json.dumps(body['editorial']))
`], {encoding:'utf8'});
  assert.equal(projection.status,0,projection.stderr);
  const apiCatalog = JSON.parse(projection.stdout);
  assert.equal(apiCatalog.rune_styles.length,5);
  assert.equal(apiCatalog.builds.length,820);
  ctx.api = path => new Promise(resolve=>requests.push({path,resolve}));
  state.editorial_build_revision = apiCatalog.revision;
  ctx.currentView = 'dashboard';
  vm.runInContext('syncQuickBuildRevision(); loadQuickBuildCatalog();',ctx);
  const fullCatalogLoading = ctx.loading();
  const fullCatalogRequest = requests.at(-1);
  assert.equal(fullCatalogRequest.path,'/api/preparation/catalog?view=editorial');
  fullCatalogRequest.resolve({editorial:apiCatalog});
  await fullCatalogLoading;
  assert.equal(vm.runInContext('quickBuildCatalog?.rune_styles?.length',ctx),5);
  ctx.quickRender(prep,lee,{});
  variantButtons()[0].handlers.click();
  const runeTree = () => variantPanel().querySelectorAll('div').filter(el=>el.cls==='d085-rune-tree');
  const options = () => variantPanel().querySelectorAll('button').filter(el=>el.cls==='d085-rune-option');
  assert.equal(runeTree().length,2);
  assert.equal(runeTree()[0].querySelectorAll('div').filter(el=>el.cls==='d085-rune-row').length,4);
  assert.equal(runeTree()[1].querySelectorAll('div').filter(el=>el.cls==='d085-rune-row').length,3);
  assert.equal(options().filter(el=>el.dataset.selected==='true').length,9);
  assert.equal(runeTree()[1].querySelectorAll('button').filter(el=>el.dataset.selected==='true').length,2);
  for (const [index, styleId] of [firstBuild.primary,firstBuild.secondary].entries()) {
    const style = apiCatalog.rune_styles.find(style=>style.id===styleId);
    const expected = index ? style.slots.slice(1,4) : style.slots.slice(0,4);
    const rows = runeTree()[index].querySelectorAll('div').filter(el=>el.cls==='d085-rune-row');
    assert.deepEqual(rows.map(row=>row.querySelectorAll('img').map(image=>image.src)),
      expected.map(slot=>slot.perks.map(id=>cached(`perk/${id}`))));
  }
  assert.equal(variantPanel().querySelectorAll('div').some(el=>el.cls.includes('d085-card-keystone')),false);
  assert.equal(variantPanel().querySelectorAll('strong').some(el=>el.cls==='d085-quick-keystone'),false);
  assert(options().length>20);
  const selectedPerks = () => options().filter(el=>el.dataset.selected==='true').map(el=>el.querySelector('img').src);
  assert.deepEqual(selectedPerks().slice(0,4),firstBuild.runes.slice(0,4).map(id=>cached(`perk/${id}`)));
  const unchosen = options().find(el=>el.dataset.selected==='false');
  const beforeConsult = selectedPerks();
  const beforeExport = ctx.savedBuild(prep);
  unchosen.handlers.click();
  assert.equal(unchosen.attrs['aria-pressed'],'true');
  assert.deepEqual(selectedPerks(),beforeConsult);
  assert.equal(ctx.savedBuild(prep),beforeExport,'Consulta preserva o plano de sessão');
  assert.equal(variantPanel().querySelectorAll('p').find(el=>el.cls==='d085-rune-description').textContent.length>0,true);
  variantButtons()[1].handlers.click();
  assert.deepEqual(selectedPerks().slice(0,4),secondBuild.runes.slice(0,4).map(id=>cached(`perk/${id}`)));
  assert.equal(text(variantPanel().querySelectorAll('p').find(el=>el.cls==='d085-rune-description')).trim(),'');
  console.log('PASS D08.5.22: árvores, escolhas, fragmentos, consulta sem edição e variantes');

  const headerOrder = () => prep.querySelectorAll('div').find(el=>el.cls==='d085-header-skill-order');
  let expectedStructure;
  for (let index=0; index<3; index++) {
    variantButtons()[index].handlers.click();
    const id = ['leesin_jungle_principal','leesin_jungle_alt','leesin_jungle_v052_3'][index];
    const levels = p15.champions[64].variants[id].order.levels;
    const table = headerOrder().querySelector('table');
    assert.equal(headerOrder().parent.cls,'d085-personal-summary');
    assert.equal(headerOrder().parent.children.at(-1),headerOrder());
    assert.equal(table.querySelector('thead').querySelectorAll('th').length,19);
    const rows = table.querySelector('tbody').children;
    assert.deepEqual(rows.map(row=>row.children[0].text),['Q','W','E','R']);
    rows.forEach((row, skill) => {
      assert.equal(row.children.length,19);
      assert.deepEqual(row.children.slice(1).map(cell=>cell.dataset.learned==='true'),
        levels.map(level=>level==='QWER'[skill]));
    });
    assert.equal(table.querySelectorAll('td').filter(cell=>cell.dataset.learned==='true').length,18);
    skills()[1].handlers.click();
    assert.equal(table.querySelectorAll('td').filter(cell=>cell.dataset.active==='true').length,5);
    assert.equal(quickSteps().length,1);
    assertOrder(6692,3008,3071,6333,3026,3814);
    const notes = quickOrder().querySelectorAll('div').find(el=>el.cls==='d085-boot-notes');
    assert.equal(Boolean(notes),true);
    assert.equal(/Calçados Mágicos/.test(text(notes)),index!==1);
    const structure = [
      variantPanel().children.map(node=>node.cls),
      quickOrder().children.map(node=>node.cls),
      runeTree().map(tree=>tree.querySelectorAll('div').filter(node=>node.cls==='d085-rune-row').length),
      preview().children.length,
      headerOrder().querySelectorAll('table').length,
    ];
    if (!index) expectedStructure=structure;
    else assert.deepEqual(structure,expectedStructure,'Mesma estrutura de runas e equipamentos nas três variantes');
  }
  const changedOrder = versioned(64);
  const changedVariant = changedOrder.variants.leesin_jungle_v052_3;
  changedOrder.variants = {...changedOrder.variants,leesin_jungle_v052_3:{...changedVariant,
    order:{...changedVariant.order,levels:['W',...changedVariant.order.levels.slice(1)]}}};
  ctx.quickRender(prep,{...lee,championCard:changedOrder},{});
  assert.equal(headerOrder().querySelector('tbody').children[0].children[1].dataset.learned,'false');
  assert.equal(headerOrder().querySelector('tbody').children[1].children[1].dataset.learned,'true');
  ctx.quickRender(prep,jhin,{});
  assert.equal(headerOrder().querySelector('table').querySelectorAll('td').length,72);
  assert.match(text(headerOrder()),/Ordem padrão calculada pela função/);
  assert.match(css,/\.d085-header-skill-order \.d085-card-levels td[^}]*min-width:16px;height:17px/);
  assert.match(css,/\.d085-card-level-scroll\{overflow-x:auto;max-width:100%/);
  console.log('PASS D08.5.23: tabela no cabeçalho, QWER e 18 níveis, atualização de ordem, lacunas e três variantes padronizadas');

  ctx.quickRender(prep,lee,{});
  const tabs = prep.querySelectorAll('div').find(node=>node.cls==='d085-card-menu');
  const hero = prep.querySelectorAll('div').find(node=>node.cls==='d085-quick-heading d085-card-hero');
  const heroSkills = prep.querySelectorAll('div').find(node=>node.cls==='d085-card-hero-skills');
  assert.equal(heroSkills.parent.cls,'d085-card-hero-main');
  assert.equal(heroSkills.parent.parent,hero);
  assert.equal(headerOrder().parent.parent,hero);
  assert.equal(tabs.attrs.role,'tablist');
  assert.deepEqual(tabs.children.map(tab=>tab.text),['Build','Confrontos','Skins']);
  assert.deepEqual(tabs.children.map(tab=>tab.tabIndex),[0,-1,-1]);
  const runeNodes = runeTree().slice(), originalPreview = preview().children.slice(), tableNode = headerOrder().querySelector('table');
  let handled=false;
  tabs.handlers.keydown({key:'ArrowRight',target:tabs.children[0],preventDefault(){handled=true;}});
  assert(handled);
  assert.equal(tabs.children[1].attrs['aria-selected'],'true');
  assert.equal(tabs.children[1].focused,true);
  tabs.handlers.keydown({key:'End',target:tabs.children[1],preventDefault(){}});
  assert.equal(tabs.children[2].attrs['aria-selected'],'true');
  tabs.handlers.keydown({key:'Home',target:tabs.children[2],preventDefault(){}});
  assert.equal(tabs.children[0].attrs['aria-selected'],'true');
  assert.deepEqual(runeTree(),runeNodes);
  assert.deepEqual(preview().children,originalPreview);
  assert.equal(headerOrder().querySelector('table'),tableNode);
  assert.equal(tableNode.querySelector('thead').querySelectorAll('th').length,19);
  assert.match(css,/grid-template-areas:"portrait identity" "skills skills" "navigation navigation" "personal-links personal-links"/);
  assert.match(css,/@media\(max-width:1050px\)\{\.d085-card-hero\{grid-template-columns:minmax\(0,1fr\)/);
  console.log('PASS D08.5.24: cabeçalho agrupado, abas com teclado e conteúdo preservado');

  for (let index=0;index<3;index++) {
    variantButtons()[index].handlers.click();
    assert.deepEqual(variantButtons().map(button=>button.attrs['aria-pressed']),
      [0,1,2].map(value=>String(value===index)));
    assert.equal(runeTree().length,2);
    assert.equal(preview().children.length,6);
    assert.equal(quickSteps().length,1);
    assert.equal(headerOrder().querySelector('thead').querySelectorAll('th').length,19);
  }
  assert.match(css,/\.preparation-variant-options:has\(>\.d085-card-variant\)\{grid-template-columns:repeat\(3,minmax\(0,1fr\)\)/);
  assert.match(css,/\.preparation-variant-options>\.d085-card-variant\[aria-pressed="true"\]\{[^}]*border-top:2px solid #29d3ff/);
  assert.match(css,/\.preparation-variant-options~\.d085-variant-panel\{border-top:0;border-radius:0 0 7px 7px/);
  assert.match(css,/\.d085-card-menu\{[^}]*background:transparent/);
  console.log('PASS D08.5.24.1: variantes integradas, seleção, seis itens e correção CSS das bordas');

  const menuRule = css.match(/\.d085-card-menu\{([^}]+)\}/)[1];
  const menuButtonRule = css.match(/\.d085-card-menu>\.d085-card-action\{([^}]+)\}/)[1];
  assert.doesNotMatch(menuRule,/border-bottom|margin-bottom/);
  assert.match(menuButtonRule,/border-radius:5px;border:1px solid #345e75/);
  assert.doesNotMatch(menuButtonRule,/transform|box-shadow/);
  const variantRule = css.match(/\.preparation-variant-options>\.d085-card-variant\{([^}]+)\}/)[1];
  const activeVariantRule = css.match(/\.preparation-variant-options>\.d085-card-variant\[aria-pressed="true"\]\{([^}]+)\}/)[1];
  assert.doesNotMatch(variantRule + activeVariantRule,/transform|box-shadow/);
  assert.match(activeVariantRule,/margin-bottom:-1px/);
  assert.equal(prep.querySelectorAll('div').find(node=>node.cls==='d085-card-menu').attrs.role,'tablist');
  console.log('PASS D08.5.24.2: botões superiores, borda única nas variantes e navegação preservada');

  const currentHero = prep.querySelectorAll('div').find(node=>node.cls==='d085-quick-heading d085-card-hero');
  const leftColumn = currentHero.children.find(node=>node.cls==='d085-card-hero-main');
  const rightColumn = currentHero.children.find(node=>node.cls==='d085-personal-summary');
  assert.deepEqual(leftColumn.children.slice(-3).map(node=>node.cls),
    ['d085-card-hero-skills','d085-card-menu','d085-card-personal-links']);
  assert.equal(rightColumn.children.at(-1).cls,'d085-header-skill-order');
  assert.equal(rightColumn.querySelector('thead').querySelectorAll('th').length,19);
  assert.equal(variantPanel().parent.parent.children.indexOf(currentHero)<
    variantPanel().parent.parent.children.indexOf(variantPanel().parent),true);
  assert.match(css,/\.d085-card-hero\{[^}]*grid-template-columns:minmax\(0,1fr\) minmax\(310px,380px\);align-items:start/);
  assert.match(css,/\.d085-card-hero-main\{[^}]*align-content:start/);
  console.log('PASS D08.5.25: navegação abaixo das habilidades, colunas independentes e variantes após o cabeçalho');

  const loadoutRequests=[];
  ctx.api=async (path,options={})=>{
    loadoutRequests.push({path,options});
    return {ok:true,message:'Build da fixture escolhida.'};
  };
  ctx.toast=()=>{};
  ctx.setText=(id,value)=>{$(id).textContent=value;};
  ctx.refreshState=async()=>{};
  ctx.refreshPreparationControls=()=>{};
  state.app.mode='live';
  state.app.paused=false;
  ctx.currentView='builds';
  vm.runInContext(source.slice(source.indexOf('  async function selectEditorialPurchasePlan('),
    source.indexOf('  function preparationApplyButton(')) +
    'globalThis.loadout=panel=>quickBuildViews.get(panel).loadoutActions;',ctx);
  ctx.quickRender(prep,lee,{});
  for(let index=0;index<3;index++) {
    variantButtons()[index].handlers.click();
    const action=ctx.loadout(prep);
    const row=realBuild(['leesin_jungle_principal','leesin_jungle_alt','leesin_jungle_v052_3'][index]);
    assert.deepEqual(Array.from(action.runePage.selectedPerkIds),row.runes);
    assert.equal(action.runePage.primaryStyleId,row.primary);
    assert.equal(action.runePage.subStyleId,row.secondary);
    assert.equal(action.guide.disabled,false);
    assert.equal(action.runes.disabled,true);
    assert.equal(action.info.open || false,false);
    const links=action.guide.parent.parent;
    assert.equal(links.cls,'d085-card-personal-links');
    assert.equal(links.children[0].text,'Ver amostra');
    assert.equal(action.guide.parent.children.length,3);
    assert.equal(loadoutRequests.filter(req=>req.path==='/api/preparation/plan').length,index);
    action.guide.handlers.click();
    await new Promise(resolve=>setImmediate(resolve));
    const request=loadoutRequests.findLast(req=>req.path==='/api/preparation/plan');
    assert.equal(request.options.body.editorial_id,row.id);
    assert.deepEqual(Array.from(request.options.body.final_item_ids),
      p15.champions[64].variants[row.id].initial);
    assert.deepEqual(Array.from(request.options.body.purchase_order),[6692,3008,3071,6333,3026,3814]);
  }
  assert(!loadoutRequests.some(req=>req.path==='/api/preparation/apply'));
  ctx.connected=false;
  ctx.quickRender(prep,lee,{});
  assert.equal(ctx.loadout(prep).guide.disabled,true);
  ctx.loadout(prep).guide.handlers.click();
  assert.equal(loadoutRequests.filter(req=>req.path==='/api/preparation/plan').length,3);
  assert.match(fs.readFileSync('web/index.html','utf8'),/id="preparation-legacy" hidden inert/);
  console.log('PASS D08.5.27: variante e seis itens no guia, runas preparadas e bloqueadas, sem escrita automática');

  // Universal context uses canonical catalog labels, never roster identity fields.
  ctx.catalogChampions=active.champions;
  ctx.catalogRunes=p15.rune_names;
  const leeComplements=pilot.builds.find(row=>row.build_id==='leesin_jungle_principal');
  const leeBase=leeComplements.plan_review.base_items;
  ctx.leeComplements={items:leeComplements.complements,
    base_item_ids:[...leeBase.boots,...leeBase.core,...leeBase.complement],
    reserved_slots:leeComplements.plan_review.reserved_slots,
    approved_pairs:leeComplements.plan_review.approved_pairs};
  vm.runInContext('quickBuildChampions=catalogChampions; quickBuildCatalog.rune_names=catalogRunes; quickBuildCatalog.flexible_builds.leesin_jungle_principal=leeComplements; quickBuildCatalog.builds.forEach(row=>quickBuildModels.delete(row)); globalThis.aiComposition=aiCompositionContext;',ctx);
  ctx.connected=true;
  state.snapshot=null;
  state.client_session=null;
  ctx.quickRender(prep,lee,{});
  variantButtons()[0].handlers.click();
  const aiControls=()=>({
    objective:prep.querySelectorAll('select').find(node=>node.attrs['aria-label']==='Objetivo da consulta para IA'),
    question:prep.querySelectorAll('textarea').find(node=>!node.readOnly),
    full:prep.querySelectorAll('details').find(node=>node.text==='Ver contexto completo'),
    text:prep.querySelectorAll('textarea').find(node=>node.readOnly),
    copy:button(prep,'Copiar contexto para IA')
  });
  const initial=aiControls();
  assert.equal(initial.full.open || false,false);
  assert.match(initial.text.value,/Campeão: Lee Sin[\s\S]*Variante: Principal/);
  assert.match(initial.text.value,/Runas principais: Conquistador/);
  assert.match(initial.text.value,/Roteiro consultado: Eclipse →.*Cutelo Negro/);
  assert.match(initial.text.value,/Habilidade Q:.*Evolução de habilidades:/s);
  assert.match(initial.text.value,/Complemento editorial:.*Anjo Guardião/);
  assert.match(initial.text.value,/Par compatível revisado:/);
  assert.match(initial.text.value,/Composição aliada e adversária não informada/);
  assert.doesNotMatch(initial.text.value,/Desconhecido|primeiro-\d+|leesin_jungle_|RIFT/);
  assert.doesNotMatch(initial.text.value,/NOME_PRIVADO|PUUID_PRIVADO|fixture/i);
  const initialPrompt=initial.text.value;
  const objectives=[];
  for(const id of ['general','items','lanes','review']) {
    initial.objective.value=id;
    initial.objective.handlers.change();
    objectives.push(initial.text.value);
  }
  assert.equal(new Set(objectives).size,4);
  if(process.argv.includes('--write-ai-comparison-after')) fs.writeFileSync('planejamento/IA_LEE_SIN_D08_5_28_1_DEPOIS.txt',objectives[1]+'\n','utf8');
  assert.doesNotMatch(objectives[1],/Habilidade [PQWER]:|Evolução de habilidades:|Build planejada:|Combinação revisada:/);
  assert.equal((objectives[1].match(/Build final consultada:/g)||[]).length,1);
  for(const term of ['Eclipse','Cutelo Negro','Anjo Guardião','Limiar da Noite','armadura','escudo','ressurreição','Calçados Mágicos'])
    assert(objectives[1].includes(term),`Preservar comparação documentada: ${term}`);
  assert.match(objectives[1],/Primeira compra \(preferencial sob condição\): Eclipse/);
  assert.match(objectives[1],/Primeira compra \(alternativa\): Cutelo Negro/);
  assert.match(objectives[2],/Kit documentado para estudo pré-partida/);
  assert.match(objectives[2],/^Objetivo: Início de partida e rotas/);
  assert.match(objectives[2],/primeiros 5 minutos.*pathing.*níveis 1 a 3.*controle inicial de onda/s);
  assert.match(objectives[2],/Abertura editorial: Filhote de Garrabrasa → Poção de Vida/);
  assert.match(objectives[2],/Primeiro retorno para Eclipse: Espada Longa/);
  assert.match(objectives[2],/Primeiro retorno para Cutelo Negro: Gema Ardente/);
  assert.match(objectives[2],/Runas principais: Conquistador.*Habilidade Q:/s);
  assert.doesNotMatch(objectives[2],/Build final consultada:|Roteiro consultado:|Botas · condição:|Anjo Guardião|Limiar da Noite|Complemento editorial:/);
  assert.match(objectives[3],/Nenhum histórico ou registro pós-partida vinculado/);
  assert.doesNotMatch(objectives[3],/Habilidade Q:|Build final consultada:|Inventário:/);
  assert.match(objectives[2],/Somente para estudo pré-partida/);
  assert.match(objectives[3],/não invente acontecimentos/);
  initial.question.value='Compare opções. Conta#BR1 token=SEGREDO PUUID:IDENTIDADE';
  initial.question.handlers.input();
  assert.match(initial.text.value,/Compare opções/);
  assert.doesNotMatch(initial.text.value,/Conta#BR1|SEGREDO|IDENTIDADE/);
  const postedBefore=loadoutRequests.length;
  ctx.navigator.clipboard.writeText=async value=>clipboard.push(value);
  await initial.copy.handlers.click();
  assert.equal(clipboard.at(-1),initial.text.value);
  assert.equal(loadoutRequests.length,postedBefore,'Nenhuma chamada externa ou ao cliente para gerar/copiar');
  const compositionRows=[64,89,222,202,164].map((champion_id,index)=>({champion_id,
    observed_role:roles[index],riot_id:'IDENTIDADE#BR1',puuid:'PUUID_PRIVADO',token:'SEGREDO'}));
  state.snapshot={map_number:11};
  players.ally=compositionRows;
  players.enemy=compositionRows;
  const fullTeams=JSON.stringify(ctx.aiComposition({...lee,inMatch:true}));
  assert(!fullTeams.includes('Desconhecido'));
  assert(!/IDENTIDADE|SEGREDO|PUUID/.test(fullTeams));
  players.enemy=[{champion_id:64,role:'TOP'}];
  const partial=JSON.stringify(ctx.aiComposition({...lee,inMatch:true}));
  assert.match(partial,/Lee Sin · Topo/);
  assert.match(partial,/composição incompleta \(1\/5 conhecidos\)/);
  assert.doesNotMatch(partial,/Desconhecido/);
  assert.match(JSON.stringify(ctx.aiComposition({...lee,mode:'ARAM'})),/Lee Sin · Topo/,'O jogo atual acompanha a consulta mesmo em outro modo');
  state.client_session={available:true,fresh:true,phase:'ChampSelect',queue_id:420,
    draft:{allies:compositionRows,enemies:[{champion_id:64,provisional:true},{champion_id:89,hidden:true},{champion_id:222,role:'ADC'}]}};
  const draftTeams=JSON.stringify(ctx.aiComposition(lee));
  const draftEnemies=ctx.aiComposition(lee).find(([label])=>label==='Adversários')[1];
  assert.match(draftEnemies,/Jinx.*composição incompleta/);
  assert.doesNotMatch(draftEnemies,/Lee Sin|Leona|Desconhecido/);
  const visibleTeam=compositionRows.map((row,index)=>({...row,role:roles[index]}));
  state.client_session.draft={allies:visibleTeam,enemies:visibleTeam};
  const fullDraft=ctx.aiComposition(lee);
  for(const side of ['Aliados','Adversários']) {
    const team=fullDraft.find(([label])=>label===side)[1];
    assert.equal(team.split(';').length,5);
    assert.doesNotMatch(team,/incompleta|função não informada|PRIVADO|SEGREDO/);
  }
  state.client_session.fresh=false;
  state.snapshot=null;
  assert.match(JSON.stringify(ctx.aiComposition(lee)),/não informada/);
  state.app.mode='demo';
  state.snapshot=null;
  const demoComposition=JSON.stringify(ctx.aiComposition({...lee,demo:true}));
  assert.match(demoComposition,/Demonstração · composição simulada/);
  const simulatedTeams=ctx.aiComposition({...lee,demo:true});
  assert.equal(simulatedTeams.length,3);
  for(const label of ['Aliados','Adversários']) {
    const team=simulatedTeams.find(([key])=>key===label)[1];
    assert.equal(team.split(';').length,5,'Cinco campeões simulados sem snapshot');
    for(const role of ['Topo','Caçador','Meio','Atirador','Suporte']) assert(team.includes(role));
    assert.doesNotMatch(team,/incompleta|função não informada|PRIVADO|SEGREDO|#DEMO/);
  }
  assert.match(simulatedTeams.find(([label])=>label==='Aliados')[1],/Renekton.*Lee Sin.*Ahri.*Jhin.*Leona/);
  assert.match(simulatedTeams.find(([label])=>label==='Adversários')[1],/Jax.*Viego.*Zed.*Caitlyn.*Bardo/);
  ctx.quickRender(prep,{...lee,demo:true},{});
  aiControls().objective.value='lanes';
  aiControls().objective.handlers.change();
  const earlyDemoText=aiControls().text.value;
  for(const name of ['Renekton','Lee Sin','Ahri','Jhin','Leona','Jax','Viego','Zed','Caitlyn','Bardo'])
    assert(earlyDemoText.includes(name),`Campeão simulado exportado: ${name}`);
  assert.match(earlyDemoText,/Abertura editorial: Filhote de Garrabrasa.*Primeiro retorno para Eclipse:/s);
  assert.match(earlyDemoText,/Demonstração · composição simulada/);
  assert.doesNotMatch(earlyDemoText,/Inventário:|Build final consultada:|Anjo Guardião|Limiar da Noite|PRIVADO|SEGREDO|Conta#BR1/);
  if(process.argv.includes('--write-early-example')) fs.writeFileSync('planejamento/IA_INICIO_DEMO_D08_5_28_2.txt',earlyDemoText+'\n','utf8');
  // Reuse the real Draft lineup helper when a simulated selection is open.
  vm.runInContext(source.slice(source.indexOf('  const d07DemoLineups ='),source.indexOf('  function d07Art(')),ctx);
  ctx.draftDemoScene='poppy-demo';
  ctx.draftDemoSceneFor=()=>({mode:'RIFT',role:'TOP',own:{champion_id:78,name:'Poppy'},opponent:{champion_id:164,name:'Camille'}});
  const simulatedDraft=JSON.stringify(ctx.aiComposition({...lee,demo:true}));
  assert.match(simulatedDraft,/Poppy.*Lee Sin.*Ahri/);
  assert.match(simulatedDraft,/Camille.*Vi.*Orianna/);
  ctx.draftDemoScene=null;
  assert.match(JSON.stringify(ctx.aiComposition({...lee,demo:true,mode:'ARAM'})),/não informada/);
  state.demo_summary={completed:true};
  assert.match(JSON.stringify(ctx.aiComposition({...lee,demo:true})),/não informada/);
  state.demo_summary=null;
  assert.match(JSON.stringify(ctx.aiComposition(lee)),/não informada/);
  state.app.mode='live';
  state.snapshot=null;
  state.client_session=null;
  ctx.quickRender(prep,lee,{});
  aiControls().objective.value='general';
  aiControls().objective.handlers.change();
  variantButtons()[1].handlers.click();
  assert.match(aiControls().text.value,/Variante: Ajuste contextual/);
  variantButtons()[0].handlers.click();
  const beforeRoute=aiControls().text.value;
  alternatives().querySelectorAll('button').find(node=>node.text.startsWith('Cutelo Negro primeiro')).handlers.click();
  assert.notEqual(aiControls().text.value,beforeRoute);
  assert.match(aiControls().text.value,/Roteiro consultado: Cutelo Negro →/);
  button(alternatives(),'Voltar ao roteiro principal').handlers.click();
  aiControls().objective.value='general';
  aiControls().question.value='';
  aiControls().objective.handlers.change();
  assert.equal(aiControls().text.value,initialPrompt);
  if(process.argv.includes('--write-ai-example')) fs.writeFileSync('planejamento/EXEMPLO_IA_LEE_SIN_D08_5_28.txt',initialPrompt+'\n','utf8');
  ctx.quickRender(prep,jhin,{});
  assert.match(aiControls().text.value,/Campeão: Jhin/);
  assert.doesNotMatch(aiControls().text.value,/Campeão: Lee Sin|Compare opções/);
  const noPurchaseCard={...lee.championCard,variants:{...lee.championCard.variants,
    leesin_jungle_principal:{...lee.championCard.variants.leesin_jungle_principal,purchase:null}}};
  ctx.quickRender(prep,{...lee,championCard:noPurchaseCard},{});
  variantButtons()[0].handlers.click();
  aiControls().objective.value='lanes';
  aiControls().objective.handlers.change();
  assert.match(aiControls().text.value,/Abertura editorial: Filhote de Garrabrasa, Poção de Vida/);
  assert.match(aiControls().text.value,/Primeiro retorno: Sem componentes revisados/);
  assert.doesNotMatch(aiControls().text.value,/Build final consultada:|Roteiro consultado:/);
  console.log('PASS D08.5.28: quatro objetivos, Lee Sin real do catálogo, roteiro ativo, composições parciais, privacidade e cópia sem rede');
  console.log('PASS D08.5.28.2: abertura e retorno no early game, dez campeões Demo/Real, Draft simulado e consulta offline isolada');

  ctx.allBuilds=active.package.builds;
  ctx.allFlexible=Object.fromEntries(pilot.builds.filter(row=>row.plan_review).map(row=>{
    const review=row.plan_review, base=review.base_items;
    return [row.build_id,{items:row.complements,base_item_ids:[...base.boots,...base.core,...base.complement],
      reserved_slots:review.reserved_slots,approved_pairs:review.approved_pairs}];
  }));
  vm.runInContext(`quickBuildCatalog.builds=allBuilds; quickBuildCatalog.byChampion=indexQuickBuilds(allBuilds);
    quickBuildCatalog.flexible_builds=allFlexible; allBuilds.forEach(row=>quickBuildModels.delete(row));
    globalThis.skillRoute=computeStandardSkillRoute;
    globalThis.skillOrderFor=resolveChampionSkillOrder;
    globalThis.bulkRender=(panel,subject,id)=>{
      preparationBuildVariants.set(quickBuildContext(subject.id,subject.mode,subject.role,subject.demo),id);
      renderQuickBuild(panel,subject,{});
    };`,ctx);
  aiControls().objective.value='items'; aiControls().objective.handlers.change();
  const covered=new Set(), short=[];
  let supportCount=0;
  let editorialSkills=0,calculatedSkills=0,specialSkills=0;
  const untouchedCards=JSON.stringify(p15);
  // Golden routes obtained from the existing Python standard_route function in isolation.
  for(const [opening,priority,expected] of [
    ['QWE',['Q','W','E'],'QWEQQRQWQWRWWEEREE'],
    ['QWE',['Q','E','W'],'QWEQQRQEQEREEWWRWW'],
    ['QEW',['E','W','Q'],'QEWEEREWEWRWWQQRQQ']
  ]) assert.equal(ctx.skillRoute(opening,priority).join(''),expected);
  assert.equal(ctx.skillRoute('QZR',['Q','W','E']),null);
  assert.equal(ctx.skillRoute('QWE',['Q','Q','E']),null);
  assert.equal(ctx.skillOrderFor(versioned(202),null,'ARAM'),null);
  assert.equal(ctx.skillOrderFor(versioned(202),null,undefined),null);
  assert.equal(ctx.skillOrderFor(versioned(202),{levels:Array(17).fill('Q')},'ADC').calculated,true);
  const dedicated={scope:'variante',levels:[...'QWEQQRQWQWRWWEEREE'],reason:'Fixture dedicada'};
  for(const id of [10,43,60,76,77,126,350,523,910]) {
    const special={id,skills:{Q:{},W:{},E:{},R:{}}};
    assert.equal(ctx.skillOrderFor(special,null,'TOP'),null);
    assert.equal(ctx.skillOrderFor(special,dedicated,'TOP'),dedicated);
  }
  assert.equal(ctx.skillOrderFor({...versioned(202),special:'Regra especial de fixture'},null,'ADC'),null);
  const batchStarted=Date.now();
  for(const row of active.package.builds) {
    const subject={...prepSubject(row.champion_id,'',''+row.role),assetVersion:p15.asset_version,
      championCard:versioned(row.champion_id)};
    ctx.bulkRender(prep,subject,row.id);
    assert.equal(ctx.loadout(prep).build.id,row.id,'Variante efetivamente renderizada');
    const original=p15.champions[row.champion_id].variants[row.id].order;
    const resolved=ctx.skillOrderFor(subject.championCard,original,row.role);
    const table=headerOrder().querySelector('table');
    if(original?.levels?.length===18) {
      editorialSkills++;
      assert.equal(resolved,original,'Ordem editorial original preservada: '+row.id);
      assert(!resolved.calculated);
    } else if(resolved) {
      calculatedSkills++;
      assert.equal(resolved.calculated,true);
      assert.equal(resolved.scope,'funcao');
      assert.match(text(headerOrder()),/Ordem padrão calculada pela função/);
      const counts={Q:0,W:0,E:0,R:0};
      resolved.levels.forEach((key,index)=>{
        counts[key]++;
        if(key==='R') assert([5,10,15].includes(index),row.id);
        else assert(counts[key]<=Math.min(5,Math.floor((index+2)/2)),row.id);
      });
      assert.deepEqual(counts,{Q:5,W:5,E:5,R:3},row.id);
      for(const index of [5,10,15]) assert.equal(resolved.levels[index],'R',row.id);
      assert.equal(resolved.levels.slice(0,3).join(''),row.role==='SUPPORT'?'QEW':'QWE');
    } else {
      specialSkills++;
      assert.equal(table,undefined,'Exceção sem tabela genérica: '+row.id);
      assert.match(text(headerOrder()),/Ordem de evolução indisponível/);
      if(subject.championCard.special) assert(!text(prep).includes('Regra do campeão'));
    }
    if(resolved) {
      assert.equal(table.querySelector('thead').children[0].children.length,19,row.id);
      assert.deepEqual(table.querySelector('tbody').children.map(line=>line.children[0].text),['Q','W','E','R']);
      table.querySelector('tbody').children.forEach((line,skill)=>{
        assert.equal(line.children.length,19,row.id);
        assert.deepEqual(line.children.slice(1).map(cell=>cell.dataset.learned==='true'),
          Array.from(resolved.levels,key=>key==='QWER'[skill]),row.id);
      });
      if([202,238,103].includes(row.champion_id)) {
        const rows=table.querySelector('tbody').children;
        assert.deepEqual(rows.map(line=>line.children.slice(1).filter(cell=>cell.dataset.learned==='true').length),[5,5,5,3],row.id);
        for(const level of [6,11,16]) assert.equal(rows[3].children[level].dataset.learned,'true',row.id);
        skills()[1].handlers.click();
        assert.equal(table.querySelectorAll('td').filter(cell=>cell.dataset.active==='true').length,5,row.id);
      }
    }
    const final=preview().children.map(cell=>cell.children[0]?.src || null);
    if(final.some(id=>!id)) short.push(row.id);
    assert.equal(final.length,6,row.id);
    assert.equal(new Set(final).size,6,'Itens únicos: '+row.id);
    assert(final.every(src=>/item\/\d+\?v=/.test(src)),'Ícones reais: '+row.id);
    assertOrder();
    assert.equal(quickSteps()[0].querySelectorAll('small').length,0,'Sem legendas nos passos: '+row.id);
    assert(quickSteps()[0].children.every(step=>step.children[0].tag==='button' && (step.children.length===1 || step.dataset.boot==='true')),row.id);
    assert.equal(button(quickOrder(),'Antecipar bota'),undefined,row.id);
    assert.equal(button(quickOrder(),'Bota após o primeiro item'),undefined,row.id);
    const orderButtons=quickSteps()[0].querySelectorAll('button');
    assert.equal(orderButtons.length,6,row.id);
    assert(orderButtons.every(node=>node.title && node.attrs['aria-label']),row.id);
    if([202,103,238].includes(row.champion_id)) {
      const detail=quickOrder().querySelectorAll('div').find(node=>node.cls==='d085-route-detail');
      for(const item of orderButtons) {
        item.handlers.click();
        assert.equal(detail.hidden,false);
        assert(text(detail).includes(item.attrs['aria-label']),row.id);
      }
    }
    assert(!variantPanel().querySelectorAll('h5').some(node=>node.text==='Defesa'),row.id);
    if(row.role==='SUPPORT') {
      supportCount++;
      assert.equal(final[5],cached('item/'+p15.champions[row.champion_id].variants[row.id].initial[5]),row.id);
    }
    if(row.champion_id===202 && row.role==='ADC') {
      const body=quickSteps()[0].querySelectorAll('button').map(node=>node.title).join(' ');
      assert.match(body,/sem ordem de compra revisada|ordem de compra sem revisão/i);
      assert.equal(ctx.loadout(prep).guide.disabled,false,'D92 permite a variante cadastrada sem inventar ordem completa');assert.match(ctx.loadout(prep).guide.title,/ordem completa sem revisão/i);
      assert.match(aiControls().text.value,/combinação e ordem adicionais sem revisão/);
    }
    covered.add(row.champion_id);
  }
  assert.deepEqual(short,[]);
  assert.equal(covered.size,173);
  assert.equal(active.package.builds.length,820);
  assert.equal(supportCount,144);
  assert.deepEqual([editorialSkills,calculatedSkills,specialSkills],[256,447,117]);
  assert.equal(JSON.stringify(p15),untouchedCards,'Não alterar dados editoriais');
  ctx.conflictBuild={id:'isolated-final-fill',items:{boots:[3047],core:[6692,3071],complement:[6333],
    situational:[3047,6692,3026,3814,3156]}};
  vm.runInContext(`quickBuildCatalog.flexible_builds[conflictBuild.id]={items:[{item_id:3026,incompatible_item_ids:[6692]}]};
    globalThis.conflictFinal=completeVariantSlots([3047,6692,3071,6333,null,null],conflictBuild,false);
    globalThis.supportFinal=completeVariantSlots([3047,6692,3071,6333,null,3869],conflictBuild,true);`,ctx);
  assert.deepEqual(Array.from(ctx.conflictFinal),[3047,6692,3071,6333,3814,3156]);
  assert.deepEqual(Array.from(ctx.supportFinal),[3047,6692,3071,6333,3814,3869]);
  console.log(`PASS D08.5.29: ${covered.size} campeões, 820 variantes, seis ícones/etapas, 144 missões preservadas; ${Date.now()-batchStarted} ms`);
  console.log('PASS D08.5.30: 820 sequências sem legendas ou alternância de bota; consulta por clique em Jhin, Ahri e Zed');
  console.log('PASS D08.5.31: 256 ordens editoriais intactas, 447 tabelas calculadas e 117 exceções sem fallback; paridade com standard_route');

  vm.runInContext('globalThis.cardStats=renderChampionCardStats;',ctx);
  const emptyStats=ctx.cardStats(null,64);
  assert.equal(emptyStats.children.length,3);
  assert.deepEqual(emptyStats.children.map(node=>node.querySelector('h5').text),[
    'Confrontos Difíceis (Counters)','Confrontos Favoráveis','Melhores Sinergias (Duplas)']);
  assert(emptyStats.children.every(node=>node.cls.includes('d085-matchup-column')));
  assert.equal(emptyStats.querySelectorAll('div').filter(node=>node.cls==='d085-matchup-empty').length,3);
  assert.doesNotMatch(text(emptyStats),/Dados indisponíveis|serão calculados no botão/);
  assert.match(text(emptyStats),/fonte autorizada/);
  // Synthetic presentation fixtures only; not imported into the active statistics catalog.
  const statRow=(opponentId,wins,overrides={})=>({champion_id:64,opponentId,kind:'statistical',
    evidence:{wins,games:200,rate:wins/2,source:{name:'Fonte da fixture isolada',authorized:true}},
    context:{patch:'26.22',queue:420,region:'BR',tier:'all',role:'JUNGLE',opponent_role:'JUNGLE',comparison_type:'lane'},...overrides});
  const rawStats={mesma_rota:[statRow(24,93),statRow(78,111),statRow(89,100)],
    adversarios_outras_funcoes:[statRow(164,90,{context:{patch:'26.22',queue:420,region:'BR',tier:'all',role:'JUNGLE',opponent_role:'TOP',comparison_type:'match'}})],
    duplas_mesma_rota:[statRow(103,108,{context:{patch:'26.22',queue:420,region:'BR',tier:'all',role:'JUNGLE',opponent_role:'MID',comparison_type:'ally_role',team_relation:'ally'}})]};
  const beforeStats=JSON.stringify(rawStats);
  const populated=ctx.cardStats(rawStats,64);
  const columns=populated.children.slice(0,3);
  assert.deepEqual(columns.map(node=>node.querySelectorAll('article').filter(item=>!item.cls.endsWith('--neutral')).length),[2,1,1]);
  assert.match(text(columns[0]),/Jax.*46,5%.*200 partidas/);
  assert(columns[0].querySelectorAll('article').some(node=>/Camille.*Mesma partida · sem duelo de rota/.test(node.title)));
  assert.match(text(columns[1]),/Poppy.*55,5%/);
  assert.match(columns[2].querySelector('article').title,/Ahri.*Parceria aliada · funções diferentes, sem dupla de rota/);
  assert(populated.querySelectorAll('span').find(node=>node.cls==='d085-matchup-rate').title.startsWith('Lee Sin:'));
  assert(populated.querySelectorAll('img').every(node=>node.src.startsWith('/assets/game/champion/')));
  assert.match(text(populated.querySelector('details')),/Recortes em equilíbrio.*Leona.*50,0%/);
  assert.match(text(populated),/não comprova vantagem específica/);
  assert.equal(JSON.stringify(rawStats),beforeStats);
  const blocked=statRow(24,93); blocked.evidence.source.authorized=false;
  const rejected=ctx.cardStats({mesma_rota:[blocked,statRow(78,111,{champion_id:89}),statRow(103,90,{evidence:{rate:NaN,games:200,source:{authorized:true}}})]},64);
  assert.equal(rejected.querySelectorAll('article').length,0);
  const jhinDuos=[89,111].map(id=>statRow(id,108,{champion_id:202,context:{patch:'26.22',queue:420,region:'BR1',tier:'emerald_plus',role:'ADC',opponent_role:'SUPPORT',comparison_type:'bot_duo',team_relation:'ally'}}));
  const jhinStats=ctx.cardStats({mesma_rota:[statRow(51,93,{champion_id:202})],duplas_mesma_rota:jhinDuos},202);
  const jhinPartners=jhinStats.children[2].querySelectorAll('article');
  assert.equal(jhinPartners.length,2);
  assert.match(text(jhinStats.children[2]),/Leona.*Nautilus/);
  assert.match(jhinPartners[0].title,/Dupla aliada/);
  assert(jhinPartners[0].querySelectorAll('span').find(node=>node.cls==='d085-matchup-rate').title.includes('Jhin: taxa de vitória na partida ao lado de Leona'));
  assert(jhinPartners[0].querySelector('img').src.endsWith('/89.png'));
  assert.match(text(jhinPartners[0]),/54,0%.*200 partidas/);
  const leePartner=columns[2].querySelector('article');
  assert(leePartner.querySelectorAll('span').find(node=>node.cls==='d085-matchup-rate').title.includes('Lee Sin: taxa de vitória na partida ao lado de Ahri'));
  assert.equal(ctx.cardStats({duplas_mesma_rota:[statRow(24,93)]},64).querySelectorAll('article').length,0,'Não converter inimigo em aliado');
  assert.equal(ctx.cardStats({mesma_rota:jhinDuos},202).querySelectorAll('article').length,0,'Não converter aliado em confronto');
  assert.match(css,/\.d085-card-stats\{[^}]*minmax\(min\(100%,260px\),1fr\)[^}]*gap:12px/);
  for(const color of ['#EB5757','#27AE60','#29D3FF']) assert(css.includes(color));
  for(const cls of ['d085-matchup-item','d085-matchup-portrait','d085-matchup-rate','d085-matchup-empty']) assert(css.includes('.'+cls));
  console.log('PASS D08.5.32: três categorias, cartões, estados vazios, fonte/direção preservadas, equilíbrio e dados rejeitados');
  console.log('PASS D08.5.33: Jhin ADC com Leona/Nautilus, Lee Sin com Ahri, retratos/taxas e relações aliadas explícitas');

  const syntheticGroups=JSON.parse(JSON.stringify(rawStats));
  for(const rows of Object.values(syntheticGroups)) for(const row of rows) {
    row.kind='statistical-demo';
    row.evidence.source={name:'Demonstração sintética local',synthetic:true,authorized:false};
  }
  state.app.mode='demo';
  const demoCards=ctx.cardStats(syntheticGroups,64,'demo');
  assert.equal(demoCards.querySelectorAll('article').length,5);
  assert.equal(demoCards.querySelectorAll('p').filter(node=>node.cls==='d085-matchup-demo-notice').length,0);
  assert.match(demoCards.querySelector('article').title,/sintéticos, sem partidas coletadas/);
  assert(demoCards.querySelectorAll('span').filter(node=>node.cls==='d085-matchup-rate').every(node=>!node.text.includes('Demo')));
  assert.equal(ctx.cardStats(syntheticGroups,64).querySelectorAll('article').length,0);
  assert.equal(ctx.cardStats(rawStats,64,'demo').querySelectorAll('article').length,0);
  state.app.mode='live';
  assert.equal(ctx.cardStats(syntheticGroups,64,'demo').querySelectorAll('article').length,0);

  // Exercise the actual request cache with delayed responses crossing mode changes.
  const cardCacheContext=vm.createContext({state:{app:{mode:'demo'}},championCardRequests:new Map(),currentView:'dashboard',
    api:()=>new Promise(resolve=>cardResponses.push(resolve))});
  const cardResponses=[];
  const cardFunctionStart=source.indexOf('  function preparationChampionCard(');
  vm.runInContext(source.slice(cardFunctionStart,source.indexOf('  function setPreparationMode(',cardFunctionStart))+
    '\nglobalThis.load=preparationChampionCard;',cardCacheContext);
  assert.equal(cardCacheContext.load({id:64}),null);
  cardCacheContext.state.app.mode='live';
  assert.equal(cardCacheContext.load({id:64}),null);
  cardResponses[0]({card:{id:64,stats_scope:'demo',stats:syntheticGroups}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(cardCacheContext.championCardRequests.get(64).card,null,'Resposta Demo anterior descartada');
  cardResponses[1]({card:{id:64,stats_scope:'real',stats:rawStats}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(cardCacheContext.load({id:64}).stats_scope,'real');
  cardCacheContext.state.app.mode='demo';
  const loadingCard=cardCacheContext.load({id:64});
  assert.equal(loadingCard.stats_scope,'demo');
  assert.equal(Object.keys(loadingCard.stats).length,0,'Cache de outro modo não reapresenta números antigos');
  cardResponses[2]({card:{id:64,stats_scope:'real',stats:rawStats}});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(cardCacheContext.championCardRequests.has(64),false,'Resposta com escopo incorreto permite nova consulta');
  const normalGenerated=JSON.parse(JSON.stringify(syntheticGroups));
  for(const rows of Object.values(normalGenerated)) for(const row of rows) {
    row.kind='statistical-local-generated';
    row.evidence.source.catalog='bundled-generated';
    row.context.tier='emerald_plus';
  }
  const normalCards=ctx.cardStats(normalGenerated,64);
  assert.equal(normalCards.querySelectorAll('article').length,5);
  assert(normalCards.querySelectorAll('span').filter(node=>node.cls==='d085-matchup-rate').every(node=>/^\d+,\d+%$/.test(node.text)));
  assert.equal(normalCards.querySelectorAll('details').filter(node=>node.cls==='d085-matchup-origin').length,0);
  assert.match(text(normalCards),/200 partidas · Ranqueada Solo \(Esmeralda\+\)/);
  assert.match(normalCards.querySelector('article').title,/Patch 26.22/);
  assert.equal(normalCards.querySelector('article').querySelectorAll('p').length,1,'Card tem somente linha de título e amostra');
  assert.doesNotMatch(text(normalCards),/DEMONSTRAÇÃO| · Demo|partidas simuladas/);
  assert.equal(ctx.cardStats(normalGenerated,64,'demo').querySelectorAll('article').length,0);
  const badSource=JSON.parse(JSON.stringify(normalGenerated));
  badSource.mesma_rota.forEach(row=>delete row.evidence.source.catalog);
  assert.equal(ctx.cardStats({mesma_rota:badSource.mesma_rota},64).querySelectorAll('article').length,0);
  console.log('PASS D08.5.35: base local na ficha normal, taxas limpas, origem acessível, cache e importação real preservados');

  // Actual generated payload projected exactly like the backend: five distinct cards per column.
  const generatedBatch=JSON.parse(fs.readFileSync('offline-data/demo-matchups-26.22.json','utf8'));
  for(const [ownId,role] of [[202,'ADC'],[164,'TOP']]) {
    const groups={mesma_rota:[],duplas_mesma_rota:[]};
    for(const row of generatedBatch.records.filter(row=>row.champion_id===ownId && row.role===role)) {
      const projected={...row,opponentId:row.opponent_id,kind:'statistical-local-generated',context:row,
        evidence:{games:row.games,wins:row.wins,rate:row.wins/row.games*100,
          source:{synthetic:true,authorized:false,catalog:'bundled-generated'}}};
      groups[row.comparison_type==='lane'?'mesma_rota':'duplas_mesma_rota'].push(projected);
    }
    const before=JSON.stringify(groups);
    // Excess and duplicate rows do not create more than five distinct champions.
    groups.mesma_rota.push(...groups.mesma_rota);
    const rendered=ctx.cardStats(groups,ownId);
    for(const column of rendered.children) assert.equal(column.querySelectorAll('article').length,5);
    for(const [index,column] of rendered.children.entries()) {
      const rates=column.querySelectorAll('span').filter(node=>node.cls==='d085-matchup-rate').map(node=>parseFloat(node.text.replace(',','.')));
      const relevance=column.querySelectorAll('article').map(node=>{
        const id=Number(node.querySelector('img').src.match(/\/(\d+)\.png/)[1]);
        return [...groups.mesma_rota,...groups.duplas_mesma_rota].find(row=>row.opponentId===id).presentation_relevance;
      });
      for(let i=1;i<rates.length;i++) {
        assert(relevance[i]<=relevance[i-1]);
        if(relevance[i]===relevance[i-1]) assert(index===0?rates[i]>=rates[i-1]:rates[i]<=rates[i-1]);
      }
    }
    assert.equal(groups.duplas_mesma_rota.length,5);
    assert.equal(JSON.stringify({...groups,mesma_rota:groups.mesma_rota.slice(0,10)}),before,'Ordenação não modifica o lote');
  }
  console.log('PASS D08.5.37: Jhin/Camille com cinco cards por coluna, ordenação, deduplicação e lote preservado');

  for(const row of active.package.builds) {
    ctx.bulkRender(prep,{...prepSubject(row.champion_id,'',row.role),assetVersion:p15.asset_version,
      championCard:versioned(row.champion_id)},row.id);
    ctx.primaryEquipment(prep);
    const root=prep.querySelectorAll('section').find(node=>node.cls.split(' ').includes('d085-decisive-build'));
    assert(root,row.id);
    const steps=root.querySelectorAll('ol')[0];
    assert.equal(steps.children.length,6,row.id);
    assert.equal(root.querySelectorAll('details').length,0,row.id);
    assert.equal(new Set(steps.querySelectorAll('button').map(node=>node.dataset.itemId)).size,6,row.id);
    assert.doesNotMatch(text(root),/Ver alternativas|Rota [234]|Sugestão editorial|Calçados Mágicos/,row.id);
  }
  console.log('PASS D08.5.114: apresentação principal atual em 820 variantes/173 campeões, seis itens únicos e sem menus de rotas');

})().catch(error => { console.error(error); process.exitCode = 1; });







