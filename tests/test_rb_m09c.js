const fs=require('fs'),vm=require('vm'),assert=require('assert');
const src=fs.readFileSync('web/app.js','utf8');
const code=src.slice(src.indexOf('  function editorialOptions(preview)'),src.indexOf('  function editorialMatchingRunePage('));
const pack=JSON.parse(fs.readFileSync('.work/rb_m09c/builds-26.22-lote01-editorial.json','utf8'));
const ctx={preparationMode:p=>p?.mode||'RIFT'};vm.createContext(ctx);vm.runInContext(code+'\nthis.options=editorialOptions;',ctx);
const expected={'56:JUNGLE':2,'106:JUNGLE':1,'82:TOP':1,'103:MID':2,'222:ADC':1,'412:SUPPORT':1};
for(const [key,n] of Object.entries(expected)){
 const [champ,role]=key.split(':'), preview={champion:{id:Number(champ)},role,mode:'RIFT',complete_builds:pack.builds};
 const rows=ctx.options(preview); assert.equal(rows.length,n);
 for(const row of rows){const original=pack.builds.find(r=>r.id===row.id);assert.deepEqual(Array.from(row.runes),original.runes.slice(0,6));assert.deepEqual(Array.from(row.shards),original.runes.slice(6));assert.equal(row.patch,'26.22');assert.equal(row.win_rate,null);}
}
assert.equal(ctx.options({champion:{id:1},role:'MID',mode:'RIFT',complete_builds:pack.builds}).length,0);
console.log('PASS pacote real: campeão, função, seis runas e fragmentos separados');
