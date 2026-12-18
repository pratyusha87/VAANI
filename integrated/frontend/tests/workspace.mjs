import { readFile, mkdir, writeFile } from 'node:fs/promises';

const profile = process.argv[2];
const delay = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function until(fn, message, ms = 24000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    const value = await fn();
    if (value) return value;
    await delay(130);
  }
  throw new Error(message);
}
const port = await until(async () => {
  try {
    return (await readFile(profile + '/DevToolsActivePort', 'utf8')).split(/\r?\n/)[0];
  } catch {
    return null;
  }
}, 'Chrome CDP failed to start');
const page = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find(
  (tab) => tab.type === 'page',
);
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((resolve, reject) => {
  ws.onopen = resolve;
  ws.onerror = reject;
});
let next = 0;
const pending = new Map();
const requests = [];
const network = [];
const failures = [];
const paths = new Map();
let cancelledAudio = 0;
let discardedTurns = 0;
let interruptions = 0;
const recognitionStart = new Map();
const recognitionTime = new Map();
ws.onmessage = async ({ data }) => {
  const event = JSON.parse(data);
  if (event.id) {
    const completion = pending.get(event.id);
    pending.delete(event.id);
    if (event.error) completion.reject(Error(event.error.message));
    else completion.resolve(event.result);
  } else if (event.method === 'Fetch.requestPaused') {
    const { requestId, request } = event.params;
    const parsed = new URL(request.url);
    const local = ['localhost', '127.0.0.1'].includes(parsed.hostname);
    network.push({ local, path: local ? parsed.pathname : '<external>' });
    await cdp(
      local ? 'Fetch.continueRequest' : 'Fetch.failRequest',
      local ? { requestId } : { requestId, errorReason: 'BlockedByClient' },
    );
  } else if (event.method === 'Network.requestWillBeSent') {
    const path = new URL(event.params.request.url).pathname;
    if (path === '/api/calls/debit/preview' && event.params.request.method === 'DELETE') interruptions++;
    if (path === '/api/calls/local-transcribe') {
      console.log(locale, 'utterance endpoint', Math.round(event.params.timestamp * 1000));
      recognitionStart.set(event.params.requestId, interruptions);
      recognitionTime.set(event.params.requestId, event.params.timestamp);
    }
    paths.set(
      event.params.requestId,
      path.startsWith('/api/calls/local-audio/') ? 'local audio' : path.split('/').slice(0, 4).join('/'),
    );
  } else if (event.method === 'Network.loadingFailed') {
    const path = paths.get(event.params.requestId);
    const { canceled, errorText } = event.params;
    if (locale === 'repeat' && path === 'local audio' && canceled && errorText === 'net::ERR_ABORTED') {
      // Barge-in deliberately aborts any unfinished synthesis download.
      cancelledAudio++;
    } else failures.push([path, errorText, canceled]);
  } else if (event.method === 'Runtime.exceptionThrown') {
    failures.push(event.params.exceptionDetails.exception?.description ?? event.params.exceptionDetails.text);
  } else if (event.method === 'Network.responseReceived') {
    const { url, status } = event.params.response;
    const path = new URL(url).pathname;
    if (path.startsWith('/api/calls/local-audio/'))
      console.log(locale, 'audio received', Math.round(event.params.timestamp * 1000));
    if (recognitionTime.has(event.params.requestId)) {
      const elapsed = event.params.timestamp - recognitionTime.get(event.params.requestId);
      console.log(locale, 'browser STT request (ms)', Math.round(elapsed * 1000), 'status', status);
    }
    // The server rejects a transcription invalidated by a later speech onset.
    // Only allow that 409 in the looping test after a new interruption request.
    if (
      locale === 'repeat' &&
      path === '/api/calls/local-transcribe' &&
      status === 409 &&
      interruptions > recognitionStart.get(event.params.requestId)
    )
      discardedTurns++;
    else if (status >= 400) failures.push(path + ' ' + status);
    if (path.startsWith('/api/')) requests.push({ path, status });
  }
};
function cdp(method, params = {}) {
  const id = ++next;
  return new Promise((resolve, reject) => {
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
}
async function evaluate(expression) {
  const r = await cdp('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) throw Error('Browser evaluation failed');
  return r.result.value;
}
const button = (text) =>
  `[...document.querySelectorAll('button')].find(b => b.textContent.trim() === ${JSON.stringify(text)})`;
async function click(text) {
  await until(
    () => evaluate(`Boolean(${button(text)} && !${button(text)}.disabled)`),
    'Button unavailable: ' + text,
  );
  await evaluate(`${button(text)}.click()`);
}

const locale = process.argv[3];
const root = 'http://127.0.0.1:15173';
const folder = process.argv[4];
const secret = process.env.TEST_ONLY_OPERATOR;
async function navigate(path) {
  await cdp('Page.navigate', { url: root + path });
  await until(
    () =>
      evaluate(
        `location.pathname + location.search === ${JSON.stringify(path)} && !!document.querySelector('main h1')`,
      ),
    'Screen unavailable',
  );
}
async function field(selector, value) {
  const query = JSON.stringify(selector);
  const val = JSON.stringify(value);
  await evaluate(`(() => {
    const element = document.querySelector(${query});
    const type = element.tagName === 'SELECT' ? HTMLSelectElement : HTMLInputElement;
    Object.getOwnPropertyDescriptor(type.prototype, 'value').set.call(element, ${val});
    element.dispatchEvent(new Event(element.tagName === 'SELECT' ? 'change' : 'input', {bubbles:true}));
  })()`);
}
async function expect(text) {
  await until(() => evaluate(`document.body.innerText.includes(${JSON.stringify(text)})`), text);
}
async function capture(name) {
  await evaluate('document.fonts.ready.then(()=>window.scrollTo(0,0))');
  await delay(350);
  const png = await cdp('Page.captureScreenshot', { format: 'png', fromSurface: true });
  await writeFile(folder + '/' + name + '.png', Buffer.from(png.data, 'base64'));
  console.log(name, 'captured');
}
async function operator(path, body = {}) {
  const response = await fetch(root + '/api/' + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ ...body, secret }),
    redirect: 'error',
  });
  if (!response.ok) throw Error('Operator request failed');
  return response.json();
}
async function select(selector) {
  await until(
    () => evaluate('!!document.querySelector(' + JSON.stringify(selector) + ')'),
    'Missing ' + selector,
  );
  await evaluate('document.querySelector(' + JSON.stringify(selector) + ').click()');
}
async function message(text) {
  await field('#question', text);
  await until(() => evaluate('!document.querySelector(".send").disabled'), 'Send unavailable');
  await select('.send');
}
async function approve(checkChallenge = false) {
  await click('Request approval');
  const challenge = await until(
    () => evaluate("document.querySelector('code')?.textContent"),
    'Missing challenge',
  );
  if (checkChallenge) {
    await message(challenge);
    await expect('It cannot approve this chat.');
    if (await evaluate("document.querySelector('.messages').innerText.includes(document.querySelector('code').textContent)"))
      throw Error('Challenge copied into conversation history');
  }
  await operator('approval', { challenge, profile: 'P999999' });
  await expect('Access approved');
}
async function width(w, h) {
  await cdp('Emulation.setDeviceMetricsOverride', {
    width: w,
    height: h,
    deviceScaleFactor: 1,
    mobile: false,
  });
}
async function preview() {
  await click('Cards & controls');
  await expect('Simulated block status: none');
  await field('#debit-action', 'temporary_block');
  await click('Preview action');
  await expect('Review debit action');
}
try {
  if (
    !secret ||
    !process.env.TEST_ONLY_RUN ||
    (await (await fetch(root + '/api/test-only')).json()).run !== process.env.TEST_ONLY_RUN
  )
    throw Error('Wrong fixture');
  await mkdir(folder, { recursive: true });
  for (const name of ['Page', 'Runtime', 'Network', 'Fetch']) await cdp(name + '.enable');
  await width(1440, 1140);
  await navigate('/');
  await expect('On this device');
  if (
    (await evaluate('document.body.innerText.includes("1,234")')) ||
    requests.some((r) => r.path.includes('/banking/'))
  )
    throw Error('Unexpected pre-approval access');
  if (locale === 'workspace') {
    await capture('01-locked');
    await click('Type a question');
    await click('My savings balance');
    await expect('Tap Request approval. Ask the operator to approve your demo session.');
    await capture('02-denied');
    await approve(true);
    await message('Block my depit card');
    await expect('Did you mean your debit card?');
    await message('perment');
    await expect('I may have misheard');
    await message('online');
    await expect('Disable online payments');
    await message('check settings');
    await expect('ECOM enabled');
    await message("I'd like to block my debit card, please.");
    await expect('temporarily or permanently');
    await message('Permanently, please.');
    await expect('Simulate permanent block');
    await message('Actually, make it temporary.');
    await expect('Simulate temporary block');
    await click('Cancel');
    await expect('Debit preview cancelled.');
    await message('actually make it permanent');
    await expect('Please tell me which banking service');
    if (await evaluate('!!' + button('Confirm this action')) || requests.some((r) => r.path.includes('/debit/confirm')))
      throw Error('Stale action survived cancellation');
    await click('Speak once');
    await expect('Listening on this machine.');
    await expect('Recording reached 10 seconds and was discarded.');
    if (recognitionStart.size) throw Error('Truncated microphone input reached recognition');
    console.log('Challenge protection, card recovery, correction, cancellation and recording limit passed');
    await click('Overview');
    await expect('INR 1,234.56');
    await expect('INR 2,345.00');
    await capture('03-overview');
    await click('Accounts & deposits');
    await expect('Loan balance');
    await expect('Total savings');
    await capture('04-accounts');
    await click('Transactions');
    await expect('Debit INR 40.50');
    await capture('05-transactions');
    await click('Cards & controls');
    await expect('Credit card ending 0066');
    await capture('06-cards');
    await preview();
    await click('Cancel');
    await expect('Debit preview cancelled.');
    await preview();
    await field('#question', 'Cancel');
    await until(
      () => evaluate('!document.body.innerText.includes("Confirm this action")'),
      'Typing failed to invalidate preview',
    );
    await until(() => evaluate('!document.querySelector(".send").disabled'), 'Send unavailable');
    await select('.send');
    await expect('I cleared the pending request.');
    await preview();
    await capture('07-preview');
    await click('Confirm this action');
    await expect('Simulated action verified');
    await capture('08-verified');
    await click('Cards & controls');
    await expect('Simulated block status: temporary');
    await click('Talk to Vaani');
    await click('Check a suspicious message');
    await expect('Do not share an OTP');
    await capture('09-safety');
    await click('Request human support');
    await select('dialog input');
    await click('Join the queue');
    await expect('Waiting for a representative.');
    const queue = await operator('agent/queue');
    if (queue.requests.length !== 1) throw Error('Wrong queue');
    const endpoint = 'agent/queue/' + queue.requests[0].interaction;
    await operator(endpoint + '/accept');
    await operator(endpoint + '/update', { text: 'Your local support request is open.' });
    await expect('Representative accepted');
    await expect('Your local support request is open.');
    await capture('10-handover');
    await click('Trust centre');
    await expect('debit outcome verified');
    await expect('handoff accepted');
    await capture('11-trust');
    for (const w of [390, 768]) {
      await width(w, 844);
      for (const label of [
        'Overview',
        'Talk to Vaani',
        'Accounts & deposits',
        'Cards & controls',
        'Transactions',
        'Trust centre',
      ]) {
        if (w < 700) await select('.hamburger');
        await click(label);
        await delay(320);
        const overflow = await evaluate('document.documentElement.scrollWidth-innerWidth');
        if (overflow > 1) throw Error(label + ' overflow at ' + w + ' by ' + overflow);
        if (w === 390 && label === 'Talk to Vaani') await capture('12-mobile');
      }
    }
    await width(1440, 1140);
  } else {
    if (['hi', 'hinglish'].includes(locale)) {
      await field('#language', locale);
      await expect('Language changed');
    }
    if (locale !== 'kb') await approve();
    if (['balance', 'repeat', 'card'].includes(locale)) {
      await select('.welcome .primary-btn');
      await expect('Hands-free');
    } else {
      await click('Type a question');
      await click('Speak once');
      await expect('Listening on this machine.');
      await delay(4500);
      await click('Finish speaking');
    }
    await until(() => evaluate('!!document.querySelector(".narration")'), 'No spoken reply', 48000);
    if (locale === 'card') {
      await expect('temporarily or permanently');
      await expect('Simulate temporary block');
      await until(() => evaluate('!!document.querySelector(".narration")'), 'Missing spoken preview');
      if (recognitionStart.size !== 2 || requests.some((r) => r.path.includes('/debit/confirm')))
        throw Error('Expected exactly two spoken turns and no automatic confirmation');
      await capture('voice-card-preview');
      await click('Confirm this action');
      await expect('Simulated action verified: temporary block');
      await expect('Simulation verified.');
      if (requests.filter((r) => r.path.includes('/debit/confirm')).length !== 1)
        throw Error('Wrong number of confirmations');
      await capture('voice-card-outcome');
    } else await expect(
      locale === 'kb'
        ? 'Source: Fictional Branch'
        : locale === 'hinglish'
          ? 'Fixed deposits'
          : 'INR 1,234.56',
    );
    if (locale === 'repeat') {
      const before = requests.filter((x) => x.path === '/api/calls/local-transcribe').length;
      await until(
        () => evaluate('!document.querySelector(".narration")'),
        'Previous playback caption not retired',
      );
      await until(
        () => requests.filter((x) => x.path === '/api/calls/local-transcribe').length > before,
        'Next recording not processed',
      );
      await until(() => evaluate('!!document.querySelector(".narration")'), 'No recovery after new speech');
      if (requests.some((r) => r.path.includes('/debit/confirm'))) throw Error('Unexpected debit commit');
      console.log('Repeated speech retired previous narration and recovered');
    } else if (locale !== 'card') await capture('voice-' + locale);
    await click('Stop speech');
    await expect('Speech stopped');
    if (await evaluate('!!document.querySelector(".narration")')) throw Error('Replay survived stop');
  }
  await click('End session');
  await expect('Session ended.');
  if (await evaluate('document.body.innerText.includes("1,234") || !!document.querySelector(".messages")'))
    throw Error('State survived logout');
  if (locale === 'workspace') {
    await navigate('/?mode=insights');
    await field('#insights-secret', secret);
    await click('Load insights');
    await expect('Local workflow activity');
    await capture('13-insights');
    await navigate('/?mode=agent');
    await field('#agent-secret', secret);
    await click('Refresh handover queue');
    await expect('No pending handovers.');
    const session = await (
      await fetch(root + '/api/calls', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ language: 'en' }),
      })
    ).json();
    const headers = { 'X-Vaani-Call': session.token };
    const { challenge } = await (
      await fetch(root + '/api/calls/challenge', { method: 'POST', headers })
    ).json();
    await navigate('/?mode=approval');
    await field('#challenge', challenge);
    await field('#profile', 'P999999');
    await field('#secret', secret);
    await click('Approve simulated session');
    await expect('Simulated approval recorded.');
    await capture('14-independent-approval');
    await fetch(root + '/api/calls/current', { method: 'DELETE', headers });
  }
  if (network.some((r) => !r.local)) throw Error('Unexpected external browser requests');
  if (failures.length) throw Error('Unexpected browser or service failures');
  console.log(locale, 'passed, no outside requests or unexpected failures', {
    cancelledAudio,
    discardedTurns,
  });
} catch (error) {
  console.log('Browser failures', failures);
  await capture('debug-' + locale);
  throw error;
} finally {
  ws.close();
}
