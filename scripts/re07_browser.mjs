// Exercise the real loopback API and React workbench with a disposable browser profile.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';

const [python, chrome, directory] = process.argv.slice(2);
if (!python || !chrome || !directory) throw new Error('Provide Python, Chromium and a fresh evidence directory');
const out = path.resolve(directory);
const workspace = path.join(out, 'lab');
const configFile = path.join(workspace, 'workbench.json');
const port = 18608;
const ui = 'http://127.0.0.1:5174';
const api = `http://127.0.0.1:${port}`;
const children = [];
const failures = [];

function lab(action) {
  const child = spawnSync(python, ['-m', 'scripts.re07_demo', action, '--directory', workspace], { stdio: 'ignore' });
  assert.equal(child.status, 0, `synthetic lab operation ${action}`);
}

function launch(command, args, options = {}) {
  const child = spawn(command, args, { stdio: 'ignore', windowsHide: true, ...options });
  child.on('error', () => failures.push('background process unavailable'));
  children.push(child);
  return child;
}

async function until(probe, name, timeout = 30000) {
  const end = Date.now() + timeout;
  while (Date.now() < end) {
    try { const value = await probe(); if (value) return value; } catch { /* server or element still pending */ }
    await new Promise(r => setTimeout(r, 125));
  }
  throw new Error(`Timed out waiting for ${name}`);
}

try {
  lab('create');
  const config = JSON.parse(await readFile(configFile));
  launch(python, ['-m', 'uvicorn', 'backend.workbench_api:app', '--host', '127.0.0.1', '--port', String(port),
    '--no-proxy-headers', '--no-access-log'], { env: { ...process.env, SECRETGUARD_WORKBENCH_CONFIG: configFile } });
  launch(process.execPath, ['node_modules/vite/bin/vite.js', '--host', '127.0.0.1', '--port', '5174', '--strictPort'],
    { cwd: path.resolve('frontend'), env: { ...process.env, VITE_WORKBENCH_URL: api } });
  await until(async () => (await fetch(api + '/openapi.json', { signal: AbortSignal.timeout(3000) })).ok, 'workbench API');
  await until(async () => (await fetch(ui + '/src/pages/ResearchWorkbenchPage.tsx', { signal: AbortSignal.timeout(3000) })).ok, 'Vite');
  process.stdout.write('Loopback API and Vite responded.\n');
  const profile = path.join(out, 'chromium-profile');
  const chromium = launch(chrome, ['--headless=new', '--no-first-run', '--disable-gpu', '--disable-background-networking',
    '--disable-component-update', '--disable-sync', '--remote-debugging-pipe', `--user-data-dir=${profile}`, 'about:blank'],
    { stdio: ['ignore', 'ignore', 'ignore', 'pipe', 'pipe'] });
  const pending = new Map();
  const external = new Set();
  const runtimeErrors = [];
  let credentialLeaks = 0;
  let screenshotCount = 0;
  let id = 0;
  let sessionId;
  let buffered = '';
  chromium.stdio[4].setEncoding('utf8');
  chromium.stdio[4].on('data', (chunk) => {
    buffered += chunk;
    const documents = buffered.split('\0');
    buffered = documents.pop();
    for (const document of documents) if (document) receive(document);
  });
  chromium.stdio[3].on('error', () => failures.push('browser control input failed'));
  function receive(data) {
    const message = JSON.parse(data);
    if (pending.has(message.id)) {
      const [resolve, reject] = pending.get(message.id);
      pending.delete(message.id);
      if (message.error) reject(new Error('DevTools command failed'));
      else resolve(message.result);
    }
    if (message.method === 'Runtime.exceptionThrown' || (message.method === 'Runtime.consoleAPICalled' && message.params.type === 'error')) {
      runtimeErrors.push(message.method);
    }
    if (message.method === 'Runtime.consoleAPICalled' && /SGDemo_[0-9a-f]{36}/.test(JSON.stringify(message.params.args))) credentialLeaks++;
    if (message.method === 'Network.requestWillBeSent' && /^https?:/.test(message.params.request.url)) {
      const origin = new URL(message.params.request.url).origin;
      if (![api, ui].includes(origin)) external.add(origin);
    }
  }
  function cdp(method, params = {}) {
    return new Promise((resolve, reject) => {
      const requestId = ++id;
      const timeout = setTimeout(() => {
        pending.delete(requestId);
        reject(new Error(`DevTools command timed out: ${method}`));
      }, 12000);
      pending.set(requestId, [value => { clearTimeout(timeout); resolve(value); }, error => { clearTimeout(timeout); reject(error); }]);
      chromium.stdio[3].write(JSON.stringify({ id: requestId, method, params, sessionId }) + '\0');
    });
  }
  async function evaluate(expression) {
    const evaluated = await cdp('Runtime.evaluate', { expression, returnByValue: true });
    if (evaluated.exceptionDetails) throw new Error('Page expression failed');
    return evaluated.result.value;
  }
  async function screenshot(name) {
    assert.equal(await evaluate(`/SGDemo_[0-9a-f]{36}/.test(document.documentElement.innerHTML)`), false, 'fixture marker in browser DOM');
    const { data } = await cdp('Page.captureScreenshot', { format: 'png', captureBeyondViewport: false });
    await writeFile(path.join(out, name), Buffer.from(data, 'base64'), { flag: 'wx' });
    screenshotCount++;
  }
  const textPresent = (value) => until(() => evaluate(`document.body.innerText.includes(${JSON.stringify(value)})`), value);
  const click = (label) => until(() => evaluate(`(() => { const button = [...document.querySelectorAll('button')].find(b => b.textContent.trim() === ${JSON.stringify(label)}); if (!button || button.disabled) return false; button.click(); return true; })()`), label);
  const { targetInfos } = await cdp('Target.getTargets');
  const targetId = targetInfos.find(item => item.type === 'page').targetId;
  ({ sessionId } = await cdp('Target.attachToTarget', { targetId, flatten: true }));
  await cdp('Network.enable');
  await cdp('Runtime.enable');
  await cdp('Page.enable');
  await cdp('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1100, deviceScaleFactor: 1, mobile: false });
  await cdp('Page.navigate', { url: ui + '/workbench' });
  await textPresent('Connect to the local workbench');
  process.stdout.write('Workbench rendered in Chromium.\n');
  await evaluate(`(() => { const input = document.querySelector('#sg-token'); Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, ${JSON.stringify(config.assessor_token)}); input.dispatchEvent(new Event('input', {bubbles:true})); })()`);
  await click('Connect');
  await textPresent('Repository operations');
  await screenshot('01-dashboard.png');
  await evaluate(`document.querySelector('input[type=checkbox]').click()`);
  await click('Start scan');
  await textPresent('history not requested');
  await screenshot('02-current-source-scan.png');
  await evaluate(`document.querySelector('input[type=checkbox]').click()`);
  await click('Start scan');
  await textPresent('History only');
  await screenshot('03-history-scan.png');
  assert(await evaluate(`(() => { const row = [...document.querySelectorAll('tr')].find(r => r.innerText.includes('History only')); if (!row) return false; row.querySelector('button').click(); return true; })()`));
  await until(() => evaluate(`!!document.querySelector('.sg-case')`), 'finding details');
  await evaluate(`(() => { const summary = [...document.querySelectorAll('summary')].find(el => el.textContent.startsWith('Exposure occurrences')); summary.parentElement.open=true; document.querySelector('.sg-case').scrollIntoView({block:'start'}); })()`);
  await screenshot('04-credential-finding.png');
  await click('Assess and reconcile');
  await textPresent('issuer active record');
  await screenshot('05-validity-assessment.png');
  lab('rotate');
  await click('Assess and reconcile');
  await textPresent('Issuer rotation verified');
  await screenshot('06-rotation-verification.png');
  lab('migrate');
  await click('Assess and reconcile');
  await textPresent('All applicable requirements met');
  await evaluate(`document.querySelector('.sg-case').scrollIntoView({block:'start'})`);
  await screenshot('07-remediation-verified.png');
  lab('withdraw');
  await click('Assess and reconcile');
  await textPresent('Reopened');
  await screenshot('08-remediation-reopened.png');
  await evaluate(`document.querySelector('.sg-timeline').scrollIntoView({block:'center'})`);
  await screenshot('09-audit-history.png');
  await click('Research');
  await textPresent('History-only validation recall is undefined');
  await screenshot('10-research-results.png');
  assert.equal(failures.length, 0);
  assert.deepEqual([...external], [], 'application must stay local');
  assert.equal(runtimeErrors.length, 0, 'browser console/runtime errors');
  assert.equal(credentialLeaks, 0, 'fixture marker in browser console');
  await writeFile(path.join(out, 'browser-result.json'), JSON.stringify({ status: 'PASS', chrome_pid_seen: !!chromium.pid,
    browser_runtime_errors: runtimeErrors.length, non_loopback_page_requests: external.size, screenshots: screenshotCount,
    synthetic_marker_console_leaks: credentialLeaks,
    workflow: ['authorized connection', 'current only scan', 'reachable history scan', 'history only finding', 'active', 'issuer rotation',
      'full remediation', 'withdrawal reopening', 'registered research'] }, null, 2), { flag: 'wx' });
} catch (error) {
  await writeFile(path.join(out, 'browser-failure.json'), JSON.stringify({ status: 'FAIL', reason: error.message }, null, 2), { flag: 'wx' });
  throw error;
} finally {
  for (const child of children.reverse()) child.kill();
}
