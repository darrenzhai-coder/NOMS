/** Shared API primitives (H0-03). */

export interface ApiEnvelope<T> {
  code: number;
  message: string;
  data: T;
  request_id: string;
}

export interface PageData<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export class ApiCode {
  static readonly OK: number = 200;
  static readonly BAD_REQUEST: number = 400;
  static readonly UNAUTHORIZED: number = 401;
  static readonly FORBIDDEN: number = 403;
  static readonly NOT_FOUND: number = 404;
  static readonly CONFLICT: number = 409;
  static readonly UNPROCESSABLE: number = 422;
  static readonly TOO_MANY: number = 429;
  static readonly SERVER_ERROR: number = 500;
  static readonly UNAVAILABLE: number = 503;
  static readonly INSUFFICIENT_STORAGE: number = 507;
}

/** 三态结论（§6.1 / §7.2）。 */
export class ConclusionStatus {
  static readonly CONFIRMED: string = 'confirmed';
  static readonly UNCERTAIN: string = 'uncertain';
  static readonly INSUFFICIENT: string = 'insufficient';
}

/** 质量位五值（ADR-0007）。 */
export class QualityGrade {
  static readonly GOOD: string = 'good';
  static readonly SUSPECT: string = 'suspect';
  static readonly BAD: string = 'bad';
  static readonly MISSING: string = 'missing';
  static readonly UNKNOWN: string = 'unknown';
}

/** 健康等级（后端 HealthLevel）。 */
export class HealthLevel {
  static readonly HEALTHY: string = 'HEALTHY';
  static readonly DEGRADED: string = 'DEGRADED';
  static readonly AT_RISK: string = 'AT_RISK';
  static readonly CRITICAL: string = 'CRITICAL';
  static readonly FAILED: string = 'FAILED';
  static readonly UNKNOWN: string = 'UNKNOWN';
}

export class WarningLevel {
  static readonly CRITICAL: string = 'critical';
  static readonly MAJOR: string = 'major';
  static readonly MINOR: string = 'minor';
  static readonly INFO: string = 'info';
}

export class WarningStatus {
  static readonly ACTIVE: string = 'active';
  static readonly ACKNOWLEDGED: string = 'acknowledged';
  static readonly SILENCED: string = 'silenced';
  static readonly RESOLVED: string = 'resolved';
}

export class UserRole {
  static readonly VIEWER: string = 'viewer';
  static readonly OPERATOR: string = 'operator';
  static readonly ADMIN: string = 'admin';
}

/** 页面四态（与 Web 端一致）。 */
export class ViewState {
  static readonly LOADING: string = 'loading';
  static readonly READY: string = 'ready';
  static readonly EMPTY: string = 'empty';
  static readonly ERROR: string = 'error';
  static readonly FORBIDDEN: string = 'forbidden';
}

export interface NamedCount {
  name: string;
  value: number;
}