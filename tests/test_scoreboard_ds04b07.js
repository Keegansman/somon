'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const src=fs.readFileSync('web/app.js','utf8'), start=src.indexOf('  function clearHomeMatches() {'), end=src.indexOf('  function selectedRiotProfile(accounts)',start);
function element(tag,cls='',text=''){return {tag,cls,text,children:[],attrs:{},handlers:{},style:{},dataset:{},classList:{add(){},remove(){},toggle(){}},append(...x){this.children.push(...x)},replaceChildren(...x){this.children=x},setAttribute(k,v){this.attrs[k]=v},getAttribute(k){return this.attrs[k]},removeAttribute(){},addEventListener(k,fn){this.handlers[k]=fn},showModal(){this.open=true},close(){this.open=false},remove(){this.removed=true},focus(){}};}
const nodes=new Map(), body=element('body'); function $(id){if(!nodes.has(id))nodes.set(id,element('div'));return nodes.get(id);}
const ctx=vm.createContext({element,$,document:{body},setText(){},championPortrait(){return element('span')},clearTimeout(){},setTimeout(){return 1},api(){throw Error('unexpected request')},Date,Number,String,Array,Object,Math});
vm.runInContext(`let homeMatchProfile='a',homeMatchSerial=0,homeMatchData={matches:[{profile_id:'a',match_id:'BR1_1',champion:'Ahri',result:'win'}]},homeMatchLoading=false,homeMatchTimer=null,currentView='home',riotAccounts={};
let homeDetails={'BR1_1':{scoreboard:{participants:[{team:100,selected:true,champion:'Ahri',item_slots:[0,0,0,0,0,0],spells:[4],damage:500,kills:1,deaths:1,assists:2},{team:200,selected:false}]}}},homeDetailsState='ready',homeDetailsTimer=null,homeDetailsSerial=0,homeDetailsRequested='',homeExpandedMatch=null,homeScoreboard=null,homeScoreboardSerial=0;
let homeFullHistory=null,homeBackfill=null,homeBackfillTimer=null,homeFullHistoryAt=0;
let roleNames={};function selectedRiotProfile(){return {id:'a'}} function renderHomeAggregates(){} function clearHomeRank(){} function loadHomeRank(){}
${src.slice(start,end)}
globalThis.h={openHomeScoreboard,clearHomeMatches};`,ctx);
ctx.h.openHomeScoreboard({match_id:'BR1_1',champion:'Ahri',result:'win'});
const dialog=$('home-match-modal'); assert.equal(dialog.open,true);
const content=$('home-match-body').children[0]; assert.equal(content.children.length,2);
const player=content.children[0].children[1].children[2].children[0];
assert.match(player.cls,/is-selected/);
assert.equal(player.children[5].children[0].children.length,7);
$('home-match-close').onclick(); assert.equal(dialog.open,false); assert.equal(dialog.removed,undefined);
ctx.h.openHomeScoreboard({match_id:'BR1_1'}); assert.equal($('home-match-modal'),dialog);ctx.h.clearHomeMatches();assert.equal(dialog.open,false);assert.equal($('home-match-body').children.length,0);
console.log('PASS placar: modal estático, equipes, destaque, fechamento e troca de perfil');
