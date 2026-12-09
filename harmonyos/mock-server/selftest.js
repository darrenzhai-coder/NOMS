/*
 * Mock server self-test (H0-04 acceptance evidence).
 * Verifies authentication, CSRF, core read paths and write actions.
 * Run: node mock-server/selftest.js [baseUrl]
 */
const BASE = process.argv[2] || 'http://127.0.0.1:8787';

let cookies = {};
let passed = 0;
let failed = 0;

function cookieHeader() {
  return Object.entries(cookies).map(([k, v]) => `${k}=${v}`).join('; ');
}

function captureCookies(response) {
  const raw = response.headers.getSetCookie ? response.headers.getSetCookie() : [];
  for (const item of raw) {
    const pair = item.split(';')[0];
    const idx = pair.indexOf('=');
    if (idx > 0) {
      cookies[pair.slice(0, idx)] = pair.slice(idx + 1);
    }
  }
}

async function call(method, path, body) {
  const headers = { Accept: 'application/json' };
  if (Object.keys(cookies).length > 0) {
    headers.Cookie = cookieHeader();
  }
  if (method !== 'GET' && cookies.csrf_token) {
    headers['X-CSRF-Token'] = cookies.csrf_token;
  }
  if (body !== undefined) {
    headers['Content-Type'] = 'application/json';
  }
  const response = await fetch(BASE + path, {
    method,
    headers,
    body: body === undefined ? undefined : JSON.stringify(body)
  });
  captureCookies(response);
  const text = await response.text();
  let json = null;
  try {
    json = JSON.parse(text);
  } catch (err) {
    json = null;
  }
  return { status: response.status, json };
}

function check(name, condition, detail) {
  if (condition) {
    passed += 1;
    console.log(`PASS ${name}`);
  } else {
    failed += 1;
    console.log(`FAIL ${name}${detail ? ` -> ${detail}` : ''}`);
  }
}

async function main() {
  let res = await call('GET', '/api/health');
  check('GET /api/health', res.status === 200 && res.json.code === 200);

  res = await call('GET', '/api/auth/me');
  check('unauthenticated me returns 401', res.status === 401 && res.json.code === 401);

  res = await call('POST', '/api/auth/login', { username: 'admin', password: 'wrong' });
  check('login rejects bad password', res.status === 401, `status=${res.status}`);

  res = await call('POST', '/api/auth/login', { username: 'admin', password: 'Nom@2026admin' });
  check('login issues session + csrf', res.status === 200 && !!cookies.nom_session && !!cookies.csrf_token);

  res = await call('GET', '/api/auth/me');
  check('GET /api/auth/me after login', res.status === 200 && res.json.data.user.role === 'admin');

  res = await call('GET', '/api/dashboard/overview');
  check('GET /api/dashboard/overview', res.json.code === 200 && res.json.data.totalEquipment > 0);

  res = await call('GET', '/api/dashboard/attention');
  check('GET /api/dashboard/attention', res.json.code === 200 && res.json.data.devices.length > 0);

  res = await call('GET', '/api/equipment');
  const first = res.json.data.items[0];
  check('GET /api/equipment', res.json.code === 200 && !!first && !!first.code);

  res = await call('GET', `/api/equipment/${first.id}`);
  check('GET /api/equipment/{id}', res.json.code === 200 && !!res.json.data.diagnosis);

  res = await call('GET', `/api/equipment/${first.id}/health`);
  check('GET /api/equipment/{id}/health', res.json.code === 200 && typeof res.json.data.score === 'number');

  res = await call('GET', '/api/warnings');
  const warning = res.json.data.items[0];
  check('GET /api/warnings', res.json.code === 200 && !!warning);

  const csrf = cookies.csrf_token;
  delete cookies.csrf_token;
  res = await call('PUT', `/api/warnings/${warning.id}/handle`, { action: 'acknowledge', comment: '', operator: 'admin' });
  check('PUT warnings handle rejects missing CSRF', res.status === 403 && res.json.code === 403);
  cookies.csrf_token = csrf;

  res = await call('PUT', `/api/warnings/${warning.id}/handle`, { action: 'acknowledge', comment: '', operator: 'admin' });
  check('PUT warnings handle with CSRF', res.json.code === 200 && res.json.data.status === 'acknowledged');

  res = await call('POST', '/api/diagnosis/run', { equipment_id: first.id });
  check('POST /api/diagnosis/run', res.json.code === 200 && !!res.json.data.task_id);

  res = await call('GET', '/api/diagnosis');
  check('GET /api/diagnosis list', res.json.code === 200 && res.json.data.items.length > 0);

  res = await call('GET', '/api/kb/entries');
  check('GET /api/kb/entries', res.json.code === 200 && res.json.data.length > 0);

  res = await call('POST', '/api/kb/search', { keyword: '振动' });
  check('POST /api/kb/search', res.json.code === 200 && res.json.data.total > 0);

  res = await call('POST', '/api/chat', { question: '主泵振动怎么办' });
  check('POST /api/chat returns template answer', res.json.code === 200 && res.json.data.status === 'template');

  res = await call('GET', '/api/reports');
  check('GET /api/reports', res.json.code === 200 && res.json.data.items.length > 0);

  res = await call('GET', '/api/health');
  check('GET /api/health checks map', res.json.code === 200 && res.json.data.checks.db.ok === true);

  res = await call('GET', '/api/system/platform');
  check('GET /api/system/platform', res.json.code === 200 && !!res.json.data.version);

  res = await call('GET', '/api/settings');
  check('GET /api/settings', res.json.code === 200 && res.json.data.thresholds.minValidSensors === 4);

  res = await call('GET', '/api/dashboard/overview?scenario=empty');
  check('scenario=empty returns zero equipment', res.json.code === 200 && res.json.data.totalEquipment === 0);

  res = await call('GET', '/api/dashboard/overview?scenario=error');
  check('scenario=error returns 500', res.status === 500 && res.json.code === 500);

  res = await call('POST', '/api/auth/logout');
  check('POST /api/auth/logout', res.json.code === 200);

  res = await call('GET', '/api/auth/me');
  check('session invalid after logout (me)', res.status === 401);

  console.log(`\nRESULT: ${passed} passed / ${failed} failed`);
  process.exit(failed === 0 ? 0 : 1);
}

main().catch((err) => {
  console.error('selftest crashed:', err);
  process.exit(1);
});