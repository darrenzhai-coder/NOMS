/** Local fallback data used only when the backend endpoint is missing.
 *
 * Decision 2026-11-19: missing contracts are backfilled with local sample data
 * so the mobile flow stays demonstrable. Every fallback marks the UI with a
 * visible「本地示例数据」banner so simulated values are never mistaken for
 * live plant data.
 */
import {
  DashboardOverview,
  TrendPoint
} from '../common/types/Dashboard';
import { EquipmentDetail, EquipmentSummary, HealthScore, QualityRecord, SensorInfo, TelemetryPoint } from '../common/types/Equipment';
import { WarningDetail, WarningItem, WarningStats } from '../common/types/Warning';
import { DiagnosisContribution, DiagnosisDetail, DiagnosisListItem } from '../common/types/Diagnosis';
import { KbEntry } from '../common/types/Kb';
import { ReportDetail, ReportItem } from '../common/types/Report';
import { PlatformInfo, SelfCheckData, SettingsData } from '../common/types/System';

export class FallbackFlag {
  static readonly KEY: string = 'data.fallback';

  static mark(source: string): void {
    AppStorage.setOrCreate(FallbackFlag.KEY, true);
    AppStorage.setOrCreate('data.fallback.source', source);
  }

  static clear(): void {
    AppStorage.setOrCreate(FallbackFlag.KEY, false);
  }

  static active(): boolean {
    return AppStorage.get<boolean>(FallbackFlag.KEY) === true;
  }

  static source(): string {
    const value: string | undefined = AppStorage.get<string>('data.fallback.source');
    return value === undefined ? '' : value;
  }
}

const SENSORS: SensorInfo[] = [
  { name: '振动 RMS', value: 4.82, unit: 'mm/s', limit: 7.1, status: 'normal' },
  { name: '轴温', value: 68.4, unit: '℃', limit: 85, status: 'normal' },
  { name: '出口压力', value: 15.4, unit: 'MPa', limit: 16.5, status: 'warning' }
];

const EQUIPMENT: EquipmentSummary[] = [
  {
    id: 'eq-rcp-001', code: 'RCP-001', name: '1号主泵', category: '泵类', system: '一回路',
    location: '反应堆厂房 1F', healthScore: 72, healthLabel: 'DEGRADED', status: '运行中',
    warningCount: 2, lastActiveAt: '2026-11-19T08:20:00Z', dataSource: 'local-fallback', sensors: SENSORS
  },
  {
    id: 'eq-sg-001', code: 'SG-001', name: '1号蒸汽发生器', category: '换热设备', system: '一回路',
    location: '反应堆厂房 2F', healthScore: 54, healthLabel: 'AT_RISK', status: '运行中',
    warningCount: 3, lastActiveAt: '2026-11-19T08:22:00Z', dataSource: 'local-fallback', sensors: SENSORS
  },
  {
    id: 'eq-rcp-002', code: 'RCP-002', name: '2号主泵', category: '泵类', system: '一回路',
    location: '反应堆厂房 1F', healthScore: 91, healthLabel: 'HEALTHY', status: '运行中',
    warningCount: 0, lastActiveAt: '2026-11-19T08:21:00Z', dataSource: 'local-fallback', sensors: SENSORS
  },
  {
    id: 'eq-cw-001', code: 'CW-001', name: '循环水泵', category: '泵类', system: '循环水',
    location: '常规岛 0F', healthScore: 84, healthLabel: 'HEALTHY', status: '维护中',
    warningCount: 1, lastActiveAt: '2026-11-18T19:02:00Z', dataSource: 'local-fallback', sensors: SENSORS
  }
];

const TREND: TrendPoint[] = [
  { date: '2026-11-13', avgHealth: 82.4, anomalyCount: 1 },
  { date: '2026-11-14', avgHealth: 81.8, anomalyCount: 2 },
  { date: '2026-11-15', avgHealth: 80.6, anomalyCount: 2 },
  { date: '2026-11-16', avgHealth: 78.9, anomalyCount: 3 },
  { date: '2026-11-17', avgHealth: 77.2, anomalyCount: 4 },
  { date: '2026-11-18', avgHealth: 76.4, anomalyCount: 3 },
  { date: '2026-11-19', avgHealth: 75.1, anomalyCount: 5 }
];

export class FallbackData {
  static overview(): DashboardOverview {
    return {
      healthDistribution: { HEALTHY: 2, DEGRADED: 1, AT_RISK: 1, CRITICAL: 0, FAILED: 0 },
      trend: TREND,
      totalEquipment: EQUIPMENT.length,
      runningEquipment: 3,
      totalWarnings: 3,
      avgHealth: 75.1
    };
  }

  static attention(): EquipmentSummary[] {
    const sorted: EquipmentSummary[] = EQUIPMENT.slice();
    sorted.sort((a: EquipmentSummary, b: EquipmentSummary) => a.healthScore - b.healthScore);
    return sorted.slice(0, 5);
  }

  static equipment(): EquipmentSummary[] {
    return EQUIPMENT.slice();
  }

  static equipmentDetail(id: string): EquipmentDetail | null {
    let found: EquipmentSummary | null = null;
    for (const item of EQUIPMENT) {
      if (item.id === id || item.code === id) {
        found = item;
        break;
      }
    }
    if (found === null) {
      return null;
    }
    const detail: EquipmentDetail = {
      id: found.id,
      code: found.code,
      name: found.name,
      category: found.category,
      system: found.system,
      location: found.location,
      healthScore: found.healthScore,
      healthLabel: found.healthLabel,
      status: found.status,
      warningCount: found.warningCount,
      lastActiveAt: found.lastActiveAt,
      dataSource: 'local-fallback',
      sensors: found.sensors,
      warnings: [
        {
          id: 'warn-002', equipmentId: found.id, equipmentName: found.name, level: 'major',
          title: '振动趋势上升', description: '振动 RMS 连续上升，尚未超过限值。',
          raisedAt: '2026-11-19T06:12:00Z', status: 'acknowledged',
          ruleVersion: 'rules/v1.2', dataSource: 'local-fallback'
        }
      ],
      rul: { estimable: false, remainingDays: null, confidence: 'low', modelVersion: 'baseline-v0' },
      diagnosis: {
        verdict: found.healthScore < 60 ? 'degraded' : 'normal',
        evidence: '本地示例：缺少实时判据数据',
        ruleVersion: 'rules/v1.2',
        dataSource: 'local-fallback'
      }
    };
    return detail;
  }

  static health(equipmentId: string): HealthScore {
    let score: number = 0;
    for (const item of EQUIPMENT) {
      if (item.id === equipmentId || item.code === equipmentId) {
        score = item.healthScore;
        break;
      }
    }
    return {
      score: score,
      level: score >= 80 ? 'HEALTHY' : score >= 60 ? 'DEGRADED' : 'AT_RISK',
      trend: 0,
      trendDirection: 'unknown',
      confidence: 0,
      status: 'insufficient',
      computedAt: '2026-11-19T08:00:00Z'
    };
  }

  static telemetry(): TelemetryPoint[] {
    const points: TelemetryPoint[] = [];
    for (let index = 0; index < 12; index += 1) {
      points.push({
        observedAt: `2026-11-19T0${index % 9}:00:00Z`,
        metric: 'vibration_rms',
        value: Number((4.2 + index * 0.08).toFixed(2)),
        quality: index === 5 ? 'suspect' : 'good',
        unit: 'mm/s'
      });
    }
    return points;
  }

  static quality(): QualityRecord[] {
    return [
      { sensorId: 'sensor-03', observedAt: '2026-11-19T05:00:00Z', grade: 'suspect', reasons: '跳变率超限' },
      { sensorId: 'sensor-04', observedAt: '2026-11-19T05:00:00Z', grade: 'good', reasons: '' }
    ];
  }

  static warnings(): WarningItem[] {
    return [
      {
        id: 'warn-001', equipmentId: 'eq-sg-001', equipmentName: '1号蒸汽发生器', sensorId: 'sensor-12',
        type: 'threshold', level: 'critical', severity: 'critical', title: '传热管壁温超限',
        message: '本地示例数据：壁温持续高于阈值，建议按规程核查给水流量。', status: 'active',
        raisedAt: '2026-11-19T07:58:00Z'
      },
      {
        id: 'warn-002', equipmentId: 'eq-rcp-001', equipmentName: '1号主泵', sensorId: 'sensor-03',
        type: 'trend', level: 'major', severity: 'major', title: '振动趋势上升',
        message: '本地示例数据：振动 RMS 连续上升，尚未超过限值。', status: 'acknowledged',
        raisedAt: '2026-11-19T06:12:00Z'
      },
      {
        id: 'warn-003', equipmentId: 'eq-cw-001', equipmentName: '循环水泵', sensorId: 'sensor-31',
        type: 'quality', level: 'info', severity: 'info', title: '测点数据质量降级',
        message: '本地示例数据：3 个采样点质量位为 suspect。', status: 'resolved',
        raisedAt: '2026-11-18T22:10:00Z'
      }
    ];
  }

  static warningDetail(id: string): WarningDetail {
    return {
      id: id, equipment_id: 'eq-sg-001', sensor_id: 'sensor-12', type: 'threshold',
      severity: 'critical', message: '本地示例数据：壁温超限', status: 'active',
      created_at: '2026-11-19T07:58:00Z', acknowledged_at: '', acknowledged_by: '',
      feedback: '', feedback_at: '', feedback_by: ''
    };
  }

  static warningStats(): WarningStats {
    return { critical: 1, major: 1, minor: 0, info: 1 };
  }

  static diagnoses(): DiagnosisListItem[] {
    return [
      {
        id: 'diag-001', equipmentId: 'eq-sg-001', equipmentName: '1号蒸汽发生器',
        verdict: 'degraded', status: 'uncertain', createdAt: '2026-11-19T08:05:00Z', ruleVersion: 'rules/v1.2'
      },
      {
        id: 'diag-002', equipmentId: 'eq-rcp-001', equipmentName: '1号主泵',
        verdict: 'normal', status: 'confirmed', createdAt: '2026-11-18T14:30:00Z', ruleVersion: 'rules/v1.2'
      }
    ];
  }

  static diagnosis(id: string): DiagnosisDetail {
    const contributions: DiagnosisContribution[] = [
      { metric: '壁温偏差', weight: 45, value: '2.3σ' },
      { metric: '给水流量波动', weight: 35, value: '相似度 0.62' },
      { metric: '振动 RMS', weight: 20, value: '基线包络内' }
    ];
    const similarCases: string[] = [
      '本地示例：2026-09-28 同类机组给水调节阀卡涩（处置结果：更换阀芯）',
      '本地示例：2026-08-15 传热管结垢导致壁温偏高（处置结果：化学清洗）'
    ];
    return {
      id: id,
      equipmentId: 'eq-sg-001',
      equipmentName: '1号蒸汽发生器',
      verdict: 'degraded',
      confidence: 'medium',
      evidence: ['本地示例：壁温偏差 2.3σ', '本地示例：给水流量波动相似度 0.62'],
      recommendation: '本地示例数据，仅用于界面演示，请以真实诊断结论为准。',
      ruleVersion: 'rules/v1.2',
      modelVersion: 'baseline-v0',
      dataSource: 'local-fallback',
      createdAt: '2026-11-19T08:05:00Z',
      contributions: contributions,
      similarCases: similarCases
    };
  }

  static kbEntries(): KbEntry[] {
    return [
      {
        id: 'kb-001', title: '主泵振动异常处置规程', category: '规程', updatedAt: '2026-10-12',
        snippet: '本地示例：发现振动持续上升时先核对测点质量位。',
        content: '1. 核对质量位；2. 检查润滑油温与流量；3. 超限时按规程申请降功率。'
      },
      {
        id: 'kb-002', title: '蒸汽发生器传热管泄漏案例', category: '案例', updatedAt: '2026-09-28',
        snippet: '本地示例：壁温异常升高，定位为给水调节阀卡涩。',
        content: '现象：壁温偏高。排查：调节阀开度反馈偏差。结论：阀芯卡涩。'
      }
    ];
  }

  static reports(): ReportItem[] {
    return [
      {
        id: 'rep-001', title: '1号机组本周健康周报', type: '周报', equipmentId: '',
        period: '2026-11-13 ~ 2026-11-19', createdAt: '2026-11-19T00:10:00Z', author: '系统',
        status: 'ready', dataSource: 'local-fallback'
      }
    ];
  }

  static reportDetail(id: string): ReportDetail {
    return {
      id: id, title: '1号机组本周健康周报', type: '周报', equipmentId: '',
      period: '2026-11-13 ~ 2026-11-19', createdAt: '2026-11-19T00:10:00Z', author: '系统',
      status: 'ready', dataSource: 'local-fallback',
      contentHtml: '<h1>本地示例报告</h1><p>平均健康分 75.1，较上周下降 1.3。</p><p>本内容为本地示例数据，不代表真实机组状态。</p>'
    };
  }

  static settings(): SettingsData {
    return {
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
        {
          name: 'local-fallback', type: '本地示例', endpoint: 'built-in',
          pollIntervalMs: 0, timeoutSeconds: 0, qualityFallback: 'unknown'
        }
      ]
    };
  }

  static platform(): PlatformInfo {
    return {
      version: '26.2.1', os: 'HarmonyOS 6.0.2', arch: 'arm64', storage: 'internal'
    };
  }

  static selfCheck(): SelfCheckData {
    return {
      status: 'degraded',
      checks: [
        { name: '数据库连接', status: 'unknown', message: '本地示例数据（后端接口未提供）' },
        { name: '模型加载', status: 'unknown', message: '本地示例数据（后端接口未提供）' },
        { name: '磁盘空间', status: 'unknown', message: '本地示例数据（后端接口未提供）' }
      ],
      platform: FallbackData.platform(),
      catalog: { equipmentCount: EQUIPMENT.length, warningCount: 3, dataPoints: 0, dataSource: 'local-fallback' }
    };
  }
}