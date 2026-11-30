'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),start=source.indexOf('  function evolutionMatchId('),end=source.indexOf('  function renderEvolutionExplorer(',start);
const calls=[],nodes=[];
function element(tag,cls='',text='') {const n={tag,cls,textContent:text,children:[],attrs:{},handlers:{},style:{},hidden:false,classList:{add(){},remove(){}},append(...v){this.children.push(...v)},replaceChildren(...v){this.children=v},setAttribute(k,v){this.attrs[k]=String(v)},getAttribute(k){return this.attrs[k]},addEventListener(k,v){this.handlers[k]=v},getBoundingClientRect(){return {left:0,right:600,top:0,bottom:400,width:600,height:150}}};nodes.push(n);return n;}
const dialog=element('dialog');dialog.querySelector=()=>dialog.children.find(x=>x.cls==='evo-match-tooltip')||null;
const ctx=vm.createContext({element,document:{createElementNS:(_,tag)=>element(tag)},$:()=>dialog,selectedRiotProfile:()=>({id:'a'}),riotAccounts:{},evoExplorerProfile:'a',openHomeScoreboard:(row,opts)=>calls.push({row,opts}),championPortrait:()=>element('img'),homeMatchQueue:()=> 'Solo/Duo',homeMatchDuration:()=> '30:00',homeMatchDate:()=> '01/01/2026',homeMatchKda:()=> '4,0 KDA',roleNames:{MIDDLE:'Meio'},Number,String,Math});
vm.runInContext(source.slice(start,end)+';globalThis.test={evolutionGraph,evolutionTooltip,evolutionOpenMatch}',ctx);
const points=Array.from({length:200},(_,i)=>({match_id:`BR1_${i+1}`,champion:'Ahri',result:i%2?'win':'loss',date:'2026-01-01',kills:4,deaths:2,assists:4,kda:4,moving:60,window_wins:3,queue_id:420,role:'MIDDLE'}));
const graph=ctx.test.evolutionGraph('Taxa',points,'moving',{}),viewport=graph.children.find(n=>n.cls==='evo-graph-viewport'),svg=viewport.children.find(n=>n.tag==='svg'),overlay=svg.children.find(n=>n.cls==='evo-graph-overlay'||n.attrs.class==='evo-graph-overlay');
svg.getBoundingClientRect=()=>({left:0,right:2464,top:0,bottom:250,width:2464,height:250});
overlay.handlers.pointermove({clientX:2448});overlay.handlers.click({clientX:2448});assert.equal(calls[0].row.match_id,'BR1_200');assert.equal(calls[0].opts.cacheOnly,true);assert.equal(calls[0].opts.profileId,'a');
const tooltip=dialog.querySelector('.evo-match-tooltip');assert(tooltip.children.some(x=>String(x.textContent).includes('3V / 2D')));assert(tooltip.children.some(x=>String(x.textContent).includes('encerra')));
const dot=svg.children.find(n=>n.attrs.class==='evo-graph-point');dot.handlers.focus();dot.handlers.keydown({key:'Enter',preventDefault(){}});assert.equal(calls[1].row.match_id,'BR1_1');
ctx.test.evolutionOpenMatch({...points[0],match_id:null});assert.equal(calls.length,2);
ctx.evoExplorerProfile='b';ctx.test.evolutionOpenMatch(points[0]);assert.equal(calls.length,2);
const kda=ctx.test.evolutionGraph('KDA',[{...points[0],kda:35,aggregate_kda:4}],'kda',{});const kdot=kda.children.find(n=>n.cls==='evo-graph-viewport').children[0].children.find(n=>n.attrs.class==='evo-graph-point');kdot.handlers.focus();assert(tooltip.children.some(x=>String(x.textContent).includes('acima de 20')));
ctx.evoExplorerProfile='a';
svg.getBoundingClientRect=()=>({left:-600,right:1864,top:0,bottom:250,width:2464,height:250});
const scrolledX=-600+42+100*(2448-42)/199;
overlay.handlers.pointermove({clientX:scrolledX});overlay.handlers.click({clientX:scrolledX});assert.equal(calls.at(-1).row.match_id,'BR1_101');
for(const count of [20,50,100,200]){
  const frame=ctx.test.evolutionGraph('Taxa',points.slice(0,count),'moving',{}).children.find(n=>n.cls==='evo-graph-viewport');
  const image=frame.children[0],geometry=image.attrs.viewBox.split(' ').map(Number),hits=image.children.filter(n=>n.attrs.class==='evo-graph-point');
  assert.equal(image.attrs.preserveAspectRatio,'xMidYMid meet');assert.equal(geometry[3],250);assert.equal(hits.length,count);assert(hits.every(dot=>dot.attrs.r==='4'));
  if(count>50)assert.equal(image.style.minWidth,`${geometry[2]}px`);else assert.equal(image.style.minWidth,undefined);
  image.getBoundingClientRect=()=>({left:100,top:0,width:500,height:250,right:600,bottom:250});
  const scale=Math.min(500/geometry[2],250/geometry[3]),right=geometry[2]-16,clientX=100+(500-geometry[2]*scale)/2+right*scale;
  const surface=image.children.find(n=>n.attrs.class==='evo-graph-overlay');surface.handlers.pointermove({clientX});surface.handlers.click({clientX});
  assert.equal(calls.at(-1).row.match_id,`BR1_${count}`);
}
console.log('PASS interação: pontos próximos, janela móvel, placar em cache, teclado, perfil e KDA limitado');


