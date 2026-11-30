'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8');
const start=source.indexOf('  function homePrimaryRole('),end=source.indexOf('  function homeMatchQueue(',start);
assert(start>=0 && end>start);
const nodes=new Map();
function $(id){if(!nodes.has(id))nodes.set(id,{hidden:false,textContent:'',attrs:{},setAttribute(k,v){this.attrs[k]=v}});return nodes.get(id);}
const context=vm.createContext({$,setText:(id,value)=>{$(id).textContent=value},Array,Map,Object,Math});
vm.runInContext(`let riotAccounts={selected_id:'a',profiles:[{id:'a'}]},homeMatchProfile='a',homeMatchData=null,homeMatchLoading=false;
function selectedRiotProfile(accounts){return accounts.profiles.find(p=>p.id===accounts.selected_id)||null}
${source.slice(start,end)}
globalThis.h={homePrimaryRole,refreshHomeProfileRole,setRows(rows){homeMatchData={matches:rows}},select(id){riotAccounts.selected_id=id},loading(){homeMatchData=null;homeMatchLoading=true}};`,context);
const {h}=context, row=(role,queue=420,profile='a')=>({profile_id:profile,completed:true,role,queue_id:queue});
let rows=[row('JUNGLE'),row('JUNGLE',440),row('MIDDLE'),row('TOP',450),row('TOP',430),row('TOP',420,'b'),row('INVALID'),{...row('TOP'),completed:false}];
let result=h.homePrimaryRole(rows,'a'); assert.equal(result.name,'Selva'); assert.equal(result.total,3); assert.equal(result.percent,67);
assert.equal(h.homePrimaryRole([row('TOP'),row('TOP')],'a').state,'insufficient');
assert.equal(h.homePrimaryRole([row('TOP'),row('TOP'),row('MIDDLE'),row('MIDDLE')],'a').state,'tie');
assert.equal(h.homePrimaryRole([row('TOP',450),row('MIDDLE',430)],'a').total,0);
h.setRows(rows);h.refreshHomeProfileRole();assert.equal($('home-role-name').textContent,'Selva');assert.match($('home-role-sample').textContent,/50% · 4 partidas/);assert.equal($('home-role-icon').hidden,false);
h.select('b');h.refreshHomeProfileRole();assert.equal($('home-role-name').textContent,'Indisponível');assert.equal($('home-role-icon').hidden,true);
h.select('a');h.loading();h.refreshHomeProfileRole();assert.equal($('home-role-name').textContent,'Calculando…');
console.log('PASS função: filas oficiais, amostra, empate e troca de perfil');
