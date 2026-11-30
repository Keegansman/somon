const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/app.js', 'utf8');
function slice(a, b) { const start=source.indexOf(a), end=source.indexOf(b,start); assert(start>=0 && end>start); return source.slice(start,end); }
class Node {
  constructor(tag, cls='', text='') { Object.assign(this,{tag,cls,text,children:[],handlers:{},attrs:{},style:{},hidden:false,isConnected:true}); }
  append(...nodes) { this.children.push(...nodes); }
  addEventListener(event, fn) { (this.handlers[event] ||= []).push(fn); }
  setAttribute(key,value) { this.attrs[key]=value; }
  fire(event) { for (const fn of this.handlers[event] || []) fn(); }
}
const timers=[];
const context = {
  element:(tag,cls,text)=>new Node(tag,cls,text),
  window:{setTimeout:(fn,ms)=>{timers.push({fn,ms});}},
  EDITORIAL_CUSTOM_NAMES:new Map(), EDITORIAL_NAMES:{6698:'Hidra Profana'}, preparationPreview:null,
};
vm.createContext(context);
vm.runInContext(slice('  function gameAsset(value)', '  function purchaseOverlayControls()'),context);
vm.runInContext(slice('  function finalBuildEntries(', '  function changePreparationItem('),context);

assert.equal(context.gameAsset('/assets/game/item/6698.png'),'/assets/game/item/6698.png');
assert.equal(context.gameAsset('https://bad.example/6698.png'),null);
const imageFor = frame => frame.children.find(node=>node.tag==='img');
const frame = context.gameIcon('/assets/game/item/6698.png','Hidra Profana');
const image=imageFor(frame), fallback=frame.children[0];
assert.equal(image.src,'/assets/game/item/6698.png');
assert.equal(image.alt,'Hidra Profana');
image.fire('error');
assert.equal(image.src,'/assets/game/match-item/current/6698.png');
assert.equal(image.hidden,false); assert.equal(image.loading,'eager'); assert.equal(image.style.visibility,'hidden');
assert.equal(fallback.hidden,false);
image.fire('load');
assert.equal(image.hidden,false); assert.equal(image.style.visibility,''); assert.equal(fallback.hidden,true);

const missing=context.gameIcon('/assets/game/item/999999.png','Ausente');
const missingImage=imageFor(missing);
missingImage.fire('error'); missingImage.fire('error');
assert.equal(missing.children[0].hidden,false); assert.equal(missingImage.hidden,true);
assert.equal(timers.length,1); timers[0].fn();
assert.equal(missingImage.src,'/assets/game/item/999999.png?retry=1');
missingImage.fire('error'); assert.equal(missingImage.src,'/assets/game/match-item/current/999999.png');
const rune=context.gameIcon('/assets/game/perk/8010.png','Conquistador');
imageFor(rune).fire('error');
assert.equal(imageFor(rune).src,'/assets/game/perk/8010.png');
assert.equal(context.gameIcon('https://bad.example/1.png','X').children.length,1);

// The same resolution is used by starter, boots, core, complementary and
// situational items, irrespective of whether the entry is OP.GG or editorial.
for (const id of [1101, 2003, 3047, 6698, 6696, 6699, 3036, 3156, 3111]) {
  const icon=context.gameIcon(`/assets/game/item/${id}.png`,`Item ${id}`);
  const img=imageFor(icon);
  img.fire('error');
  assert.equal(img.src,`/assets/game/match-item/current/${id}.png`);
  img.fire('load');
  assert.equal(icon.children[0].hidden,true);
  assert.equal(img.style.visibility,'');
}

for (const items of [{boots:[3047],core:[6698,6696,6699]}, {boots:[3047],core:[6698,6696,6699],complement:[3036,3156]}]) {
  const slots=context.renderFinalBuildSlots(context.finalBuildEntries(items),()=>Promise.resolve());
  assert.equal(slots.children.length,6);
  for (const slot of slots.children.filter(node=>node.cls.includes('preparation-item'))) {
    const icon=slot.children.find(node=>node.cls?.includes('game-icon'));
    assert.match(imageFor(icon).src,/^\/assets\/game\/item\/[1-9]\d*\.png$/);
    assert(icon.children[1].alt.length>0);
    assert(slot.title.length>0);
    assert(slot.children.some(node=>node.tag==='button' && node.attrs['aria-label']));
  }
}
console.log('Ícones: rota local, alternativa oficial, falha, nomes e seis espaços aprovados.');
