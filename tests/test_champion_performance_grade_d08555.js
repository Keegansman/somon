'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8');
const context=vm.createContext({});
vm.runInContext(source.slice(source.indexOf('  function championPerformanceGrade('),source.indexOf('  function homeChampionKda(')),context);
const grade=entry=>context.championPerformanceGrade(entry);
const sample=(count,wins,kills=4*count,deaths=2*count,assists=8*count)=>({count,wins,kills,deaths,assists,kda:deaths?(kills+assists)/deaths:null});
for(const count of [0,1,2]){const result=grade(sample(count,count));assert.equal(result.label,'—');assert.equal(result.score,null);assert.match(result.tooltip,/mínimo 3/);}
for(const count of [3,4]){const result=grade(sample(count,count,1000,0,1000));assert.ok(result.score<=77);assert.equal(result.provisional,true);assert.match(result.tooltip,/provisória.*teto A\+/);}
const perfect=sample(1000,1000),snapshot=JSON.stringify(perfect);
assert.equal(grade(perfect).label,'S+');assert.equal(grade(perfect).score,100);
assert.deepEqual(grade(perfect),grade({...perfect}));assert.equal(JSON.stringify(perfect),snapshot);
assert.ok(grade(sample(15,15)).score>grade(sample(5,5)).score);
assert.equal(grade(sample(20,0,0,20,0)).label,'D');
const zero=grade(sample(20,10,0,0,0)),bounded=grade(sample(20,10,40,0,20));
assert.ok(Number.isFinite(bounded.score));assert.ok(bounded.score>zero.score);assert.match(bounded.tooltip,/uma morte virtual por partida/);
assert.equal(grade({...sample(5,3),kdaAvailable:false}).score,null);
assert.equal(grade({...sample(5,3),kills:null}).score,null);
assert.equal(grade(sample(5,6)).score,null);
const expected=score=>score>=90?'S+':score>=84?'S':score>=78?'S-':score>=72?'A+':score>=66?'A':score>=60?'A-':score>=52?'B+':score>=44?'B':score>=35?'C':'D';
const labels=new Set();
for(let wins=0;wins<=1000;wins+=5)for(const ratio of [0,1,2,3,4,5,20]){
 const result=grade(sample(1000,wins,ratio*1000,1000,0));
 assert.ok(result.score>=0 && result.score<=100);assert.equal(result.label,expected(result.score));labels.add(result.label);
}
assert.equal(labels.size,10);
const entries=[{name:'Insuficiente',...sample(2,2)},{name:'Forte',...sample(20,18)},{name:'Fraco',...sample(20,2)},{name:'Parcial',...sample(20,20),kdaAvailable:false}];
assert.equal(context.homeChampionOrder(entries,'grade')[0].name,'Forte');
assert.equal(context.homeChampionOrder(entries,'grade')[1].name,'Fraco');
console.log('PASS D08.5.55: função pura/determinística, dez selos, amostra insuficiente/provisória, alto volume, zero mortes, placar parcial e ordenação.');

