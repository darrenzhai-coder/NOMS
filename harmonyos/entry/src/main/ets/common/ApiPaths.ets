/**
 * Frozen API paths (H0-03) — STRICT §6.3 baseline.
 * Decision 2026-11-19: `# NOM 文档 v1.md` §6.3 is the only contract source.
 * The backend must align to these paths before H4 integration; no dual-track
 * client adapters are used.
 */
export class ApiPaths {
  static readonly LOGIN: string = '/api/auth/login';
  static readonly LOGOUT: string = '/api/auth/logout';
  static readonly ME: string = '/api/auth/me';
  static readonly CHANGE_PASSWORD: string = '/api/auth/change-password';

  static readonly DASHBOARD_OVERVIEW: string = '/api/dashboard/overview';
  static readonly DASHBOARD_ATTENTION: string = '/api/dashboard/attention';

  static readonly EQUIPMENT: string = '/api/equipment';
  static readonly EQUIPMENT_TOP: string = '/api/equipment/top';
  static readonly EQUIPMENT_HEALTH: string = '/api/equipment/{id}/health';
  static readonly EQUIPMENT_TELEMETRY: string = '/api/equipment/{id}/telemetry';
  static readonly EQUIPMENT_QUALITY: string = '/api/equipment/{id}/quality';

  static readonly HEALTH_DISTRIBUTION: string = '/api/health/distribution';
  static readonly HEALTH_TREND: string = '/api/health/trend';
  static readonly WARNING_STATS: string = '/api/warning/stats';

  static readonly WARNINGS: string = '/api/warnings';
  static readonly WARNING_HANDLE: string = '/api/warnings/{id}/handle';

  static readonly DIAGNOSIS_RUN: string = '/api/diagnosis/run';
  static readonly DIAGNOSIS: string = '/api/diagnosis';

  static readonly KB_SEARCH: string = '/api/kb/search';
  static readonly KB_ENTRIES: string = '/api/kb/entries';
  static readonly CHAT: string = '/api/chat';

  static readonly REPORTS: string = '/api/reports';

  static readonly HEALTH: string = '/api/health';
  static readonly SYSTEM_PLATFORM: string = '/api/system/platform';
  static readonly SETTINGS: string = '/api/settings';
  static readonly DATA_SOURCES: string = '/api/data-sources';

  /** H3-06：§6.3 审计日志查询（仅管理员，只读，GET 不校验 CSRF）。 */
  static readonly AUDIT: string = '/api/audit';

  static withId(template: string, id: string): string {
    return template.replace('{id}', encodeURIComponent(id));
  }
}