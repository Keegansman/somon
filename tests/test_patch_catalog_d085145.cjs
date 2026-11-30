"use strict";
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {chromium}=require(path.join(process.env.USERPROFILE,".cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright"));
const source=fs.readFileSync("web/app.js","utf8"),html=fs.readFileSync("web/index.html","utf8"),css=fs.readFileSync("web/style.css","utf8");
const block=source.slice(source.indexOf("  // Patch catalog:"),source.indexOf("  // End patch catalog."));
(async()=>{const browser=await chromium.launch({headless:true,executablePath:"C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe"});
try {for(const width of [1440,800,480]) {
 const page=await browser.newPage({viewport:{width,height:1000}}),errors=[];page.on("pageerror",e=>errors.push(e.message));await page.route("**/*",r=>r.abort());
 await page.setContent(html.replace(/<script\b[^>]*>[\s\S]*?<\/script>/g,""));await page.addStyleTag({content:css});
 await page.addScriptTag({content:`
 const $=id=>document.getElementById(id),stopped=true;let calls=[];
 let fixture={local_patch:"16.22.1",latest_patch:"16.22.1",update_available:false,patch_changed_from:null,patch_changed_to:null,editorial_patch:"26.22",editorial_outdated:false,updating:false,error:null};
 const memory=new Map();Object.defineProperty(window,"localStorage",{value:{getItem:key=>memory.get(key)||null,setItem:(key,value)=>memory.set(key,value)}});
 async function api(url,options){calls.push({url,options});return {...fixture};}
 ${block}
 document.querySelectorAll(".view").forEach(n=>n.hidden=true);$("view-settings").hidden=false;
 document.querySelectorAll("[data-settings-panel]").forEach(n=>n.hidden=n.dataset.settingsPanel!=="system");$("settings-fields").disabled=false;
 initializePatchStatus();`});
 await page.waitForFunction(()=>!document.getElementById("patch-check").disabled);
 assert.equal(await page.locator("#patch-banner").isVisible(),false);
 await page.evaluate(()=>{fixture={...fixture,latest_patch:"16.23.1",update_available:true,editorial_outdated:true};renderPatchStatus(fixture);});
 assert.equal(await page.locator("#patch-banner").isVisible(),true);assert.match(await page.locator("#patch-editorial-note").innerText(),/26.22/);
 await page.locator("#patch-update").click();assert.equal(await page.evaluate(()=>calls.at(-1).url),"/api/patch/update");
 await page.locator("#patch-dismiss").click();await page.evaluate(()=>renderPatchStatus(fixture));assert.equal(await page.locator("#patch-banner").isVisible(),false);
 await page.evaluate(()=>{patchDismissed=null;renderPatchStatus(fixture);});assert.equal(await page.locator("#patch-banner").isVisible(),false,"persisted dismissal survives re-render");
 await page.evaluate(()=>{fixture={...fixture,local_patch:"16.24.1",latest_patch:"16.24.1",update_available:false,patch_changed_from:"16.23.1",patch_changed_to:"16.24.1"};renderPatchStatus(fixture);});
 assert.equal(await page.locator("#patch-banner").isVisible(),true);assert.match(await page.locator("#patch-banner-message").innerText(),/anterior: 16.23.1/);assert.equal(await page.locator("#patch-update").isVisible(),false);
 await page.locator("#patch-check").click();assert.equal(await page.evaluate(()=>calls.at(-1).url),"/api/patch/check");assert.equal(await page.evaluate(()=>calls.at(-1).options.method),"POST");
 assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),"overflow "+width);
 if(process.env.PATCH_SCREENSHOTS)await page.screenshot({path:path.join(process.env.PATCH_SCREENSHOTS,`patch-${width}.png`),fullPage:true});
 assert.deepEqual(errors,[]);await page.close();
}console.log("D08.5.145: status, pending/changed banner, dismissal, actions and 1440/800/480 layouts passed");}finally{await browser.close();}})().catch(e=>{console.error(e);process.exitCode=1;});
