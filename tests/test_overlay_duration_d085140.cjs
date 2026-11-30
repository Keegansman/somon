'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const html=fs.readFileSync('web/index.html','utf8'),source=fs.readFileSync('web/app.js','utf8');
const input=html.match(/<input[^>]*id="overlay-duration"[^>]*>/)[0];
assert.match(input,/min="2"/);assert.match(input,/max="8"/);assert.match(input,/step="1"/);
const start=source.indexOf('  function updateRangeOutputs()'),end=source.indexOf('\n  function ',start+10);
const nodes={};const $=id=>nodes[id]??={value:'20',style:{},classList:{toggle(){}},setAttribute(){}};
const outputs={};let renders=0;
const context={$,Number,String,Math,setText:(id,value)=>outputs[id]=value,renderOverlayStudio:()=>renders++};
vm.createContext(context);vm.runInContext(source.slice(start,end),context);
for(const seconds of [2,6,7,8]){
 $('overlay-duration').value=String(seconds);vm.runInContext('updateRangeOutputs()',context);
 assert.equal(outputs['overlay-duration-output'],`${seconds} segundos`);
 assert.equal($('overlay-duration').value,String(seconds),'display must not overwrite saved duration');
}
assert.equal(renders,4);
console.log('PASS D08.5.140: existing slider supports 2–8 seconds; 6/7/8-second labels and preview refresh preserve selected values offline.');
