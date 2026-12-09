/** Report list/detail (F-REP-01) with local fallback; no mobile generation. */
import { HttpClient } from '../network/HttpClient';
import { ApiPaths } from '../common/ApiPaths';
import { ReportDetail, ReportItem, ReportPage, ReportQuery } from '../common/types/Report';
import { ApiError } from '../network/ApiError';
import { FallbackData, FallbackFlag } from '../common/FallbackData';
import { FallbackPolicy } from '../common/FallbackPolicy';

export class ReportService {
  static async list(query: ReportQuery): Promise<ReportItem[]> {
    const params: string[] = [];
    if (query.start.length > 0) {
      params.push(`start=${encodeURIComponent(query.start)}`);
    }
    if (query.end.length > 0) {
      params.push(`end=${encodeURIComponent(query.end)}`);
    }
    if (query.equipmentId.length > 0) {
      params.push(`equipment_id=${encodeURIComponent(query.equipmentId)}`);
    }
    if (query.reportType.length > 0) {
      params.push(`report_type=${encodeURIComponent(query.reportType)}`);
    }
    try {
      const page: ReportPage = await HttpClient.get<ReportPage>(ApiPaths.REPORTS, params);
      return page.items;
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('reports');
        return FallbackData.reports();
      }
      throw error;
    }
  }

  static async detail(reportId: string): Promise<ReportDetail> {
    try {
      return await HttpClient.get<ReportDetail>(ApiPaths.withId('/api/reports/{id}', reportId), []);
    } catch (err) {
      const error: ApiError = err as ApiError;
      if (FallbackPolicy.can(error)) {
        FallbackFlag.mark('report-detail');
        return FallbackData.reportDetail(reportId);
      }
      throw error;
    }
  }
}