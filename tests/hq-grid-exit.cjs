const {output: testOutput, pageURL, launchOptions}=require('./browser-support.cjs');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
let state={runId:'inventory-fixture',since:'2026-11-28T00:00:00Z',members:[{id:'root',isRoot:true,role:'coordinator',status:'waiting'},{id:'old',stageId:'build',role:'worker',status:'waiting'},{id:'keeper',stageId:'build',role:'worker',status:'completed'}],stages:[{id:'build',title:'保留工位'}],posts:[],edges:[]};
(async()=>{const browser=await chromium.launch(launchOptions);try{
 const page=await browser.newPage({viewport:{width:1365,height:1000}}),errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(()=>{window.EventSource=class{addEventListener(){}}});await page.route('**/api/state',r=>r.fulfill({json:state}));
 await page.goto(pageURL('audit=1&exclude=old,keeper,new'));
 const push=()=>page.evaluate(data=>applyState(data),state),audit=()=>page.locator('#officeStage').evaluate(el=>JSON.parse(el.dataset.liveAudit));
 const value=name=>page.locator('#officeStage').getAttribute('data-'+name);
 await page.waitForFunction(()=>document.querySelector('#officeStage').dataset.workstationCount==='2');await page.waitForTimeout(600);
 const before=await audit(),oldSeat=before.participants.old.target,keeperSeat=before.participants.keeper.target;
 state.members[1].employment='dismissed';await push();await page.waitForFunction(()=>document.querySelector('#officeStage').dataset.departureCount==='1',null,{timeout:30000});
 assert.equal(await value('workstation-count'),'2');assert.deepEqual((await audit()).participants.keeper.target,keeperSeat);
 state.members[2].employment='dismissed';await push();await page.waitForFunction(()=>document.querySelector('#officeStage').dataset.departureCount==='2',null,{timeout:30000});
 assert.equal(await value('room-count'),'2');assert.equal(await value('workstation-count'),'2');assert.equal(await value('agent-count'),'1');
 await page.screenshot({path:path.join(testOutput,'retained-empty-desks.png'),fullPage:true});
 await page.reload();await page.waitForFunction(()=>document.querySelector('#officeStage').dataset.workstationCount==='2');
 assert.equal(await value('agent-count'),'1');assert.equal(await page.locator('.office-person-label[data-full-name="old"]').count(),0);assert.equal(await value('room-count'),'2');
 state.members.push({id:'new',stageId:'build',role:'worker',status:'waiting'});await push();await page.waitForTimeout(600);assert.deepEqual((await audit()).participants.new.target,oldSeat);assert.equal(await value('workstation-count'),'2');
 // Reduced motion clears only people and releases occupancy, retaining all furniture.
 await page.emulateMedia({reducedMotion:'reduce'});state.members[3].employment='dismissed';await push();assert.equal(await value('agent-count'),'1');assert.equal(await value('workstation-count'),'2');
 // Explicitly removing an empty declared stage removes its inventory, separately from dismissal.
 state.stages=[];await push();assert.equal(await value('room-count'),'1');assert.equal(await value('workstation-count'),'0');
 await page.reload();await page.waitForFunction(()=>document.querySelector('#officeStage').dataset.roomCount==='1');assert.equal(await value('workstation-count'),'0');
 // An undeclared holding room remains when its final member disappears from the live snapshot.
 state.members.push({id:'holding',stageId:'__unassigned__',role:'worker',status:'waiting'});await push();assert.equal(await value('workstation-count'),'1');state.members.pop();await push();
 assert.equal(await value('room-count'),'2');assert.equal(await value('workstation-count'),'1');assert.equal(await value('agent-count'),'1');
 await page.reload();await page.waitForFunction(()=>document.querySelector('#officeStage').dataset.workstationCount==='1');assert.equal(await value('agent-count'),'1');assert.equal(await value('room-count'),'2');
 // A different since window, or different root run, cannot restore previous inventory.
 state.since='2026-11-28T01:00:00Z';await push();assert.equal(await value('room-count'),'1');assert.equal(await value('workstation-count'),'0');
 state.runId='different-inventory-fixture';state.since='2026-11-28T00:00:00Z';await push();assert.equal(await value('room-count'),'1');assert.equal(await value('workstation-count'),'0');assert.equal(await value('agent-count'),'1');
 assert.deepEqual(errors,[]);
 fs.writeFileSync(path.join(testOutput,'inventory-browser.json'),JSON.stringify({passed:true,checks:['dismissed people leave but physical desks remain','last occupant leaves empty room intact','other occupied workstation stays stable','same run and since reload restores empty furniture only','freed seat reused after reload','reduced motion retains inventory','explicit declaration deletion removes inventory','holding room retained after member vanishes','history and different runs do not restore people or old stock','no page errors'],oldSeat,keeperSeat,errors},null,2));console.log('Retained room and workstation checks passed');
 }finally{await browser.close()}})().catch(e=>{console.error(e);process.exit(1)});
