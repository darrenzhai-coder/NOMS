/** System, self-check, settings and audit contracts (§6.3 + C-OBS-02). */

export interface HealthCheckFlag {
  ok: boolean;
  detail?: string;
}

export interface HealthChecks {
  db?: HealthCheckFlag;
  models?: HealthCheckFlag;
  assets?: HealthCheckFlag;
  disk_space?: HealthCheckFlag;
  fs_type?: HealthCheckFlag;
  version?: HealthCheckFlag;
}

export interface HealthRaw {
  status: string;
  version: string;
  checks: HealthChecks;
}

export interface PlatformInfo {
  version: string;
  os: string;
  arch: string;
  storage: string;
  glibc?: string;
  buildTime?: string;
  dataDir?: string;
  configDir?: string;
  logDir?: string;
  fsType?: string;
  networkFs?: boolean;
  upx?: boolean;
  modelVersion?: string;
  locale?: string;
  utf8?: boolean;
}

export interface SelfCheckItem {
  name: string;
  status: string;
  message: string;
}

export interface CatalogInfo {
  equipmentCount: number;
  warningCount: number;
  dataPoints: number;
  dataSource: string;
}

export interface SelfCheckData {
  status: string;
  checks: SelfCheckItem[];
  platform: PlatformInfo;
  catalog: CatalogInfo;
}

export interface HealthWeights {
  anomaly: number;
  faultProb: number;
  lifeConsumed: number;
  rulLow: number;
}

export interface ThresholdSettings {
  confidenceHigh: number;
  confidenceLow: number;
  minValidSensors: number;
  healthWeights: HealthWeights;
  qualityJumpRateLimit: number;
  qualityFlatlinePoints: number;
}

export interface RetentionSettings {
  retentionDays: number;
  timeSeriesDays: number;
  structuredDays: number;
  unstructuredDays: number;
  auditDays: number;
  refuelingCycleDays: number;
}

export interface DataSourceInfo {
  name: string;
  type: string;
  endpoint: string;
  pollIntervalMs: number;
  timeoutSeconds: number;
  qualityFallback: string;
}

export interface SettingsData {
  thresholds: ThresholdSettings;
  retention: RetentionSettings;
  dataSources: DataSourceInfo[];
}

export interface UserItem {
  id: string;
  username: string;
  role: string;
  disabled: boolean;
}

export interface UserPage {
  items: UserItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface AuditItem {
  ts: string;
  actor: string;
  role: string;
  action: string;
  targetType: string;
  targetId: string;
  result: string;
}

export interface AuditPage {
  items: AuditItem[];
  total: number;
  page: number;
  pageSize: number;
}

export interface AuditQuery {
  page: number;
  pageSize: number;
  actor: string;
  action: string;
  result: string;
  start: string;
  end: string;
}