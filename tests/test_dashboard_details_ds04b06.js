'use strict';
const assert = require('node:assert/strict'), fs = require('node:fs'), vm = require('node:vm');
const source = fs.readFileSync('web/app.js','utf8');
const start = source.indexOf('  function clearHomeMatches() {');
const end = source.indexOf('  function selectedRiotProfile(accounts)',start);
function element(tag,cls='',text='') { return {tag,cls,text,dataset:{},classList:{add(){},toggle(){},remove(){}},children:[],attrs:{},handlers:{},style:{},showModal(){this.open=true},close(){this.open=false},append(...items){this.children.push(...items)},replaceChildren(...items){this.children=items},setAttribute(k,v){this.attrs[k]=v},getAttribute(k){return this.attrs[k]},removeAttribute(){},addEventListener(k,fn){this.handlers[k]=fn},focus(){}}; }
const nodes = new Map(); function $(id){if(!nodes.has(id)) nodes.set(id,element('div'));return nodes.get(id);}
const ctx=vm.createContext({element,$,document:{documentElement:{},querySelectorAll(){return []}},setText(){},championPortrait(){return element('span')},clearTimeout(){},setTimeout(){return 1},api(){return new Promise(()=>{})},Date,Number,String,Array,Object});
vm.runInContext(`let homeMatchProfile='a',homeMatchSerial=0,homeMatchData={matches:[{profile_id:'a',match_id:'BR1_1',champion:'Ahri',result:'win',kills:3,deaths:1,assists:2,patch:'14.1.1'}]},homeMatchLoading=false,homeMatchTimer=null,currentView='home',riotAccounts={};
let homeDetails={'BR1_1':{item_slots:[1001,0,null,2003,0,0],trinket:3340,damage:1000}},homeDetailsState='ready',homeDetailsTimer=null,homeDetailsSerial=0,homeDetailsRequested='',homeExpandedMatch=null,homeScoreboard=null,homeScoreboardSerial=0;
let roleNames={};function selectedRiotProfile(){return {id:'a'}} function renderHomeAggregates(){} function clearHomeRank(){} function loadHomeRank(){}
${source.slice(start,end)}
globalThis.render=renderHomeMatches;`,ctx);
ctx.render(); const list=$('home-match-list');
assert.equal(list.children.length,1); const button=list.children[0];
assert.equal(button.tag,'button'); assert.equal(button.attrs['aria-expanded'],'false');
const detail=button.children[3], slots=detail.children.find(node=>node.cls==='dv-final-items');
assert.equal(slots.children.length,7); assert.match(slots.children[0].children[0].src,/match-item\/14\.1\/1001\.png$/);
assert.equal(slots.children[1].children.length,0); assert.match(slots.children[6].cls,/trinket/);
button.handlers.click(); assert.equal(list.children.length,1); assert.equal(button.attrs['aria-expanded'],'true');
assert.equal($('home-match-modal').open,true);
assert.match($('home-match-body').children[0].text,/Carregando placar completo/);
$('home-match-close').onclick(); assert.equal(list.children.length,1);assert.equal($('home-match-modal').open,false);
console.log('PASS builds, slots, amuleto e abertura do modal sem expansão inline');
