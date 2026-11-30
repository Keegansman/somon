'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'), vm=require('node:vm');
const css=fs.readFileSync('web/style.css','utf8');
assert(css.includes('.home-view .dv-profile-avatar{overflow:hidden}'));
assert(css.includes('.home-view .dv-profile-avatar>svg,.home-view .dv-profile-avatar>img{grid-area:1 / 1}'));
assert(css.includes('object-fit:cover;border-radius:50%'));
const text=fs.readFileSync('web/app.js','utf8');
const start=text.indexOf('  function selectedRiotProfile(accounts) {');
const end=text.indexOf('  async function loadNativeRiotIdentity()',start);
assert(start>=0 && end>start);
const nodes=new Map(), sent=[];
function node(id){if(!nodes.has(id))nodes.set(id,{hidden:false,textContent:'',attrs:{},complete:false,naturalWidth:0,set src(v){this.attrs.src=v;},get src(){return this.attrs.src;},setAttribute(k,v){this.attrs[k]=v;},getAttribute(k){return this.attrs[k]??null;},removeAttribute(k){delete this.attrs[k];}});return nodes.get(id);}
const ctx=vm.createContext({$:node,setText:(id,v)=>node(id).textContent=v,clearTimeout:()=>{},setTimeout:()=>1,
 window:{chrome:{webview:{postMessage:msg=>sent.push(msg)}}},encodeURIComponent});
vm.runInContext(`let riotAccounts=null, riotAccountsRequest=0, riotAccountsMutation=false, profileIconTimer=null, publishedAvatar="", dashboardAccountState="ready", dashboardPreview=false, state={app:{version:"0.22.0"}};
function clearHomeMatches() {}
function syncHomeMatches() {}
function refreshHomeProfileRole() {}
${text.slice(start,end)}
globalThis.update=(accounts)=>{riotAccounts=accounts;renderHomeDashboard();publishNativeHeaderIdentity();};`,ctx);
const image1='data:image/png;base64,YWJj';
ctx.update({selected_id:'a',profiles:[{id:'a',riot_id:'A#BR1',region:'BR1',profile_icon:{image:image1}}]});
assert.equal(node('home-avatar-image').src,image1);
assert.equal(node('home-avatar-image').hidden,true);
assert.equal('hidden' in node('home-avatar-fallback').attrs,false);
node('home-avatar-image').onload();
assert.equal(node('home-avatar-image').hidden,false);
assert.equal('hidden' in node('home-avatar-fallback').attrs,true);
const staleLoad=node('home-avatar-image').onload;
assert.equal(sent.at(-1),'header-avatar:A%23BR1|BR1|YWJj');
ctx.update({selected_id:'b',profiles:[{id:'b',riot_id:'B#BR1',region:'BR1',profile_icon:{state:'loading'}}]});
assert.equal(node('home-avatar-image').hidden,true);
assert.equal('hidden' in node('home-avatar-fallback').attrs,false);
staleLoad();
assert.equal(node('home-avatar-image').hidden,true);
assert.equal(sent.at(-1),'header-avatar:B%23BR1|BR1|');
const image2='data:image/png;base64,ZGVm';
ctx.update({selected_id:'b',profiles:[{id:'b',riot_id:'B#BR1',region:'BR1',profile_icon:{image:image2}}]});
assert.equal(node('home-avatar-image').src,image2);
node('home-avatar-image').onerror();
assert.equal(node('home-avatar-image').hidden,true);
assert.equal('hidden' in node('home-avatar-fallback').attrs,false);
node('home-avatar-image').onload();
assert.equal(node('home-avatar-image').hidden,false);
assert.equal('hidden' in node('home-avatar-fallback').attrs,true);
assert.equal(sent.at(-1),'header-avatar:B%23BR1|BR1|ZGVm');
console.log('PASS imagem compartilhada e troca de perfil');
