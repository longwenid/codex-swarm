const {output: testOutput, pageURL, launchOptions} = require('./browser-support.cjs');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const assert = require('node:assert/strict');
const fs = require('node:fs');
fs.mkdirSync(testOutput, {recursive: true});
const member = (id, status, extra = {}) => ({id, name: id, nickname: id, path: '/root/' + id, role: id === 'root' ? 'coordinator' : 'worker', status,
  isRoot: id === 'root', brief: 'delta test', currentTask: 'delta test', inputTokens: 0, outputTokens: 0, turns: 0, employment: 'employed', ...extra});
const fixture = revision => ({revision, members: [member('root', 'waiting'), member('alice', 'working', {stageId: 'build', stageTitle: 'Build'})],
  stages: [{id: 'build', title: 'Build', memberIds: ['alice']}], posts: [{id: 'p1', at: '2026-01-01T00:00:00Z', from: 'alice', to: [], kind: 'message', text: 'hello'}],
  edges: [], totals: {}, updatedAt: new Date().toISOString()});
(async () => {
  const browser = await chromium.launch(launchOptions);
  const page = await browser.newPage({viewport: {width: 1280, height: 900}});
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  let fetches = 0, served = fixture(1);
  await page.addInitScript(() => {
    window.__listeners = {};
    window.EventSource = class { addEventListener(name, fn) { (window.__listeners[name] ||= []).push(fn); } };
    window.__emit = (name, data) => (window.__listeners[name] || []).forEach(fn => fn({data: JSON.stringify(data)}));
  });
  await page.route('**/api/state', route => { fetches++; route.fulfill({json: served}); });
  await page.goto(pageURL('audit=0'));
  await page.waitForFunction(() => window.swarmBoardState && window.swarmBoardState.revision === 1);
  assert.equal(fetches, 1);

  // A delta on top of revision 1 changes only alice's status and appends one post, without refetching.
  await page.evaluate(() => window.__emit('delta', {base: 1, revision: 2, set: {updatedAt: new Date().toISOString()}, unset: [],
    members: {upsert: [{id: 'alice', name: 'alice', nickname: 'alice', path: '/root/alice', role: 'worker', status: 'completed', isRoot: false, brief: 'delta test',
      currentTask: 'done', inputTokens: 0, outputTokens: 0, turns: 0, employment: 'employed', stageId: 'build', stageTitle: 'Build'}], order: ['root', 'alice']},
    posts: {drop: 0, add: [{id: 'p2', at: '2026-01-01T00:00:01Z', from: 'alice', to: [], kind: 'result', text: 'finished'}]}}));
  await page.waitForFunction(() => window.swarmBoardState.revision === 2);
  const after = await page.evaluate(() => ({status: window.swarmBoardState.members.find(m => m.id === 'alice').status, posts: window.swarmBoardState.posts.map(p => p.id), members: window.swarmBoardState.members.length}));
  assert.deepEqual(after, {status: 'completed', posts: ['p1', 'p2'], members: 2});
  assert.equal(fetches, 1, 'a matching delta must not trigger a refetch');

  // A delta that does not start at the current revision must trigger a full resync.
  served = fixture(9);
  await page.evaluate(() => window.__emit('delta', {base: 5, revision: 6, set: {}, unset: [], members: {upsert: [], order: ['root']}, posts: {drop: 0, add: []}}));
  await page.waitForFunction(() => window.swarmBoardState.revision === 9);
  assert.equal(fetches, 2, 'a gap must refetch the full state');
  assert.equal(await page.evaluate(() => window.swarmBoardState.members.length), 2);

  // A full state event still replaces everything and resets the base for the next delta.
  await page.evaluate(() => window.__emit('state', {...JSON.parse(JSON.stringify(window.swarmBoardState)), revision: 20}));
  await page.waitForFunction(() => window.swarmBoardState.revision === 20);
  await page.evaluate(() => window.__emit('delta', {base: 20, revision: 21, set: {}, unset: [], members: {upsert: [], order: ['root', 'alice']}, posts: {full: []}}));
  await page.waitForFunction(() => window.swarmBoardState.revision === 21);
  assert.equal(await page.evaluate(() => window.swarmBoardState.posts.length), 0);
  assert.equal(fetches, 2);
  assert.deepEqual(errors, []);
  await browser.close();
  console.log('Delta push browser checks passed');
})().catch(error => { console.error(error); process.exit(1); });
