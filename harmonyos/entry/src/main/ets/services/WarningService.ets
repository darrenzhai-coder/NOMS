/** Warning queries and handling through the §6.3 paths (F-WARN-01/02). */
import { HttpClient } from '../network/HttpClient';
import { ApiPaths } from '../common/ApiPaths';
import { WarningDetail, WarningItem, WarningPage, WarningStats } from '../common/types/Warning';
import { ApiError } from '../network/ApiError';
import { FallbackData, FallbackFlag } from '../common/FallbackData';
import { FallbackPolicy } from '../common/FallbackPolicy';

export interface WarningHandleRequest {
  action: string;
  comment: string;
  operator: string;
}

export class WarningService {
  static async list(status: string, severity: string): Promise<WarningItem[]> {
    const query: string[] = [];
    if (status.length > 0) {
      query.push(`status=${encodeURIComponent(status)}`);
    } else if (severity.length > 0) {
      query.push(`severity=${encodeURIComponent(severity)}`);
    }
    try {
      const page: WarningPage = await HttpClient.get<WarningPage>(ApiPaths.WARNINGS, query);
      return page.items;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('warnings');
        return FallbackData.warnings();
      }
      throw error;
    }
  }

  static async detail(warningId: string): Promise<WarningDetail> {
    try {
      return await HttpClient.get<WarningDetail>(ApiPaths.withId('/api/warnings/{id}', warningId), []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('warning-detail');
        return FallbackData.warningDetail(warningId);
      }
      throw error;
    }
  }

  /** PUT /api/warnings/{id}/handle — request body is not defined by the doc;
   *  the frozen shape is {action, comment, operator} (registered in Q-HM-18). */
  static async handle(warningId: string, action: string, operator: string, comment: string): Promise<WarningDetail> {
    const body: WarningHandleRequest = { action: action, comment: comment, operator: operator };
    return HttpClient.put<WarningDetail>(
      ApiPaths.withId(ApiPaths.WARNING_HANDLE, warningId),
      JSON.stringify(body),
      []
    );
  }

  /** H2-07: 备注可选（≤500 字，由 UI 限长），透传到 handle 的 comment 字段。 */
  static async acknowledge(warningId: string, operator: string, comment: string = ''): Promise<WarningDetail> {
    return WarningService.handle(warningId, 'acknowledge', operator, comment);
  }

  static async resolve(warningId: string, operator: string, comment: string = ''): Promise<WarningDetail> {
    return WarningService.handle(warningId, 'resolve', operator, comment);
  }

  static async silence(warningId: string, operator: string): Promise<WarningDetail> {
    return WarningService.handle(warningId, 'silence', operator, '');
  }

  static async stats(): Promise<WarningStats> {
    try {
      return await HttpClient.get<WarningStats>(ApiPaths.WARNING_STATS, []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('warning-stats');
        return FallbackData.warningStats();
      }
      throw error;
    }
  }

  static filterByLevel(items: WarningItem[], level: string): WarningItem[] {
    if (level.length === 0) {
      return items;
    }
    const result: WarningItem[] = [];
    for (const item of items) {
      if (item.level === level) {
        result.push(item);
      }
    }
    return result;
  }

  static filterByStatus(items: WarningItem[], status: string): WarningItem[] {
    if (status.length === 0) {
      return items;
    }
    const result: WarningItem[] = [];
    for (const item of items) {
      if (item.status === status) {
        result.push(item);
      }
    }
    return result;
  }

  static countByLevel(items: WarningItem[]): WarningStats {
    const stats: WarningStats = { critical: 0, major: 0, minor: 0, info: 0 };
    for (const item of items) {
      if (item.level === 'critical') {
        stats.critical += 1;
      } else if (item.level === 'major') {
        stats.major += 1;
      } else if (item.level === 'minor') {
        stats.minor += 1;
      } else if (item.level === 'info') {
        stats.info += 1;
      }
    }
    return stats;
  }
}