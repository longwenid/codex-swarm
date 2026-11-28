// Shared portable setup for isolated browser fixtures; runtime has no Playwright dependency.
const fs = require('node:fs');
const path = require('node:path');
const output = path.resolve(process.env.SWARM_TEST_OUTPUT || path.join(__dirname, '../work/swarm/browser-checks'));
fs.mkdirSync(output, {recursive:true});
const baseURL = new URL(process.env.SWARM_BASE_URL || 'http://127.0.0.1:54267/');
if (!['http:', 'https:'].includes(baseURL.protocol) || !['127.0.0.1', 'localhost', '[::1]'].includes(baseURL.hostname)) {
  throw new Error('SWARM_BASE_URL must be a local HTTP(S) server');
}
function pageURL(query) {
  const url = new URL('/assets/board.html', baseURL);
  url.search = query;
  return url.href;
}
const launchOptions = {headless:true,args:['--use-angle=swiftshader','--enable-unsafe-swiftshader']};
if (process.env.CHROME_PATH) launchOptions.executablePath = process.env.CHROME_PATH;
module.exports = {output, pageURL, launchOptions};
