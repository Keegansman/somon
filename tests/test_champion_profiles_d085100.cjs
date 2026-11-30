'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8'),data=JSON.parse(fs.readFileSync('web/champion-profiles.json','utf8'));
const pointer=fs.readFileSync('offline-data/current.txt','utf8').trim();
const roster=JSON.parse(fs.readFileSync('offline-data/'+pointer,'utf8')).champions;
function cut(start,end){const a=src.indexOf(start),b=src.indexOf(end,a);assert.ok(a>=0&&b>a);return src.slice(a,b);}
function element(tag,className='',textContent=''){
 return {tag,className,textContent,dataset:{},attrs:{},children:[],append(...nodes){this.children.push(...nodes)},setAttribute(key,value){this.attrs[key]=value}};
}
const context={element,championPortrait:(player,cls)=>element('span',cls,player.champion||'')};vm.createContext(context);
vm.runInContext(cut('  function validatedChampionProfiles(', '  function loadTabChampionProfiles(')+
 cut('  function tabProfilePace(', '  function renderSmartTab(')+
 'globalThis.validate=validatedChampionProfiles;globalThis.render=tabProfilePlan;globalThis.heading=tabProfileHeading;',context);
const accepted=context.validate(data),ids=roster.map(row=>String(row.id)).sort();
assert.deepEqual(Object.keys(accepted.champions).sort(),ids,'frontend accepts every active local champion');
const text=node=>node.textContent+' '+node.children.map(text).join(' ');
for(let i=0;i<roster.length;i++){
 const row=roster[i],profile=accepted.champions[row.id],enemy=accepted.champions[roster[(i+1)%roster.length].id];
 assert.equal(profile.name,row.name);assert.ok(['early','mid','late'].includes(profile.phase));
 for(const field of ['threat','window','strength','weakness','power_spike'])assert.equal(profile[field],data.champions[row.id][field]);
 const view=context.render([profile,enemy]),body=text(view);
 for(const value of [profile.name,enemy.name,profile.strength,profile.weakness,profile.power_spike,enemy.threat,enemy.window,enemy.power_spike])assert.ok(body.includes(value),'rendered content '+row.name);
 assert.match(context.heading([profile,enemy]).children[1].title,/Leitura por perfis dos campeões · sem estatísticas/);
 assert.doesNotMatch(body,/undefined|Ficha indisponível/);
}
const original=JSON.parse(fs.readFileSync('tests/fixtures/champion-profiles-d08599.json','utf8'));
for(const [id,profile] of Object.entries(original.champions)){const {comp,...previous}=data.champions[id];assert.deepEqual(previous,profile,'original profile '+id);}
console.log(`PASS D08.5.100: ${roster.length}/${roster.length} frontend profiles accepted and rendered, canonical names, complete fields and original 24 preserved.`);
