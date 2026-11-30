const fs=require('fs'),vm=require('vm'),assert=require('assert');
const src=fs.readFileSync('web/app.js','utf8');
const snippet=src.slice(src.indexOf('  function preparationAvailableBuilds(items)'),src.indexOf('  function preparationItemDraft('));
const context={}; vm.createContext(context);vm.runInContext(snippet+'\nthis.select=preparationAvailableBuilds;',context);
const rows=Array.from({length:12},(_,i)=>({core_ids:[i+1],starter_ids:[],boots_ids:[]}));
assert.equal(context.select(rows).length,12);
rows.push({core_ids:[1],starter_ids:[],boots_ids:[]});assert.equal(context.select(rows).length,12);
assert.match(src,/preview\.complete_builds/);assert.match(src,/Ordem de compra não informada/);
console.log('PASS seleção sem limite de quatro, deduplicação e cartões locais (fixture simulada)');
