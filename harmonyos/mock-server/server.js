/*
 * NOM HarmonyOS Mock Server (H0-04). Zero dependencies.
 * Covers the core contracts used by the client plus documented endpoints that
 * the backend does not implement yet (diagnosis run, KB, chat, equipment
 * health/telemetry), so H0-H3 can be verified before H4 integration.
 *
 * Run: node mock-server/server.js [port]
 * Scenarios: append ?scenario=empty | error | slow
 */
const http = require('http');
const data = require('./data');

const PORT = Number(process.argv[2] || process.env.PORT || 8787);
const USER = { id: 'u-admin', username: 'admin', role: 'admin', mustChangePassword: false };
const VALID_PASSWORD = 'Nom@2026admin';

const sessions = new Set();
/* H3-06 审计查询示例（只读演示数据；字段对齐 §6.3 / backend AuditEntryPayload）。 */
const AUDIT_SAMPLES = [
  {
    ts: '2026-11-19T08:00:00Z', actor: 'admin', role: 'admin',
    action: 'login', targetType: 'session', targetId: '-', result: 'success'
  },
  {
    ts: '2026-11-19T08:03:12Z', actor: 'admin', role: 'admin',
    action: 'warning_acknowledge', targetType: 'warning', targetId: 'w-001', result: 'success'
  },
  {
    ts: '2026-11-19T08:05:41Z', actor: 'operator01', role: 'operator',
    action: 'warning_resolve', targetType: 'warning', targetId: 'w-002', result: 'success'
  },
  {
    ts: '2026-11-19T08:07:03Z', actor: 'viewer01', role: 'viewer',
    action: 'warning_acknowledge', targetType: 'warning', targetId: 'w-003', result: 'denied'
  },
  {
    ts: '2026-11-19T08:12:27Z', actor: 'admin', role: 'admin',
    action: 'audit_export', targetType: 'audit', targetId: 'csv', result: 'failure'
  }
];
let warnings = data.buildWarnings();
let diagnoses = data.DIAGNOSES.slice();
let seq = 0;

function nextId(prefix) {
  seq += 1;
  return `${prefix}-${String(seq).padStart(3, '0')}`;
}

function requestId() {
  return `01HX${Date.now().toString(36).toUpperCase()}`;
}

function envelope(code, message, payload) {
  return { code, message, data: payload === undefined ? null : payload, request_id: requestId() };
}

function send(res, httpCode, body, cookies) {
  const text = JSON.stringify(body);
  const headers = { 'Content-Type': 'application/json; charset=utf-8' };
  if (cookies && cookies.length > 0) {
    headers['Set-Cookie'] = cookies;
  }
  res.writeHead(httpCode, headers);
  res.end(text);
}

function parseCookies(header) {
  const result = {};
  if (!header) {
    return result;
  }
  for (const chunk of header.split(';')) {
    const idx = chunk.indexOf('=');
    if (idx > 0) {
      result[chunk.slice(0, idx).trim()] = chunk.slice(idx + 1).trim();
    }
  }
  return result;
}

function scenario(url) {
  return url.searchParams.get('scenario') || '';
}

function delay(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function readBody(req) {
  const chunks = [];
  for await (const chunk of req) {
    chunks.push(chunk);
  }
  if (chunks.length === 0) {
    return {};
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString('utf8'));
  } catch (err) {
    return {};
  }
}

function equipmentPage(list) {
  return { items: list, total: list.length, page: 1, page_size: 20 };
}

function equipped(equipmentId) {
  return data.EQUIPMENT.find((item) => item.id === equipmentId || item.code === equipmentId);
}

function detailOf(item) {
  const related = warnings.filter((w) => w.equipmentId === item.id);
  const diagnosis = diagnoses.find((d) => d.equipmentId === item.id);
  return {
    ...item,
    warnings: related,
    rul: {
      estimable: false,
      remainingDays: null,
      confidence: 'low',
      modelVersion: 'baseline-v0'
    },
    diagnosis: {
      verdict: diagnosis ? diagnosis.verdict : 'insufficient',
      evidence: diagnosis ? diagnosis.evidence.join('；') : '缺少足够测点数据',
      ruleVersion: 'rules/v1.2',
      dataSource: 'simulation'
    }
  };
}

async function route(req, res, url) {
  const path = url.pathname;
  const method = req.method;
  const cookies = parseCookies(req.headers.cookie);
  const mode = scenario(url);

  if (mode === 'slow') {
    await delay(1500);
  }
  if (mode === 'error') {
    send(res, 500, envelope(500, '模拟服务内部错误', null));
    return;
  }

  if (method === 'GET' && path === '/api/health') {
    send(res, 200, envelope(200, 'ok', {
      status: 'ok',
      version: '26.2.1',
      checks: {
        db: { ok: true, detail: 'SQLite WAL 可写' },
        models: { ok: true, detail: 'baseline-v0 已加载' },
        assets: { ok: true, detail: '静态资源完整' },
        disk_space: { ok: true, detail: '剩余 42.1 GB' },
        fs_type: { ok: true, detail: 'NTFS（本地盘）' },
        version: { ok: true, detail: '26.2.1' }
      }
    }));
    return;
  }

  if (method === 'POST' && path === '/api/auth/login') {
    const body = await readBody(req);
    if (body.username !== USER.username || body.password !== VALID_PASSWORD) {
      send(res, 401, envelope(401, '用户名或密码错误', null));
      return;
    }
    const session = `mock-${Date.now()}`;
    sessions.add(session);
    const csrf = `csrf-${Math.random().toString(36).slice(2)}`;
    const mustChange = body.new_password ? false : false;
    send(
      res,
      200,
      envelope(200, '成功', { user: { ...USER, mustChangePassword: mustChange } }),
      [`nom_session=${session}; Path=/; HttpOnly`, `csrf_token=${csrf}; Path=/`]
    );
    return;
  }

  const authed = cookies.nom_session && sessions.has(cookies.nom_session);
  const isWrite = method === 'POST' || method === 'PUT' || method === 'DELETE';
  if (!authed) {
    send(res, 401, envelope(401, '未认证', null));
    return;
  }
  if (isWrite && (!cookies.csrf_token || cookies.csrf_token !== req.headers['x-csrf-token'])) {
    send(res, 403, envelope(403, 'CSRF 令牌不匹配', null));
    return;
  }

  if (path === '/api/auth/me' && method === 'GET') {
    send(res, 200, envelope(200, '成功', { user: USER }));
    return;
  }
  if (path === '/api/auth/logout' && method === 'POST') {
    sessions.delete(cookies.nom_session);
    send(res, 200, envelope(200, '成功', null), ['nom_session=; Path=/; Max-Age=0', 'csrf_token=; Path=/; Max-Age=0']);
    return;
  }
  if (path === '/api/auth/change-password' && method === 'POST') {
    send(res, 200, envelope(200, '口令已更新', null));
    return;
  }

  const empty = mode === 'empty';
  if (path === '/api/dashboard/overview' && method === 'GET') {
    const dist = empty ? { HEALTHY: 0, DEGRADED: 0, AT_RISK: 0, CRITICAL: 0, FAILED: 0 } : data.HEALTH_DISTRIBUTION;
    send(res, 200, envelope(200, '成功', {
      healthDistribution: dist,
      trend: empty ? [] : data.TREND,
      totalEquipment: empty ? 0 : data.EQUIPMENT.length,
      runningEquipment: empty ? 0 : data.EQUIPMENT.filter((e) => e.status === '运行中').length,
      totalWarnings: empty ? 0 : warnings.filter((w) => w.status === 'active').length,
      avgHealth: empty ? 0 : 75.1
    }));
    return;
  }
  if ((path === '/api/dashboard/attention' || path === '/api/equipment/top') && method === 'GET') {
    const sorted = data.EQUIPMENT.slice().sort((a, b) => a.healthScore - b.healthScore).slice(0, 5);
    if (path === '/api/equipment/top') {
      send(res, 200, envelope(200, '成功', empty ? [] : sorted));
    } else {
      send(res, 200, envelope(200, '成功', { devices: empty ? [] : sorted }));
    }
    return;
  }
  if (path === '/api/health/distribution' && method === 'GET') {
    send(res, 200, envelope(200, '成功', empty ? { HEALTHY: 0, DEGRADED: 0, AT_RISK: 0, CRITICAL: 0, FAILED: 0 } : data.HEALTH_DISTRIBUTION));
    return;
  }
  if (path === '/api/health/trend' && method === 'GET') {
    send(res, 200, envelope(200, '成功', empty ? [] : data.TREND));
    return;
  }
  if (path === '/api/warning/stats' && method === 'GET') {
    const stats = { critical: 0, major: 0, minor: 0, info: 0 };
    for (const item of warnings) {
      stats[item.level] += 1;
    }
    send(res, 200, envelope(200, '成功', stats));
    return;
  }
  if (path === '/api/equipment' && method === 'GET') {
    send(res, 200, envelope(200, '成功', equipmentPage(empty ? [] : data.EQUIPMENT)));
    return;
  }

  const equipmentDetail = path.match(/^\/api\/equipment\/([^/]+)$/);
  if (equipmentDetail && method === 'GET') {
    const item = equipped(decodeURIComponent(equipmentDetail[1]));
    if (!item) {
      send(res, 200, envelope(404, '设备不存在', null));
      return;
    }
    send(res, 200, envelope(200, '成功', detailOf(item)));
    return;
  }
  const equipmentHealth = path.match(/^\/api\/equipment\/([^/]+)\/health$/);
  if (equipmentHealth && method === 'GET') {
    const item = equipped(decodeURIComponent(equipmentHealth[1]));
    if (!item) {
      send(res, 200, envelope(404, '设备不存在', null));
      return;
    }
    send(res, 200, envelope(200, '成功', {
      score: item.healthScore,
      level: item.healthLabel,
      trend: -0.4,
      trendDirection: 'down',
      confidence: 0.72,
      status: item.warnings && item.warnings.length > 0 ? 'confirmed' : 'uncertain',
      computedAt: item.lastActiveAt
    }));
    return;
  }
  const telemetry = path.match(/^\/api\/equipment\/([^/]+)\/telemetry$/);
  if (telemetry && method === 'GET') {
    const points = [];
    for (let i = 0; i < 12; i += 1) {
      points.push({
        observedAt: `2026-11-19T0${String(i % 9)}:00:00Z`,
        metric: 'vibration_rms',
        value: Number((4.2 + i * 0.08).toFixed(2)),
        quality: i === 5 ? 'suspect' : 'good',
        unit: 'mm/s'
      });
    }
    send(res, 200, envelope(200, '成功', points));
    return;
  }
  const quality = path.match(/^\/api\/equipment\/([^/]+)\/quality$/);
  if (quality && method === 'GET') {
    send(res, 200, envelope(200, '成功', [
      { sensorId: 'sensor-03', observedAt: '2026-11-19T05:00:00Z', grade: 'suspect', reasons: '跳变率超限' },
      { sensorId: 'sensor-04', observedAt: '2026-11-19T05:00:00Z', grade: 'good', reasons: '' }
    ]));
    return;
  }
  if (path === '/api/v1/data/timeseries' && method === 'GET') {
    send(res, 200, envelope(200, '成功', [
      { observedAt: '2026-11-19T00:00:00Z', metric: 'vibration_rms', value: 4.1, quality: 'good', unit: 'mm/s' }
    ]));
    return;
  }
  if (path === '/api/v1/data/quality' && method === 'GET') {
    send(res, 200, envelope(200, '成功', [{ sensorId: 'sensor-03', observedAt: '2026-11-19T05:00:00Z', grade: 'good', reasons: '' }]));
    return;
  }

  if (path === '/api/warnings' && method === 'GET') {
    let items = warnings;
    const status = url.searchParams.get('status');
    const severity = url.searchParams.get('severity');
    if (status) {
      items = items.filter((w) => w.status === status);
    } else if (severity) {
      items = items.filter((w) => w.level === severity);
    }
    send(res, 200, envelope(200, '成功', { items: empty ? [] : items, total: empty ? 0 : items.length }));
    return;
  }
  const warningHandle = path.match(/^\/api\/warnings\/([^/]+)\/handle$/);
  if (warningHandle && method === 'PUT') {
    const target = warnings.find((w) => w.id === decodeURIComponent(warningHandle[1]));
    if (!target) {
      send(res, 200, envelope(404, '预警不存在', null));
      return;
    }
    const body = await readBody(req);
    const action = String(body.action || '');
    if (action === 'acknowledge') {
      target.status = 'acknowledged';
    } else if (action === 'resolve') {
      target.status = 'resolved';
    } else if (action === 'silence') {
      target.status = 'silenced';
    } else if (action !== 'feedback') {
      send(res, 409, envelope(409, `不支持的处理动作：${action}`, null));
      return;
    }
    target.feedback = String(body.comment || '');
    target.acknowledged_by = String(body.operator || '');
    send(res, 200, envelope(200, '成功', target));
    return;
  }
  const warningDetail = path.match(/^\/api\/warnings\/([^/]+)$/);
  if (warningDetail && method === 'GET') {
    const target = warnings.find((w) => w.id === decodeURIComponent(warningDetail[1]));
    if (!target) {
      send(res, 200, envelope(404, '预警不存在', null));
      return;
    }
    send(res, 200, envelope(200, '成功', target));
    return;
  }

  if (path === '/api/diagnosis' && method === 'GET') {
    send(res, 200, envelope(200, '成功', { items: empty ? [] : diagnoses, total: empty ? 0 : diagnoses.length }));
    return;
  }
  if (path === '/api/diagnosis/run' && method === 'POST') {
    const body = await readBody(req);
    const item = equipped(body.equipment_id || '');
    if (!item) {
      send(res, 200, envelope(404, '设备不存在', null));
      return;
    }
    const created = {
      id: nextId('diag'), equipmentId: item.id, equipmentName: item.name, verdict: 'degraded',
      confidence: 'medium', evidence: ['基线比对：壁温偏差 2.1σ', '模型相似度 0.58'],
      recommendation: '建议 24 小时内复测并核查关联测点。', ruleVersion: 'rules/v1.2',
      modelVersion: 'baseline-v0', dataSource: 'simulation', createdAt: new Date().toISOString(),
      contributions: [
        { metric: '壁温偏差', weight: 55, value: '2.1σ' },
        { metric: '模型相似度', weight: 30, value: '0.58' },
        { metric: '振动 RMS', weight: 15, value: '基线包络内' }
      ],
      similarCases: [
        '2026-10-08 同类工况壁温偏差复测（处置：复测后恢复正常）'
      ]
    };
    diagnoses.unshift(created);
    send(res, 202, envelope(200, '诊断任务已提交', { task_id: created.id, status: 'degraded' }));
    return;
  }
  const diagnosisDetail = path.match(/^\/api\/diagnosis\/([^/]+)$/);
  if (diagnosisDetail && method === 'GET') {
    const target = diagnoses.find((d) => d.id === decodeURIComponent(diagnosisDetail[1]));
    if (!target) {
      send(res, 200, envelope(404, '诊断不存在', null));
      return;
    }
    send(res, 200, envelope(200, '成功', target));
    return;
  }

  if (path === '/api/kb/entries' && method === 'GET') {
    send(res, 200, envelope(200, '成功', empty ? [] : data.KB_ENTRIES));
    return;
  }
  if (path === '/api/kb/search' && method === 'POST') {
    const body = await readBody(req);
    const keyword = String(body.keyword || '').trim();
    const items = keyword.length === 0
      ? data.KB_ENTRIES
      : data.KB_ENTRIES.filter((entry) => `${entry.title}${entry.snippet}`.indexOf(keyword) >= 0);
    send(res, 200, envelope(200, '成功', { items, total: items.length }));
    return;
  }
  if (path === '/api/chat' && method === 'POST') {
    const body = await readBody(req);
    send(res, 200, envelope(200, '成功', {
      question: body.question || '',
      answer: '根据知识库检索，建议先核对测点质量位，再按《主泵振动异常处置规程》执行。（未启用 LLM，按模板回答）',
      references: ['kb-001 主泵振动异常处置规程'],
      status: 'template'
    }));
    return;
  }

  if (path === '/api/reports' && method === 'GET') {
    send(res, 200, envelope(200, '成功', {
      items: empty ? [] : data.REPORTS.map((r) => ({ ...r, contentHtml: undefined })),
      total: empty ? 0 : data.REPORTS.length,
      page: 1,
      page_size: 20
    }));
    return;
  }
  if (path === '/api/reports/generate' && method === 'POST') {
    send(res, 403, envelope(403, '演示环境为只读仿真数据，该操作未启用', null));
    return;
  }
  const reportDetail = path.match(/^\/api\/reports\/([^/]+)$/);
  if (reportDetail && method === 'GET') {
    const target = data.REPORTS.find((r) => r.id === decodeURIComponent(reportDetail[1]));
    if (!target) {
      send(res, 200, envelope(404, '报告不存在', null));
      return;
    }
    send(res, 200, envelope(200, '成功', target));
    return;
  }

  if (path === '/api/self-check' && method === 'GET') {
    send(res, 200, envelope(200, '成功', data.SELF_CHECK));
    return;
  }
  if (path === '/api/system/platform' && method === 'GET') {
    send(res, 200, envelope(200, '成功', {
      version: '26.2.1',
      os: 'HarmonyOS 6.0.2',
      arch: 'arm64',
      storage: 'internal',
      glibc: 'N/A',
      buildTime: '2026-11-19T00:00:00Z',
      dataDir: '/data/nom',
      configDir: '/config',
      logDir: '/logs',
      fsType: 'ext4',
      networkFs: false,
      upx: false,
      modelVersion: 'baseline-v0',
      locale: 'zh_CN.UTF-8',
      utf8: true
    }));
    return;
  }
  if (path === '/api/settings' && method === 'GET') {
    send(res, 200, envelope(200, '成功', data.SETTINGS));
    return;
  }
  if (path === '/api/data-sources' && method === 'GET') {
    send(res, 200, envelope(200, '成功', data.SETTINGS.dataSources));
    return;
  }
  if (path === '/api/audit' && method === 'GET') {
    // 只读查询：支持 page / pageSize / actor / action / result / start / end 过滤。
    const pageRaw = Number(url.searchParams.get('page') || 1);
    const pageSizeRaw = Number(url.searchParams.get('pageSize') || 20);
    const page = Number.isFinite(pageRaw) && pageRaw >= 1 ? Math.floor(pageRaw) : 1;
    const pageSize = Number.isFinite(pageSizeRaw)
      ? Math.min(200, Math.max(1, Math.floor(pageSizeRaw)))
      : 20;
    const actor = (url.searchParams.get('actor') || '').trim();
    const action = (url.searchParams.get('action') || '').trim();
    const result = (url.searchParams.get('result') || '').trim();
    const start = (url.searchParams.get('start') || '').trim();
    const end = (url.searchParams.get('end') || '').trim();

    let rows = empty ? [] : AUDIT_SAMPLES.slice();
    if (actor) {
      rows = rows.filter((row) => row.actor === actor);
    }
    if (action) {
      rows = rows.filter((row) => row.action === action);
    }
    if (result) {
      rows = rows.filter((row) => row.result === result);
    }
    if (start) {
      rows = rows.filter((row) => row.ts >= start);
    }
    if (end) {
      rows = rows.filter((row) => row.ts <= end);
    }
    const offset = (page - 1) * pageSize;
    send(res, 200, envelope(200, '成功', {
      items: rows.slice(offset, offset + pageSize),
      total: rows.length,
      page,
      pageSize
    }));
    return;
  }

  send(res, 404, envelope(404, `未实现的 Mock 路由：${method} ${path}`, null));
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url, `http://127.0.0.1:${PORT}`);
  route(req, res, url).catch((err) => {
    send(res, 500, envelope(500, String(err && err.message ? err.message : err), null));
  });
});

server.listen(PORT, '127.0.0.1', () => {
  console.log(`NOM mock server listening on http://127.0.0.1:${PORT}`);
  console.log(`login: ${USER.username} / ${VALID_PASSWORD}`);
});