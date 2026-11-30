'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),cut=(a,b)=>source.slice(source.indexOf(a),source.indexOf(b,source.indexOf(a)));
const nodes=new Map(),calls=[];
function node(id){if(!nodes.has(id))nodes.set(id,{value:'',children:[],open:false,setAttribute(){},focus(){this.focused=true},scrollIntoView(){this.scrolled=true}});return nodes.get(id)}
const own={self:true,champion_id:58,champion:'Renekton',role:'SUPPORT',observed_role:'TOP'},ally={champion_id:64,champion:'Lee Sin',role:'JUNGLE'},enemy={champion_id:103,champion:'Ahri',role:'MID'};
const ctx=vm.createContext({$:node,console,Map,Array,Number,Boolean,Object,JSON,players:{ally:[own,ally],enemy:[enemy]},calls,
 currentMatchPanel:()=>ctx.fresh?{}:null,playersCurrent:()=>ctx.fresh,observedPlayers:side=>ctx.players[side],playerChampion:p=>p?.champion,quickBuildChampion:p=>p?.champion_id?{id:p.champion_id,name:p.champion}:null,
 retainedMatchReading:()=>null, renderMatchStage:()=>"match", d07ExampleRoster:side=>ctx.players[side],showView(view){calls.push(['show',view]);ctx.currentView=view},setPreparationGalleryOpen(value){calls.push(['gallery',value])},
 setPreparationFollowing(value){ctx.follow=value;calls.push(['follow',value])},setPreparationMode(mode){node('preparation-mode').value=mode;ctx.mode=mode;vm.runInContext('tabPreparationContext=null',ctx)},
 fillPreparationChampions(){calls.push(['catalog'])},invalidatePreparationPreview(){calls.push(['invalidate'])},loadPreparationRoles(){calls.push(['roles'])},renderSmartTab(){},renderPurchaseGuide(){calls.push(['components'])}});
vm.runInContext(`let tabBuildPick=null,tabPreparationPick=null,tabPreparationContext=null,d07TabSession='one',d07SelectedRole='',d07DemoPlanScene='matchup';
 let quickBuildChampions=[];let preparationCatalog=[{id:58,name:'Renekton'},{id:64,name:'Lee Sin'},{id:103,name:'Ahri'}],preparationAutoAttempt='',preparationApplying=false,preparationPlanning=false;
 const d07TabRoles=['TOP','JUNGLE','MID','ADC','SUPPORT'],preparationRoles=d07TabRoles,preparationBuildPreferences=new Map([[58,'SUPPORT']]);let quickBuildCatalog=null;
 ${cut('  function tabBuildChampionId(', '  function d07EquipmentValue(')}
 ${cut('  function preparationEditorialRole(', '  function renderPreparationQuickBuild(')}
 ${cut('  function fillPreparationChampions(', '  async function loadPreparationCatalog(')}
 ${cut('  function manualPreparationSelection(', '  async function refreshPreparationCache(')}
 globalThis.api={open:openTabPreparation,subject:tabPreparationSubject,self(){selectTabBuild({...players.ally[0],role:players.ally[0].observed_role},0)},ally(){selectTabBuild(players.ally[1],1)},enemy(){tabPreparationPick={side:'enemy',index:0,id:103};tabBuildPick=null},manual(){manualPreparationSelection('preparation-champion')},context(){return tabPreparationContext},role(id,mode){return preparationEditorialRole(id,mode,'')},cold(){preparationCatalog=[];fillPreparationChampions([])},accept(rows){fillPreparationChampions(rows)},reset(){tabPreparationPick=null;tabBuildPick=null},session(v){d07TabSession=v}};
`,ctx);
ctx.connected=true;ctx.stopped=false;ctx.currentView='dashboard';ctx.fresh=true;ctx.state={app:{mode:'live',match_session:'one'},snapshot:{map_number:11,game_mode:'CLASSIC'},draft_plan_catalog:{plans:[]}};
ctx.renderPreparationMode=()=>{const id=Number(node('preparation-champion').value),role=ctx.api.role(id,node('preparation-mode').value).role;node('preparation-role').value=role;calls.push(['render',id,node('preparation-mode').value,role])};
function expect(id,mode,role){ctx.api.open();assert.equal(node('preparation-champion').value,String(id));assert.equal(node('preparation-mode').value,mode);assert.equal(node('preparation-role').value,role);assert.deepEqual(calls.filter(c=>c[0]==='render').at(-1),['render',id,mode,role]);assert.equal(ctx.follow,false)}
const original=JSON.stringify(ctx.players),prefs=vm.runInContext('JSON.stringify([...preparationBuildPreferences])',ctx);
expect(58,'RIFT','TOP');assert.equal(ctx.api.role(58,'RIFT').roleOrigin,'observed');
ctx.api.cold();assert.equal(node('preparation-champion').value,'58','catálogo frio não perde o campeão solicitado');ctx.api.accept([{id:58,name:'Renekton'}]);assert.equal(node('preparation-champion').value,'58');
ctx.currentView='dashboard';ctx.api.ally();expect(64,'RIFT','JUNGLE');
ctx.currentView='dashboard';ctx.api.enemy();expect(103,'RIFT','MID');
ctx.currentView='dashboard';ctx.api.self();expect(58,'RIFT','TOP');assert.equal(node('live-purchase-components').open,false);assert.equal(node('tab-own-purchase').focused,true);assert.equal(node('tab-quick-build-details').open,false);
ctx.state.snapshot={map_number:12,game_mode:'KIWI'};ctx.api.enemy();expect(103,'ARAM','ARAM');
ctx.state.app.mode='demo';ctx.state.app.match_session='irrelevant';ctx.api.session('demo:matchup');ctx.state.snapshot={map_number:11,game_mode:'CLASSIC'};ctx.state.client_session={available:true,fresh:true,phase:'ChampSelect'};ctx.api.ally();expect(64,'RIFT','JUNGLE');assert.equal(ctx.api.context().demo,true);ctx.state.client_session=null;
ctx.api.manual();assert.equal(ctx.api.context(),null);assert.equal(ctx.api.role(58,'RIFT').role,'SUPPORT','preferência manual anterior preservada');
ctx.state.app.mode='live';ctx.state.app.match_session='new';ctx.api.enemy();expect(58,'RIFT','TOP','sessão anterior não reaproveita o adversário');
ctx.fresh=false;assert.equal(ctx.api.subject(),null);const before=node('preparation-champion').value;ctx.api.open();assert.equal(node('preparation-champion').value,before,'sem leitura atual não inventa um contexto');
assert.equal(JSON.stringify(ctx.players),original);assert.equal(vm.runInContext('JSON.stringify([...preparationBuildPreferences])',ctx),prefs);
console.log('PASS D08.5.78: própria/aliado/adversário, rota observada acima da preferência, ARAM/KIWI, Demo, carregamento automático, foco, sessão/leitura e planos preservados.');
