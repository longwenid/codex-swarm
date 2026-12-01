const {output: testOutput, pageURL, launchOptions}=require('./browser-support.cjs');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
let root={id:'root',isRoot:true,role:'coordinator',status:'working'};
let state={runId:'control-route-fixture',since:'2026-11-28T00:00:00Z',members:[root],stages:[],posts:[],edges:[]};
(async()=>{const browser=await chromium.launch(launchOptions);try{
 const page=await browser.newPage({viewport:{width:1365,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.EventSource=class{addEventListener(){}}});await page.route('**/api/state',r=>r.fulfill({json:state}));
 await page.goto(pageURL('audit=1'));await page.waitForFunction(()=>document.querySelector('#officeStage').dataset.roomCount==='1');
 const push=()=>page.evaluate(data=>applyState(data),state),audit=()=>page.locator('#officeStage').evaluate(el=>JSON.parse(el.dataset.liveAudit).root);
 await page.waitForTimeout(600);const work=(await audit()).target;
 root.status='waiting';await push();
 await page.waitForFunction(()=>JSON.parse(document.querySelector('#officeStage').dataset.liveAudit||'{}').root?.slotKind==='tv');
 const outbound=await audit(),samples=[outbound];assert.ok(outbound.route.length<=1);assert.ok(outbound.route.every(p=>p[2]===work[2]));
 for(const status of ['working','waiting','working','waiting']) {root.status=status;await push();await page.waitForTimeout(650);samples.push(await audit())}
 for(const r of samples) {assert.equal(r.position[2],work[2]);assert.ok(r.route.length<=1);assert.ok(r.route.every(p=>p[2]===work[2]));assert.equal(r.insideBoss,true)}
 await page.waitForFunction(()=>JSON.parse(document.querySelector('#officeStage').dataset.liveAudit||'{}').root?.isWatchingTV,null,{timeout:15000});
 const tv=(await audit()).target;root.status='working';await push();
 await page.waitForFunction(()=>{const r=JSON.parse(document.querySelector('#officeStage').dataset.liveAudit||'{}').root;return r?.position.every((v,i)=>Math.abs(v-r.target[i])<.05)&&r?.slotKind==='executive'},null,{timeout:15000});
 assert.deepEqual((await audit()).target,work);assert.notDeepEqual(tv,work);assert.deepEqual(errors,[]);
 fs.writeFileSync(path.join(testOutput,'control-route.json'),JSON.stringify({passed:true,checks:['desk to TV is direct inside control cell','TV to desk returns directly','four midway status reversals replace route without accumulating loops','same clear z strip and cell boundary','real statuses unchanged','no page errors'],work,tv,samples,errors},null,2));console.log('Control TV route checks passed');
 }finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
