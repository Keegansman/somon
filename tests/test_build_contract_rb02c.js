'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const source=fs.readFileSync('web/app.js','utf8'),start=source.indexOf('  function preparationStatistics('),end=source.indexOf('  function preparationExplanation(',start);
function element(tag,cls='',text=''){return {tag,cls,text,children:[],append(...items){this.children.push(...items)}}}
const ctx=vm.createContext({element,numeric:x=>typeof x==='number'&&Number.isFinite(x)?x:null,numberText:n=>String(n),Number});
vm.runInContext(source.slice(start,end)+';globalThis.stats=preparationStatistics;',ctx);
const published=ctx.stats({sample_games:100,wins:null,pick_rate:.1,published_win_rate:.5263});assert.equal(published.children[0].children[0].text,'52,63%');assert.equal(published.children[0].children[1].text,'vitória · publicada');
const legacy=ctx.stats({sample_games:100,wins:60,pick_rate:.1});assert.equal(legacy.children[0].children[0].text,'60%');
const absent=ctx.stats({sample_games:null,wins:null,pick_rate:null,published_win_rate:null});assert.equal(absent.children[0].children[0].text,'—');assert.equal(absent.children[2].children[0].text,'—');
console.log('PASS RB-02C: taxa publicada, estatísticas ausentes e cache anterior');
