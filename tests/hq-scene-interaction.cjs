const { output, pageURL, launchOptions } = require('./browser-support.cjs');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');

async function exercise() {
  const browser = await chromium.launch(launchOptions);
  try {
    const page = await browser.newPage({viewport: {width: 1280, height: 820}, hasTouch: true});
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    const root = {id: 'r', name: '主控', isRoot: true, role: 'coordinator', status: 'working'};
    const worker = {id: 'w', name: '👩🏽‍💻资源验证研发部', stageId: 'build', role: 'worker', status: 'working'};
    const state = {runId: 'scene-fixture', members: [root, worker], stages: [{id: 'build', title: '实现'}], posts: [], edges: []};
    function post(id, from, to, kind) {
      return {id, from, to, kind, at: new Date().toISOString(), ...(kind === 'submission' ? {submissionPath: '/fixture/submission.md'} : {})};
    }
    state.posts.push(post('history', 'r', ['w'], 'assignment'));
    const old = post('old', 'human', ['retired'], 'submission');
    old.at = new Date(Date.now() - 600000).toISOString();
    state.posts.push(old);
    await page.addInitScript(() => {
      window.EventSource = class { addEventListener() {} };
      window.memberSelections = [];
      window.addEventListener('swarm-select-member', event => window.memberSelections.push(event.detail.id));
    });
    await page.route('**/api/state', route => route.fulfill({json: state}));
    await page.goto(pageURL('audit=1'));
    const stage = page.locator('#officeStage');
    const snapshot = () => stage.evaluate(el => JSON.parse(el.dataset.liveAudit));
    const push = () => page.evaluate(value => applyState(value), state);
    await page.waitForFunction(() => JSON.parse(document.querySelector('#officeStage').dataset.liveAudit || '{}').camera);
    const bubble = page.locator('.office-person-label[data-member-id="w"]');
    assert.equal(await bubble.locator('strong').textContent(), '👩🏽‍💻资源验证研');
    assert.equal(await bubble.getAttribute('data-full-name'), worker.name);
    assert.equal(await bubble.evaluate(el => getComputedStyle(el, '::before').content), 'none');
    const bounds = await stage.boundingBox();
    let data = await snapshot();
    assert.ok(data.camera.corners.flat().every(axis => Math.abs(axis) <= 1));
    assert.equal(data.deskHandoffCount, 0);
    const x = bounds.x + bounds.width * .6, y = bounds.y + bounds.height * .75;
    await page.mouse.move(x, y); await page.mouse.down();
    await page.mouse.move(x + 75, y - 47, {steps: 5}); await page.mouse.move(x, y, {steps: 5}); await page.mouse.up();
    assert.deepEqual(await page.evaluate(() => window.memberSelections), []);
    await page.mouse.move(x, y); await page.mouse.down();
    await page.mouse.move(x - 76, y + 40, {steps: 5}); await page.mouse.up();
    const releasedAt = await page.evaluate(() => Date.now());
    await page.waitForFunction(at => {
      const frame = JSON.parse(document.querySelector('#officeStage').dataset.liveAudit);
      return !frame.camera.overview && Date.parse(frame.updatedAt) >= at;
    }, releasedAt);
    const pan = (await snapshot()).camera.target;
    assert.notDeepEqual(data.camera.target, pan);
    state.stages.push({id: 'review', title: '复核'}); await push();
    await page.waitForFunction(() => JSON.parse(document.querySelector('#officeStage').dataset.liveAudit).rooms === 3);
    assert.deepEqual((await snapshot()).camera.target, pan);
    await page.locator('#officeReset').click();
    await page.setViewportSize({width: 390, height: 844});
    await stage.scrollIntoViewIfNeeded();
    await page.waitForFunction(() => {
      const cam = JSON.parse(document.querySelector('#officeStage').dataset.liveAudit).camera;
      return cam.overview && cam.viewport[0] <= 390 && cam.corners.flat().every(v => Math.abs(v) <= 1);
    });
    const touch = await page.context().newCDPSession(page);
    const box = await stage.boundingBox(), sx = Math.round(box.x + box.width * .62), sy = Math.round(box.y + box.height * .6);
    await touch.send('Input.dispatchTouchEvent', {type:'touchStart', touchPoints:[{x:sx,y:sy}]});
    await touch.send('Input.dispatchTouchEvent', {type:'touchMove', touchPoints:[{x:sx+55,y:sy-40}]});
    await touch.send('Input.dispatchTouchEvent', {type:'touchEnd', touchPoints:[]});
    await page.waitForFunction(() => !JSON.parse(document.querySelector('#officeStage').dataset.liveAudit).camera.overview);
    await page.locator('#officeReset').click();
    await page.waitForFunction(() => JSON.parse(document.querySelector('#officeStage').dataset.liveAudit).camera.overview);
    data = await snapshot();
    const screen = data.root.screen;
    await page.mouse.click(box.x + screen[0], box.y + screen[1]);
    assert.deepEqual(await page.evaluate(() => window.memberSelections), ['r']);
    await page.locator('#drawerClose').click();
    await bubble.click();
    assert.equal((await page.evaluate(() => window.memberSelections)).at(-1), 'w');
    await page.locator('#drawerClose').click();
    await bubble.focus(); await page.keyboard.press('Enter');
    assert.equal(await page.locator('#memberDrawer').evaluate(el => el.open), true);
    await page.locator('#drawerClose').click();
    // A native assignment may arrive before the recipient's first member snapshot.
    state.posts.push(post('native', 'r', ['later'], 'assignment'));
    await push();
    state.members.push({id:'later', name:'复核', stageId:'review', role:'worker', status:'waiting'});
    state.posts.push(post('shared', 'w', ['r'], 'submission'));
    state.posts.push(post('untargeted', 'w', [], 'message'));
    state.posts.push(post('human', 'human', ['r'], 'submission'));
    root.status = 'waiting'; await push(); await push();
    await page.waitForFunction(() => {
      const a = JSON.parse(document.querySelector('#officeStage').dataset.liveAudit);
      return a.completedDeliveries === 2 && a.root.isWatchingTV;
    }, null, {timeout: 120000});
    data = await snapshot();
    assert.equal(data.rootHandoffCount, 1);
    assert.equal(data.lastRootHandoff, 'native');
    assert.equal(data.deskHandoffCount, 2);
    assert.equal(data.root.status, 'waiting');
    const decisionAt = new Date().toISOString();
    old.delivery = {
      retired: {status:'replaced', resolution:{owner:'r', replacement:'w'}},
      w: {status:'queued', assignment:{fromTarget:'retired', at:decisionAt}}
    };
    await push(); await push();
    await page.waitForFunction(() => {
      const a = JSON.parse(document.querySelector('#officeStage').dataset.liveAudit);
      return a.completedDeliveries === 3 && a.root.isWatchingTV && a.lastRootHandoff === 'old';
    }, null, {timeout:120000});
    data = await snapshot();
    assert.equal(data.rootHandoffCount, 2);
    assert.equal(data.deskHandoffCount, 3);
    assert.deepEqual(errors, []);
    fs.writeFileSync(path.join(output,'scene-interaction.json'), JSON.stringify({
      checks:['desktop and portrait overview fits bounds', 'mouse and touch pan', 'returning drag does not select', 'refresh preserves manual view',
        'actor, mouse label and keyboard label open details','short grapheme labels without status dot','native and shared directed handoffs run once',
        'retired recipient redirect animates only the fresh target','waiting root returns to TV'],
      rootHandoffs:data.rootHandoffCount, handoffs:data.deskHandoffCount, watchingTV:data.root.isWatchingTV
    }, null, 2));
  } finally {
    await browser.close();
  }
}
exercise().then(() => console.log('Scene interaction checks passed')).catch(error => { console.error(error); process.exitCode = 1; });
