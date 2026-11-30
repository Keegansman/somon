const fs = require('fs');
const vm = require('vm');
const assert = require('assert');
const code = fs.readFileSync('web/app.js', 'utf8');
const part = code.slice(code.indexOf('  let coachContextKey ='), code.indexOf('  function renderSnapshot()'));
const nodes = {};
let rebuilds = 0;
function node(text = '') { return {text, children: [], append(...v) { this.children.push(...v); }, replaceChildren() { this.children = []; rebuilds++; }}; }
const context = {state: {server_time: 100, app: {mode:'live',connection:'connected',last_read_at:100,performance:{cpu_percent:1,memory_mb:20}},
 snapshot:{player:{abilities:[{slot:'Q',name:'Orbe',level:2}],items_available:true,items:[{id:1,name:'Item'}]}, samples:[{time:10,cs:1,gold:50,level:1,kills:0,deaths:0,assists:0},{time:20,cs:5,gold:80,level:2,kills:1,deaths:0,assists:0}]},
 coach_reference:{items:[{id:1,description:'Efeito local'}],alternatives:[{items:['Item A'],sample_games:25}],source:'Fonte',patch:null}},
 connected:true,stopped:false, $: id => nodes[id] ||= node(), setText:(id,text) => { (nodes[id] ||= node()).text=text; },
 element:(_tag,_cls,text) => node(text), numberText:n=>String(n),clock:n=>String(n),console};
context.currentMatchPanel=()=>({inventory:context.state.snapshot?.player?.items || [],build:[]});
vm.createContext(context);
vm.runInContext(part + '\nthis.render = renderCoachContext;', context);
context.render();
assert.equal(nodes['coach-context-status'].text, 'Dados atuais');
assert.match(JSON.stringify(nodes['coach-abilities']), /Orbe/);
assert.match(JSON.stringify(nodes['coach-observed-items']), /Efeito local/);
assert.match(nodes['coach-observed-trend'].text, /Farm: 1 → 5/);
assert.match(JSON.stringify(nodes['coach-build-options']), /patch da build não confirmado/);
assert.match(nodes['coach-resource-usage'].text, /CPU 1%/);
const count = rebuilds; context.render(); assert.equal(rebuilds,count);
context.state.server_time=106; context.render();
assert.equal(nodes['coach-context-status'].text,'Sem leitura atual');
assert.doesNotMatch(JSON.stringify(nodes['coach-abilities']),/Orbe/);
context.state.server_time=100; context.state.app.mode='demo'; context.state.app.connection='demo'; context.state.demo_summary={completed:false}; context.render();
assert.equal(nodes['coach-context-status'].text,'Dados simulados');
assert.doesNotMatch(JSON.stringify(nodes['coach-build-options']), /Item A/);
context.state.demo_summary.completed=true; context.render();
assert.equal(nodes['coach-context-status'].text,'Sem leitura atual');
context.connected=false; context.render();
assert.equal(nodes['coach-context-status'].text,'Sem leitura atual');
console.log('Coach interface: dados simulados, atualização incremental e desconexão OK');
