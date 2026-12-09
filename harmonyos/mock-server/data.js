/*
 * Mock dataset for the NOM HarmonyOS client (H0-04).
 * Values mirror the backend demo payload shapes (camelCase) so the frozen
 * contracts stay honest. Simulation is always labelled dataSource=simulation.
 */
const HEALTH_DISTRIBUTION = { HEALTHY: 4, DEGRADED: 3, AT_RISK: 1, CRITICAL: 0, FAILED: 0 };

const TREND = [
  { date: '2026-11-13', avgHealth: 82.4, anomalyCount: 1 },
  { date: '2026-11-14', avgHealth: 81.8, anomalyCount: 2 },
  { date: '2026-11-15', avgHealth: 80.6, anomalyCount: 2 },
  { date: '2026-11-16', avgHealth: 78.9, anomalyCount: 3 },
  { date: '2026-11-17', avgHealth: 77.2, anomalyCount: 4 },
  { date: '2026-11-18', avgHealth: 76.4, anomalyCount: 3 },
  { date: '2026-11-19', avgHealth: 75.1, anomalyCount: 5 }
];

const SENSORS = [
  { name: '振动 RMS', value: 4.82, unit: 'mm/s', limit: 7.1, status: 'normal' },
  { name: '轴温', value: 68.4, unit: '℃', limit: 85, status: 'normal' },
  { name: '出口压力', value: 15.4, unit: 'MPa', limit: 16.5, status: 'warning' }
];

const EQUIPMENT = [
  {
    id: 'eq-rcp-001', code: 'RCP-001', name: '1号主泵', category: '泵类', system: '一回路',
    location: '反应堆厂房 1F', healthScore: 72, healthLabel: 'DEGRADED', status: '运行中',
    warningCount: 2, lastActiveAt: '2026-11-19T08:20:00Z', dataSource: 'simulation', sensors: SENSORS
  },
  {
    id: 'eq-sg-001', code: 'SG-001', name: '1号蒸汽发生器', category: '换热设备', system: '一回路',
    location: '反应堆厂房 2F', healthScore: 54, healthLabel: 'AT_RISK', status: '运行中',
    warningCount: 3, lastActiveAt: '2026-11-19T08:22:00Z', dataSource: 'simulation', sensors: SENSORS
  },
  {
    id: 'eq-rcp-002', code: 'RCP-002', name: '2号主泵', category: '泵类', system: '一回路',
    location: '反应堆厂房 1F', healthScore: 91, healthLabel: 'HEALTHY', status: '运行中',
    warningCount: 0, lastActiveAt: '2026-11-19T08:21:00Z', dataSource: 'simulation', sensors: SENSORS
  },
  {
    id: 'eq-cw-001', code: 'CW-001', name: '循环水泵', category: '泵类', system: '循环水',
    location: '常规岛 0F', healthScore: 84, healthLabel: 'HEALTHY', status: '维护中',
    warningCount: 1, lastActiveAt: '2026-11-18T19:02:00Z', dataSource: 'simulation', sensors: SENSORS
  },
  {
    id: 'eq-gc-001', code: 'GC-001', name: '汽轮发电机', category: '汽轮机', system: '常规岛',
    location: '汽机房 2F', healthScore: 63, healthLabel: 'DEGRADED', status: '运行中',
    warningCount: 2, lastActiveAt: '2026-11-19T08:19:00Z', dataSource: 'simulation', sensors: SENSORS
  }
];

function buildWarnings() {
  return [
    {
      id: 'warn-001', equipmentId: 'eq-sg-001', equipmentName: '1号蒸汽发生器', sensorId: 'sensor-12',
      type: 'threshold', level: 'critical', severity: 'critical', title: '传热管壁温超限',
      message: '壁温持续高于阈值 12 分钟，建议按规程检查给水流量与传热状态。',
      status: 'active', raisedAt: '2026-11-19T07:58:00Z', ruleVersion: 'rules/v1.2', dataSource: 'simulation'
    },
    {
      id: 'warn-002', equipmentId: 'eq-rcp-001', equipmentName: '1号主泵', sensorId: 'sensor-03',
      type: 'trend', level: 'major', severity: 'major', title: '振动趋势上升',
      message: '振动 RMS 连续 6 个采样点上升，尚未超过限值。', status: 'acknowledged',
      raisedAt: '2026-11-19T06:12:00Z', ruleVersion: 'rules/v1.2', dataSource: 'simulation'
    },
    {
      id: 'warn-003', equipmentId: 'eq-gc-001', equipmentName: '汽轮发电机', sensorId: 'sensor-21',
      type: 'threshold', level: 'minor', severity: 'minor', title: '润滑油温偏高',
      message: '润滑油温接近上限，建议关注冷却器运行状态。', status: 'active',
      raisedAt: '2026-11-19T05:40:00Z', ruleVersion: 'rules/v1.2', dataSource: 'simulation'
    },
    {
      id: 'warn-004', equipmentId: 'eq-cw-001', equipmentName: '循环水泵', sensorId: 'sensor-31',
      type: 'quality', level: 'info', severity: 'info', title: '测点数据质量降级',
      message: '3 个采样点质量位为 suspect，未参与特征计算。', status: 'resolved',
      raisedAt: '2026-11-18T22:10:00Z', ruleVersion: 'rules/v1.2', dataSource: 'simulation'
    }
  ];
}

const DIAGNOSES = [
  {
    id: 'diag-001', equipmentId: 'eq-sg-001', equipmentName: '1号蒸汽发生器', verdict: 'degraded',
    confidence: 'medium', evidence: ['壁温偏差与基线偏离 2.3σ', '给水流量波动与故障模式相似度 0.62', '振动频谱未见轴承特征频率'],
    recommendation: '建议核查给水调节阀与传热管结垢情况，并在 24 小时内复测。',
    ruleVersion: 'rules/v1.2', modelVersion: 'baseline-v0', dataSource: 'simulation',
    createdAt: '2026-11-19T08:05:00Z',
    contributions: [
      { metric: '壁温偏差', weight: 45, value: '2.3σ' },
      { metric: '给水流量波动', weight: 35, value: '相似度 0.62' },
      { metric: '振动 RMS', weight: 20, value: '基线包络内' }
    ],
    similarCases: [
      '2026-09-28 同型号机组给水调节阀卡涩（处置：更换阀芯）',
      '2026-08-15 传热管结垢导致壁温偏高（处置：化学清洗）'
    ]
  },
  {
    id: 'diag-002', equipmentId: 'eq-rcp-001', equipmentName: '1号主泵', verdict: 'normal',
    confidence: 'high', evidence: ['全部指标处于基线包络内', '无故障模式命中'],
    recommendation: '保持现有运行工况。', ruleVersion: 'rules/v1.2', modelVersion: 'baseline-v0',
    dataSource: 'simulation', createdAt: '2026-11-18T14:30:00Z',
    contributions: [
      { metric: '振动 RMS', weight: 50, value: '4.1 mm/s' },
      { metric: '润滑油温', weight: 30, value: '52 ℃' },
      { metric: '轴位移', weight: 20, value: '0.08 mm' }
    ],
    similarCases: [
      '2026-10-02 同型号主泵振动基线复核（结论：正常）'
    ]
  },
  {
    id: 'diag-003', equipmentId: 'eq-cw-001', equipmentName: '循环水泵', verdict: 'insufficient',
    confidence: 'low', evidence: ['有效测点 2 个（<4）', '质量位 bad 的测点已排除'],
    recommendation: '补充测点数据后再评估。', ruleVersion: 'rules/v1.2', modelVersion: 'baseline-v0',
    dataSource: 'simulation', createdAt: '2026-11-18T09:10:00Z',
    contributions: [
      { metric: '有效测点覆盖率', weight: 60, value: '2/6' },
      { metric: '数据完整率', weight: 25, value: '41%' },
      { metric: '质量位排除比例', weight: 15, value: '2 个 bad' }
    ],
    similarCases: [
      '2026-09-11 循环水泵测点检修期数据不足（处置：补充采集后复评）'
    ]
  }
];

const KB_ENTRIES = [
  {
    id: 'kb-001', title: '主泵振动异常处置规程', category: '规程', updatedAt: '2026-10-12',
    snippet: '发现振动 RMS 持续上升时，先核对测点质量位，再按规程执行降功率与检修申请。',
    content: '1. 核对振动测点质量位是否为 good；2. 检查润滑油温与流量；3. 振动超过 7.1 mm/s 时按运行规程申请降功率；4. 记录处置过程并提交工单。'
  },
  {
    id: 'kb-002', title: '蒸汽发生器传热管泄漏案例分析', category: '案例', updatedAt: '2026-09-28',
    snippet: '某机组传热管壁温异常升高，最终定位为给水调节阀卡涩。',
    content: '现象：壁温持续偏高、给水流量波动增大。排查：调节阀开度反馈与指令偏差 8%。结论：阀芯卡涩，更换后恢复。'
  },
  {
    id: 'kb-003', title: '数据质量位判定说明', category: '手册', updatedAt: '2026-08-05',
    snippet: '质量位取值为 good/suspect/bad/missing/unknown，质量位不参与特征计算。',
    content: '质量门依据跳变率与平台阈值判定 suspect，坏值标记 bad，缺失标记 missing，历史未回填按 unknown 处理。'
  }
];

const REPORTS = [
  {
    id: 'rep-001', title: '1号机组本周健康周报', type: '周报', equipmentId: '',
    period: '2026-11-13 ~ 2026-11-19', createdAt: '2026-11-19T00:10:00Z', author: '系统',
    status: 'ready', dataSource: 'simulation',
    contentHtml: '<h1>1号机组本周健康周报</h1><p>平均健康分 75.1，较上周下降 1.3。</p><p>重点设备：1号蒸汽发生器（AT_RISK），建议核查传热状态。</p>'
  },
  {
    id: 'rep-002', title: '主泵振动专项报告', type: '专项', equipmentId: 'eq-rcp-001',
    period: '2026-11-01 ~ 2026-11-15', createdAt: '2026-11-16T02:30:00Z', author: '系统',
    status: 'ready', dataSource: 'simulation',
    contentHtml: '<h1>主泵振动专项报告</h1><p>振动 RMS 均值 4.82 mm/s，趋势上升但未超限。</p>'
  }
];

const SETTINGS = {
  thresholds: {
    confidenceHigh: 0.75, confidenceLow: 0.45, minValidSensors: 4,
    healthWeights: { anomaly: 30, faultProb: 25, lifeConsumed: 25, rulLow: 20 },
    qualityJumpRateLimit: 0.3, qualityFlatlinePoints: 12
  },
  retention: {
    retentionDays: 540, timeSeriesDays: 540, structuredDays: 1095,
    unstructuredDays: 365, auditDays: 1095, refuelingCycleDays: 540
  },
  dataSources: [
    { name: 'simulation', type: '仿真', endpoint: 'local', pollIntervalMs: 5000, timeoutSeconds: 5, qualityFallback: 'suspect' },
    { name: 'csv-replay', type: '离线回放', endpoint: 'datasets/generated', pollIntervalMs: 1000, timeoutSeconds: 10, qualityFallback: 'unknown' }
  ]
};

const SELF_CHECK = {
  status: 'ok',
  checks: [
    { name: '数据库连接', status: 'ok', message: 'SQLite WAL 可写' },
    { name: '模型加载', status: 'ok', message: 'baseline-v0 已加载' },
    { name: '磁盘空间', status: 'ok', message: '剩余 42.1 GB' },
    { name: '数据目录', status: 'ok', message: '可读写' },
    { name: '审计链完整性', status: 'ok', message: '最近 100 条记录校验通过' }
  ],
  platform: { version: '26.2.1', os: 'HarmonyOS 6.0.2', arch: 'arm64', storage: 'internal' },
  catalog: { equipmentCount: EQUIPMENT.length, warningCount: buildWarnings().length, dataPoints: 128400, dataSource: 'simulation' }
};

module.exports = {
  HEALTH_DISTRIBUTION,
  TREND,
  EQUIPMENT,
  DIAGNOSES,
  KB_ENTRIES,
  REPORTS,
  SETTINGS,
  SELF_CHECK,
  buildWarnings
};