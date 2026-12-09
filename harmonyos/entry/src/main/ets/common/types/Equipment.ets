/** Equipment domain contracts (backend camelCase demo payloads). */
import { WarningBrief } from './Warning';

export interface SensorInfo {
  name: string;
  value: number;
  unit: string;
  limit: number;
  status: string;
}

export interface EquipmentSummary {
  id: string;
  code: string;
  name: string;
  category: string;
  system: string;
  location: string;
  healthScore: number;
  healthLabel: string;
  status: string;
  warningCount: number;
  lastActiveAt: string;
  dataSource: string;
  sensors: SensorInfo[];
}

export interface RulInfo {
  estimable: boolean;
  remainingDays: number | null;
  confidence: string;
  modelVersion: string;
}

export interface DiagnosisBrief {
  verdict: string;
  evidence: string;
  ruleVersion: string;
  dataSource: string;
}

export interface EquipmentDetail extends EquipmentSummary {
  warnings: WarningBrief[];
  rul: RulInfo;
  diagnosis: DiagnosisBrief;
}

export interface EquipmentPage extends PageOfEquipment {
  items: EquipmentSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface PageOfEquipment {
  items: EquipmentSummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface EquipmentQuery {
  keyword: string;
  status: string;
  category: string;
  page: number;
  pageSize: number;
}

export interface HealthScore {
  score: number;
  level: string;
  trend: number;
  trendDirection: string;
  confidence: number;
  status: string;
  computedAt: string;
}

export interface TelemetryPoint {
  observedAt: string;
  metric: string;
  value: number;
  quality: string;
  unit: string;
}

export interface QualityRecord {
  sensorId: string;
  observedAt: string;
  grade: string;
  reasons: string;
}